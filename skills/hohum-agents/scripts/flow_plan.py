"""Git boundaries and dependency planning for a single feature checkout."""
from __future__ import annotations

import hashlib
import json
import os
import re
from pathlib import Path, PurePosixPath, PureWindowsPath

from pack_diff import classify_sensitive_path, resolve_commit, run_git


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def file_digest(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def local_path(raw):
    require(isinstance(raw, str) and raw.strip() and "\\" not in raw
            and not PureWindowsPath(raw).drive and not PurePosixPath(raw).is_absolute()
            and not set(raw.removesuffix("/").lower().split("/")) & {"", ".", "..", ".git"}
            and not any(c in raw for c in "*?[]:\0\n\r"), f"Invalid relative path: {raw!r}")
    return raw


def covers(prefix, path):
    prefix, path = os.path.normcase(prefix).replace("\\", "/"), os.path.normcase(path).replace("\\", "/")
    return path.startswith(prefix) if prefix.endswith("/") else path == prefix


def matches(paths, prefixes):
    return sorted(p for p in paths if any(covers(root, p) for root in prefixes))


def snapshot(root):
    """Include staged blob IDs, unstaged bytes and both ends of renames."""
    raw = run_git(["status", "--porcelain=v1", "-z", "--no-renames", "-uall"], root)
    entries = {}
    for item in raw.split("\0"):
        if not item:
            continue
        name = item[3:]
        if name.startswith(".agent/"):
            continue
        path = root / name
        require(not path.is_dir() or path.is_symlink(), f"Inspect nested worktree: {name}")
        content = (["link", os.readlink(path)] if path.is_symlink() else
                   file_digest(path) if path.is_file() else None)
        entries[name] = [item[:2], content, []]
    if entries:
        for row in run_git(["ls-files", "--stage", "-z"], root).split("\0"):
            info, _, path = row.partition("\t")
            if path in entries:
                entries[path][2].append(info)
    return entries


def changed(root, base, head):
    require(run_git(["merge-base", base, head], root).strip() == base,
            "History diverged. Reconcile the feature base before continuing.")
    return sorted(filter(None, run_git(
        ["diff", "--no-renames", "--name-only", "-z", base, head, "--"], root
    ).split("\0")))


def audit_writer(root, start, before, owns):
    head = resolve_commit("HEAD", root)
    after = snapshot(root)
    touched = {p for p in before.keys() | after.keys() if before.get(p) != after.get(p)}
    if head != start:
        changed(root, start, head)  # refuse non-descendant history
        # Include edits reverted in a later commit and both sides of renames.
        history = run_git(["log", "--format=", "--name-only", "--no-renames", "-z",
                           "--diff-merges=first-parent", f"{start}..{head}", "--"], root)
        touched.update(filter(None, history.split("\0")))
    protected = {p for p in touched if set(classify_sensitive_path(p)) & {"ci", "guardrail_config"}}
    return {"head": head, "touched": sorted(touched), "dirty": sorted(after),
            "violations": sorted((touched - set(matches(touched, owns))) | protected | (touched & before.keys()))}


def strings(value, field):
    require(isinstance(value, list) and all(isinstance(v, str) and v.strip() for v in value),
            f"Expected a list of nonempty strings for {field}")
    return value


def read_json(path):
    def unique(pairs):
        obj = dict(pairs)
        require(len(obj) == len(pairs), f"Duplicate JSON key in {path.name}")
        return obj
    return json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique)


class Plan:
    def __init__(self, root):
        self.root = root
        require(Path(run_git(["rev-parse", "--show-toplevel"], root).strip()).resolve() == root,
                "Use the Git worktree root")
        self.agent = root / ".agent"
        require(self.agent.resolve() == self.agent, "Use a local .agent directory")
        self.config = read_json(self.agent / "workflow.json")
        cfg = self.config
        require(isinstance(cfg, dict) and not cfg.keys() - {"level", "base", "tasks", "flows", "fast", "full"},
                "Invalid workflow fields")
        self.base = cfg.get("base")
        require(isinstance(self.base, str) and re.fullmatch("[0-9a-f]{40}|[0-9a-f]{64}", self.base)
                and resolve_commit(self.base, root) == self.base, "base must be a fixed commit SHA")
        self.level = cfg.get("level")
        tasks = cfg.get("tasks")
        require(isinstance(tasks, dict) and tasks and self.level in ("M", "L"), "Expected M/L tasks")
        require(self.level == "L" or len(tasks) == 1, "Use L for multiple slices")
        self.flows = strings(cfg.get("flows", []), "flows")
        self.fast = strings(cfg.get("fast"), "fast")
        require(self.fast, "Specify the fast check argv")
        self.tasks = {}
        seen = set()
        for name, item in tasks.items():
            require(re.fullmatch(r"[a-zA-Z0-9_-]{1,60}", name) and name.lower() not in seen | {"final"},
                    f"Invalid or duplicate task ID: {name}")
            seen.add(name.lower())
            allowed = {"owns", "needs", "watch", "accept", "context", "evidence"}
            require(isinstance(item, dict) and not item.keys() - allowed, f"Invalid fields: {name}")
            require(isinstance(item.get("accept"), str) and item["accept"].strip(), f"Missing acceptance: {name}")
            for field in allowed - {"accept"}:
                values = strings(item.setdefault(field, []), field)
                if field != "needs":
                    for p in values:
                        local_path(p)
                        require((root / p).resolve().is_relative_to(root), f"Path outside worktree: {p}")
                        if field in ("owns", "watch"):
                            require(p.split("/")[0].lower() != ".agent", "Do not assign .agent as source")
                        if field == "evidence":
                            require(p.startswith(".agent/evidence/"), "Use .agent/evidence/ for runtime evidence")
            require(item["owns"], f"Missing ownership: {name}")
            self.tasks[name] = item
        self.final = next(iter(tasks))
        if self.level == "L":
            self.full = strings(cfg.get("full"), "full")
            require(self.full and self.flows, "L requires full check argv and flows")
            self.final = "final"
            self.tasks["final"] = dict(owns=[], watch=[], needs=list(tasks), context=[],
                                       evidence=[], accept="Review all flows across the branch")
        self.order = []
        visiting = set()

        def visit(name):
            require(name in self.tasks, f"Unknown dependency: {name}")
            require(name not in visiting, f"Dependency cycle: {name}")
            if name in self.order:
                return
            visiting.add(name)
            for dep in self.tasks[name]["needs"]:
                visit(dep)
            visiting.remove(name)
            self.order.append(name)

        for name in self.tasks:
            visit(name)
        self.revisions = {}
        for name in self.order:
            item = self.tasks[name]
            inputs = {p: file_digest(root / p) for p in item["context"]}
            self.revisions[name] = digest([self.base, self.level, item, inputs, self.command(name),
                                           self.flows if name == self.final else [],
                                           [self.revisions[d] for d in item["needs"]]])

    def command(self, name):
        return self.full if name == "final" else self.fast

    def conflicts(self, names):
        conflicts = []
        for i, first in enumerate(names):
            a = self.tasks[first]
            for second in names[i+1:]:
                b = self.tasks[second]
                if any(covers(x, y) or covers(y, x)
                       for x in a["owns"] + a["watch"] for y in b["owns"] + b["watch"]
                       if x in a["owns"] or y in b["owns"]):
                    conflicts.append([first, second])
        return conflicts
