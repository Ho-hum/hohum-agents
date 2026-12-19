#!/usr/bin/env python3
"""Local feature workflow. No daemon, model calls, Git writes or automatic retries."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import uuid
from contextlib import contextmanager

from flow_plan import (Plan, audit_writer, changed, file_digest, matches, read_json,
                       require, resolve_commit, snapshot)

NEXT = {"ready": "build or adopt", "built": "verify", "verified": "checker",
        "waiting": "resolve upstream tasks", "fix": "fix findings", "reverify": "inspect impact, verify",
        "interrupted": "inspect and recover", "running": "check liveness before recovery",
        "blocked": "reconcile with Lead", "accepted": "no new dispatch"}


@contextmanager
def exclusive(root):
    """One mutating step per checkout. The OS releases this lock on process exit."""
    agent = root / ".agent"
    require(agent.resolve() == agent, "Use a local .agent directory")
    with (agent / "workflow.lock").open("a+b") as lock:
        try:
            if os.name == "nt":
                import msvcrt
                lock.seek(0)
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise ValueError("Workflow busy. Do not duplicate an active run.") from exc
        yield


class Workflow:
    def __init__(self, root):
        self.root = root
        self.plan = Plan(root)
        self.path = self.plan.agent / "workflow-state.json"
        self.data = read_json(self.path) if self.path.exists() else {"base": self.plan.base, "records": {}}
        require(self.data["base"] == self.plan.base, "Feature base changed. Archive the prior state first.")
        self.records = self.data["records"]
        self.head = resolve_commit("HEAD", root)
        self.changes = changed(root, self.plan.base, self.head)
        self.dirty = snapshot(root)
        self.status = {}
        self.impacts = {}
        diffs = {self.head: []}
        for name in self.plan.order:
            item = self.plan.tasks[name]
            rec = self.records.get(name, {})
            state = rec.get("state", "ready")
            prior = rec.get("head", self.head)
            if prior not in diffs:
                diffs[prior] = changed(root, prior, self.head)
            affected = matches(diffs[prior], item["owns"] + item["watch"])
            reasons = []
            if rec and rec.get("revision") != self.plan.revisions[name]:
                reasons.append("plan or context changed")
            if affected:
                reasons.extend(affected)
            if prior != self.head and (name == self.plan.final or state != "accepted"):
                reasons.append("HEAD moved")
            for dep in item["needs"]:
                if self.status[dep] != "accepted":
                    reasons.append("waiting for " + dep)
                elif rec and rec.get("dependencies", {}).get(dep) != self.records[dep].get("review_id"):
                    reasons.append("new upstream review: " + dep)
            if state in ("verified", "accepted"):
                reasons.extend(self.check_evidence(rec, name))
            if state not in ("interrupted", "running", "blocked"):
                if any(self.status[d] != "accepted" for d in item["needs"]):
                    state = "waiting"
                elif reasons and rec:
                    state = "reverify"
            self.impacts[name] = reasons
            self.status[name] = state

    def check_evidence(self, rec, name):
        errors = []
        verify = rec.get("verification") or {}
        if (verify.get("head") != rec["head"] or verify.get("exit_code") != 0
                or verify.get("argv") != self.plan.command(name)
                or verify.get("whole_branch") != (name == "final")
                or (name == self.plan.final and verify.get("base") != self.plan.base)):
            errors.append("verification mismatch")
        if rec["state"] == "accepted":
            review = rec.get("review") or {}
            if (review.get("head") != rec["head"] or review.get("verdict") != "PASS"
                    or review.get("readonly_audit") != "clean" or not rec.get("review_id")
                    or review.get("verification_id") != verify.get("id")):
                errors.append("review mismatch")
        expected = set(self.plan.tasks[name]["evidence"])
        expected.update([verify.get("log"), verify.get("packet")])
        if rec["state"] == "accepted":
            expected.add(review.get("receipt"))
        files = rec.get("files", {})
        if not all(expected) or not expected.issubset(files):
            errors.append("missing evidence")
        for rel, checksum in files.items():
            path = self.root / rel
            if (not path.resolve().is_relative_to(self.plan.agent) or not path.is_file()
                    or file_digest(path) != checksum):
                errors.append("missing or changed: " + rel)
        return errors

    def save(self):
        temp = self.path.with_suffix(f".{uuid.uuid4().hex}.tmp")
        with temp.open("x", encoding="utf-8") as fp:
            json.dump(self.data, fp, indent=2, ensure_ascii=False)
            fp.flush()
            os.fsync(fp.fileno())
        os.replace(temp, self.path)

    def check_task(self, name):
        require(name in self.status, f"Unknown task: {name}")
        active = [n for n, rec in self.records.items() if rec["state"] == "running"]
        require(not active, f"Interrupted or active: {active}. Inspect before recovery.")
        require(self.status[name] != "waiting", f"Unresolved dependencies: {self.impacts[name]}")

    def next_step(self, name):
        state = self.status[name]
        if name == "final" and state in ("ready", "fix"):
            return "verify full branch" if state == "ready" else "fix affected slices first"
        if state == "ready" and matches(self.dirty, self.plan.tasks[name]["owns"]):
            return "resolve ownership overlap"
        return NEXT[state]

    def context(self, name):
        require(name in self.status, f"Unknown task: {name}")
        rec = self.records.get(name, {})
        item = self.plan.tasks[name]
        return {"task": name, "state": self.status[name], "head": self.head, "next": self.next_step(name),
                "base": rec.get("base", self.head), "check": self.plan.command(name),
                "accept": item["accept"], "owns": item["owns"], "watch": item["watch"],
                "context": item["context"], "evidence": item["evidence"],
                "needs": {d: {"state": self.status[d], "accept": self.plan.tasks[d]["accept"],
                              "review": (self.records.get(d, {}).get("review") or {}).get("receipt")}
                          for d in item["needs"]},
                "reason": rec.get("reason"), "impact": self.impacts[name],
                "prior_findings": rec.get("prior_findings"),
                "last_run": rec.get("run_id"), "builder_session": rec.get("builder_session"),
                "verification": rec.get("verification"), "review": rec.get("review"),
                "flows": self.plan.flows if name == self.plan.final else []}

    def report(self):
        candidates = [n for n, state in self.status.items() if state == "ready"]
        conflicts = self.plan.conflicts(candidates)
        batch = []
        for name in candidates:
            if (name != "final" and not matches(self.dirty, self.plan.tasks[name]["owns"])
                    and not any([other, name] in conflicts for other in batch)):
                batch.append(name)
        owns = [p for item in self.plan.tasks.values() for p in item["owns"]]
        outside = sorted(set(self.changes) - set(matches(self.changes, owns)))
        blockers = [n for n, state in self.status.items() if state != "accepted"]
        stale = sorted(set(self.records) - self.status.keys())
        return {"head": self.head, "tasks": self.status, "impact": self.impacts,
                "next": {n: self.next_step(n) for n in blockers},
                "parallel_read_candidates": [n for n in candidates if n != "final"],
                "independent_worktrees": batch, "conflicts": conflicts,
                "dirty": sorted(self.dirty), "outside_plan": outside, "removed_tasks": stale,
                "deliverable": bool(self.changes) and not (self.dirty or blockers or outside or stale)}

    def bind(self, name, state, **values):
        rec = self.records.setdefault(name, {})
        rec.update(state=state, revision=self.plan.revisions[name], head=self.head,
                   dependencies={d: self.records[d]["review_id"] for d in self.plan.tasks[name]["needs"]})
        rec.update(values)
        self.save()

    def begin(self, name, role, run_id):
        self.check_task(name)
        item, state = self.plan.tasks[name], self.status[name]
        rec = self.records.setdefault(name, {})
        if role == "checker":
            require(state == "verified" and not self.dirty, "Verify this clean candidate before review")
        else:
            require(name != "final" and state in ("ready", "fix", "reverify"),
                    f"Cannot start a writer in {state}")
            overlap = matches(self.dirty, item["owns"])
            require(not overlap, f"Existing user changes overlap: {overlap}. Use a separate worktree.")
            rec.setdefault("base", self.plan.base if self.plan.level == "M" else self.head)
            rec["before"] = self.dirty
        context = self.context(name)
        self.bind(name, "running", start=self.head, role=role, run_id=run_id, reason=None)
        return json.dumps(context, ensure_ascii=False)

    def finish(self, name, summary):
        rec = self.records[name]
        role = rec["role"]
        require(summary["run_id"] == rec["run_id"], "Wrong run ID")
        state, reason = "interrupted", summary.get("error")
        if role != "checker":
            audit = audit_writer(self.root, rec["start"], rec["before"], self.plan.tasks[name]["owns"])
            summary["ownership"] = audit
            rec["builder_session"] = summary.get("session_id")
            rec["audit"] = audit
            if audit["violations"]:
                state, reason = "blocked", "Out of scope: " + ", ".join(audit["violations"])
                summary.update(ok=False, error=reason)
            elif summary["ok"]:
                status = summary["builder_status"]
                if status != "DONE" or audit["head"] == rec["start"] or matches(audit["dirty"], self.plan.tasks[name]["owns"]):
                    state, reason = "blocked", f"Check Builder status and committed work: {status}"
                else:
                    state = "built"
            self.head = audit["head"]
        elif summary["ok"] and summary["readonly_audit"] == "clean":
            verdict = summary["checker_verdict"]
            receipt = f".agent/logs/checker-{rec['run_id']}.receipt.json"
            review = dict(head=self.head, verdict=verdict, readonly_audit="clean",
                          verification_id=rec["verification"]["id"], receipt=receipt)
            path = self.root / receipt
            path.write_text(json.dumps({**review, "reply": summary["reply"]}), encoding="utf-8")
            rec["review"] = review
            rec["files"][receipt] = file_digest(path)
            rec["review_id"] = rec["run_id"]
            state = "accepted" if verdict == "PASS" else "fix"
            if verdict == "FAIL":
                rec["prior_findings"] = receipt
                rec["failed_head"] = self.head
            else:
                rec.pop("prior_findings", None)
                rec.pop("failed_head", None)
        if Plan(self.root).revisions[name] != self.plan.revisions[name]:
            state, reason = "blocked", "Plan changed during execution"
        self.bind(name, state, reason=reason)
        summary["task_state"] = state

    def verify(self, name, argv):
        self.check_task(name)
        require(not self.dirty, "Verification requires a clean worktree")
        require(argv == self.plan.command(name), "Pass the exact approved check argv after --")
        rec = self.records.setdefault(name, {})
        require(self.status[name] in ("built", "reverify", "verified", "fix")
                or (name == "final" and self.status[name] == "ready"),
                "Build or adopt the committed slice first")
        require(rec.get("failed_head") != self.head, "Resolve findings first")
        base = self.plan.base if name == self.plan.final else rec["base"]
        require(changed(self.root, base, self.head), "Empty review range")
        run_id = uuid.uuid4().hex
        log = f".agent/logs/verify-{run_id}.log"
        packet = f".agent/tasks/review-{run_id}.md"
        for rel in (log, packet):
            require((self.root / rel).resolve().is_relative_to(self.plan.agent), "External artifact path")
            (self.root / rel).parent.mkdir(parents=True, exist_ok=True)
        evidence = self.plan.tasks[name]["evidence"]
        old_times = {p: (self.root / p).stat().st_mtime_ns for p in evidence if (self.root / p).is_file()}
        self.bind(name, "running", role="verify", start=self.head, run_id=run_id, base=base,
                  files={}, review=None, review_id=None, verification=None, reason=None)
        with (self.root / log).open("xb") as output:
            rc = subprocess.run(argv, cwd=self.root, stdout=output, stderr=subprocess.STDOUT).returncode
        if rc:
            self.bind(name, "fix", reason=f"Check exited {rc}: {log}")
            raise ValueError(f"Verification failed: {log}")
        require(resolve_commit("HEAD", self.root) == self.head and not snapshot(self.root)
                and Plan(self.root).revisions[name] == self.plan.revisions[name],
                "Candidate changed during verification. Inspect and recover.")
        cmd = [sys.executable, str(Path(__file__).with_name("pack_diff.py")), "--base", base,
               "--head", self.head, "--verify-source", "independent", "--verify-commit", self.head,
               "--verify-cmd", subprocess.list2cmdline(argv), "--verify-log", log,
               "--verify-exit-code", "0", "--out", packet, "--json"]
        if name == "final":
            cmd.append("--whole-branch")
            for flow in self.plan.flows:
                cmd.extend(["--dataflow", flow])
        meta = json.loads(subprocess.check_output(cmd, cwd=self.root,
                                                 env={**os.environ, "PYTHONIOENCODING": "utf-8"}))
        require(meta["head_sha"] == meta["worktree_head_sha"] == self.head and
                meta["whole_branch"] == (name == "final"), "Review packet mismatch")
        for p in evidence:
            path = self.root / p
            if (not path.is_file() or not path.stat().st_size
                    or old_times.get(p) == path.stat().st_mtime_ns):
                self.bind(name, "built", reason=f"Missing or stale evidence: {p}")
                raise ValueError(f"Check must produce fresh runtime evidence: {p}")
        files = {rel: file_digest(self.root / rel) for rel in [log, packet, *evidence]}
        verification = dict(id=run_id, head=self.head, argv=argv, exit_code=rc,
                            base=base, whole_branch=meta["whole_branch"], packet=packet,
                            log=log, truncated=meta["truncated"])
        if rec.get("failed_head") and name != "final":
            verification["fix_range"] = f"{rec['failed_head']}..{self.head}"
        self.bind(name, "verified", files=files, verification=verification)
        return verification

    def adopt(self, name, base):
        """Explicit handoff for Lead edits or manually reconciled work."""
        self.check_task(name)
        require(name != "final" and not self.dirty, "Adopt a clean slice only")
        require(self.status[name] in ("ready", "fix", "reverify", "blocked"),
                "Reconcile interrupted work before adopting")
        require(resolve_commit(base, self.root) == base, "Use a fixed slice base SHA")
        changed(self.root, self.plan.base, base)
        files = changed(self.root, base, self.head)
        require(files and matches(files, self.plan.tasks[name]["owns"]) == files,
                "Empty slice or changed files outside ownership")
        rec = self.records.get(name, {})
        self.bind(name, "built", base=rec.get("base", base), reason="Lead adopted committed work")

    def recover(self, name):
        require(self.status.get(name) in ("running", "interrupted", "blocked"), "Nothing to recover")
        rec = self.records[name]
        require(not self.dirty, "Inspect dirty changes first. Recovery never resets files.")
        if rec["role"] == "checker":
            state = "verified" if self.head == rec["start"] and not self.check_evidence(rec, name) else "built"
        elif rec["role"] == "verify":
            state = "built"
        else:
            audit = audit_writer(self.root, rec["start"], rec["before"], self.plan.tasks[name]["owns"])
            require(not audit["violations"], f"Inspect scope before adopting: {audit['violations']}")
            state = "built" if self.head != rec["start"] else "ready"
        # Preserve the old binding so changed instructions still invalidate the receipt.
        rec.update(state=state, reason="Manually reconciled")
        self.save()

    def closeout(self):
        """Propose bookkeeping actions only. Never edit long-term project docs."""
        ledger = self.plan.agent / "ledger.md"
        lines = ledger.read_text(encoding="utf-8-sig").splitlines() if ledger.exists() else []
        docs = [self.root / "AGENTS.md", self.root / "docs/ARCHITECTURE.md",
                *sorted((self.root / "docs/adr").glob("*.md"))]
        rules, duplicates, conflicts = {}, [], []
        for path in docs:
            if not path.is_file():
                continue
            for line_no, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
                tag, _, value = line.strip().lstrip("- ").partition(":")
                if not (tag.startswith("Rule[") and tag.endswith("]")):
                    continue
                loc = f"{path.relative_to(self.root).as_posix()}:{line_no}"
                if tag in rules:
                    old, prior = rules[tag]
                    bucket = duplicates if value.strip() == old else conflicts
                    bucket.append([tag, prior, loc])
                else:
                    rules[tag] = (value.strip(), loc)
        stale = []
        for path in docs:
            if path.is_file():
                for n, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
                    for target in re.findall(r"\[[^\]]+\]\(([^#\s)]+)(?:#[^)]*)?\)", line):
                        link = path.parent / target
                        if (":" not in target and not target.startswith("/") and
                                link.resolve().is_relative_to(self.root) and not link.exists()):
                            stale.append(f"{path.relative_to(self.root).as_posix()}:{n} -> {target}")
        return {**self.report(), "stale_links": stale,
                "adr_candidates": [s for s in lines if "Ruling:" in s and "[architecture]" in s],
                "deferred": [s for s in lines if "deferred" in s.lower()],
                "duplicate_rules": duplicates, "review_conflicts": conflicts}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cwd", type=Path, default=Path.cwd())
    subs = parser.add_subparsers(dest="action", required=True)
    for action in ("status", "gate", "closeout", "context", "adopt", "recover", "verify"):
        sub = subs.add_parser(action)
        if action in ("context", "adopt", "recover", "verify"):
            sub.add_argument("task")
        if action == "recover":
            sub.add_argument("--confirm-stopped", action="store_true", required=True)
        if action == "adopt":
            sub.add_argument("--base", required=True)
        if action == "verify":
            sub.add_argument("argv", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    root = args.cwd.resolve()
    try:
        if args.action in ("adopt", "recover", "verify"):
            with exclusive(root):
                flow = Workflow(root)
                if args.action == "adopt":
                    flow.adopt(args.task, args.base)
                elif args.action == "recover":
                    flow.recover(args.task)
                else:
                    flow.verify(args.task, args.argv)
                result = Workflow(root).context(args.task)
        elif args.action == "gate":
            with exclusive(root):
                flow = Workflow(root)
                result = flow.report()
                require(resolve_commit("HEAD", root) == flow.head and snapshot(root) == flow.dirty,
                        "Worktree changed during delivery check")
        else:
            flow = Workflow(root)
            if args.action == "context":
                result = flow.context(args.task)
            elif args.action == "closeout":
                result = flow.closeout()
            else:
                result = flow.report()
        print(json.dumps(result, indent=2))
        return int(args.action == "gate" and not result["deliverable"])
    except (KeyError, ValueError, OSError, RuntimeError, subprocess.SubprocessError) as exc:
        print(json.dumps({"error": str(exc), "deliverable": False}))
        return 2


if __name__ == "__main__":
    sys.exit(main())
