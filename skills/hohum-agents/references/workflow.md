# Local feature workflow

[简体中文](workflow.zh-CN.md) · [Main instructions](../SKILL.md)

Use a Git worktree with an initial commit and ignored `.agent/`. Track one feature per worktree. Leave S changes, design checks and read-only exploration on their existing paths. For M/L implementation, Lead records the approved scope before dispatch. Run commands from the target repository root or supply `--cwd` before the subcommand. Substitute the installed scripts directory for `<scripts>`.

## Plan

Save UTF-8 JSON to `.agent/workflow.json`. Replace the placeholder with the complete commit ID before implementation. Adapt the paths and commands and create the referenced brief.

```json
{
  "level": "M",
  "base": "<full SHA from git rev-parse HEAD before work>",
  "fast": ["python", "-m", "unittest", "discover", "-s", "tests"],
  "tasks": {
    "export": {
      "owns": ["src/export/", "tests/test_export.py"],
      "watch": ["src/checkout.py"],
      "needs": [],
      "accept": "The downloaded CSV contains the same fields as the preview.",
      "context": [".agent/tasks/export-brief.md"],
      "evidence": []
    }
  }
}
```

- `owns` contains exact relative file names or directory prefixes ending in slash. No globs. Declare affected callers and boundaries under `watch`. The workflow checks those paths and dependency edges. It cannot infer arbitrary language call graphs.
- `needs` lists prerequisite task IDs. Unknown IDs and cycles are errors. Use stable briefs or contracts for `context`. Changed bytes invalidate the review and affect downstream tasks. Keep mutable reports and logs out of this list.
- `evidence` lists optional nonempty files under `.agent/evidence/` that the check must create or refresh. The check creates directories as needed. The workflow checks timestamps and content digests. Checker judges the actual behavior.
- M has one task. L supports multiple tasks and requires top-level `"full": ["npm","run","verify:full"]` and `"flows": ["input to export"]` or project equivalents. Use the correct executable for the host, e.g. `npm.cmd` on Windows. L reserves `final` for the whole branch.
- Review both argv arrays. Only explicit command-line arguments matching the plan are run. Never put credentials in commands or briefs.

## Handoff

Use each step only when the prior result warrants it. Complete the required model and human confirmations first.

```text
python <scripts>/workflow.py status
python <scripts>/workflow.py context export
python <scripts>/delegate.py --role builder --task export --prompt-file .agent/tasks/export-brief.md
python <scripts>/workflow.py verify export -- python -m unittest discover -s tests
python <scripts>/delegate.py --role checker --task export
python <scripts>/workflow.py gate
python <scripts>/workflow.py closeout
```

1. `status` lists impact, next actions, conflicts and potential independent work. Read-only exploration can overlap. Serialize writes in the checkout. Independent worktree suggestions use declared paths only. Integrate and verify commits on the target branch before delivery.
2. Builder preflight rejects existing overlapping edits. The post-run audit includes commits, staged and unstaged changes, untracked files, existing dirty content and both sides of renames. Violations block progress and leave the files intact. The host must enforce runtime permissions. Git-ignored artifacts and transient edits reverted before the audit are outside its guarantees.
3. Require a standalone `STATUS: DONE`, `STATUS: DONE_WITH_CONCERNS`, `STATUS: NEEDS_CONTEXT` or `STATUS: BLOCKED`. Only DONE with a commit can advance automatically. For an approved direct change, run `workflow.py adopt export --base <fixed-slice-base>` after checking the commit. Then verify and review it.
4. Verification requires a clean candidate, runs the agreed command, saves logs and evidence and packs the review. A changed checkout cannot advance. Inspect failures to distinguish infrastructure interruptions from quality fixes.
5. Start Checker fresh. End each initial or scoped review with one standalone `Verdict: PASS` or `Verdict: FAIL`. A valid FAIL completes the call but requires a fix. Re-verify and review the recorded `fix_range`, previous finding IDs and affected callers. Reconcile malformed reports and repeat the review without spending a quality round.
6. L requires `workflow.py verify final -- <full argv>` and `delegate.py --role checker --task final` after all slices. Report `Coverage Scope:` with direct and indirect coverage. Route fixes back to the affected slices, then repeat the whole-branch checks.
7. Deliver that SHA only on `gate` exit 0 and `deliverable=true`. Exit 1 indicates a blocked delivery. Exit 2 indicates an execution, argument or configuration error. The gate checks recorded evidence, candidate revision, task approvals, worktree and undeclared changes. It cannot approve sensitive changes, merge or release.

## Recovery and closeout

- On handoff read `status`, then `context <ID>`. Before `recover <ID> --confirm-stopped`, inspect Git, logs and report, confirm the process and children stopped and obtain any required decision. Recovery retains commits, reconciles the next step and leaves dirty files alone. No automatic retries or model changes.
- Edit acceptance, watched paths or stable briefs when requirements change. Check `impact` and downstream readiness. Archive and reconcile before rebasing, changing the base or removing recorded tasks. Never hand-edit `workflow-state.json` to manufacture approval.
- `closeout` proposes ADR candidates from `Ruling: [architecture]` entries in `.agent/ledger.md` and surfaces deferred items. It checks relative links and compares explicit `Rule[id]: text` lines across AGENTS.md, docs/ARCHITECTURE.md and docs/adr/*.md. Review textual differences manually. It never changes policies or docs.
- The local lock coordinates tracked commands in one checkout. Coordinate manual changes, external worktrees and trusted verification commands separately. Promote durable decisions before archiving temporary files.
