# hohum-agents

**English** | [简体中文](./README.zh-CN.md)

A model-agnostic **star-topology multi-agent development specification** and **zero-dependency Python CLI delegation toolkit** for medium-to-large, long-lived software projects.

[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-3776AB.svg)](./skills/hohum-agents/scripts/delegate.py)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](./LICENSE)

[Quick Start](#quick-start) · [How It Works](#how-it-works) · [Roles](#roles) · [Guardrails](#core-guardrails) · [Documentation](#documentation)

![hohum-agents star-topology multi-agent workflow](./docs/assets/architecture-en.svg)

All handoffs pass through `.agent/` files and `Lead`; workers never cross-talk, silently bypass gates, or auto-switch models on failure.

## Quick Start

### 1. Install the Skill

Copy (or symlink/junction) `skills/hohum-agents/` into your agent host's skill directory:

- **Antigravity**: `~/.gemini/config/skills/hohum-agents/`
- **Claude Code**: `~/.claude/skills/hohum-agents/`
- **Project-scoped**: `<repo>/.agents/skills/hohum-agents/`

### 2. Configure Local Model Routing & Smoke-Test

Copy the example routing map into a git-ignored local override and verify your runners and sandboxes:

```bash
cp skills/hohum-agents/scripts/roles.example.json skills/hohum-agents/scripts/roles.local.json
python skills/hohum-agents/scripts/delegate.py --smoke-test --probe-sandboxes
```

> [!TIP]
> If your CLI binaries are not on global `PATH`, set `DSH_BIN` or `CODEX_BIN` before running the smoke test.

### 3. Run Repository Unit Tests (No External Models Required)

```bash
python -m unittest discover -s tests -p "test_*.py" -v
```

### Example Prompt

> Read `hohum-agents/SKILL.md`. Classify this change as S/M/L, inspect the repository before asking blocking questions, and produce `.agent/design.md` plus a sliced plan before any implementation begins.

## How It Works

`Lead` scales orchestration overhead strictly to task risk:

| Level | When to Use | Execution Path |
| :--- | :--- | :--- |
| **S (Small)** | 1–2 known files, tiny change, no contract impact | Lead edits directly -> `verify:fast` -> deliver (0 subagents) |
| **M (Medium)** | 3–10 files, non-trivial logic/UI, or light exploration | Optional Scout/Design Advisor -> short brief -> Builder -> `verify:fast` -> independent Checker -> fix & retest |
| **L (Large)** | Cross-module, 0->1 feature, schema/public contract, or high ambiguity | Clarify -> `design.md` + context-free Builder check + human sign-off -> sliced `plan.md` -> confirm role models -> per-slice loop -> `verify:full` + whole-branch Checker |

## Roles

| Role | Access | Responsibility |
| :--- | :--- | :--- |
| **Lead** | Read/Write | Plans slices, settles contracts, dispatches briefs, adjudicates breakers, and discloses `Ruling:` entries |
| **Scout** | Read-Only | Maps large codebases and call chains into concise file/line findings |
| **Builder** (`builder-mech`, `builder-escalation`) | Bounded Write | Implements assigned slices with public-interface tests; round-3 escalation uses fresh eyes |
| **Checker** | Read-Only | Cross-model independent verification returning a standalone `Verdict: PASS` or `Verdict: FAIL` |
| **Tech / Design Advisor** | Read-Only | On-demand architecture root-cause diagnosis or UI/UX layout & screenshot critique |

## Core Guardrails

- **Clear On-the-Loop Boundaries**: Protects 6 non-defaultable decisions, confirms configured role models before Slice 1 and initial UI screenshots before polish, and pauses on 5 red lines or any model/sandbox failure (zero silent fallback).
- **3-Round Fix Cap**: Rounds 1–2 resume the original implementer; round 3 escalates to `builder-escalation`; past round 3 trips the breaker for `Lead` (plus `Tech Advisor` if structural) to log an explicit `Ruling:`.
- **Long-Term Anti-Rot Separation**: Keeps ephemeral `.agent/` handoffs out of Git while storing durable truth in `AGENTS.md`, `docs/ARCHITECTURE.md`, and `docs/glossary.md`.
- **Hardened Stdlib-Only Bridge**: Python 3.10+ scripts offload verbose JSONL logs to `.agent/logs/`, verify read-only git trees before/after runs, and bind reviews and delivery gates to fixed commit SHAs.

<details>
<summary><strong>Tracked M/L workflow commands (`.agent/workflow.json`)</strong></summary>

For tracked M/L work in a Git worktree, declare file ownership, dependencies, watched callers, and acceptance in `.agent/workflow.json`. Full guide: [workflow.md](./skills/hohum-agents/references/workflow.md) | [中文指南](./skills/hohum-agents/references/workflow.zh-CN.md).

```text
python skills/hohum-agents/scripts/workflow.py status
python skills/hohum-agents/scripts/workflow.py context <TASK_ID>
python skills/hohum-agents/scripts/delegate.py --role builder --task <TASK_ID> --prompt-file .agent/tasks/<TASK_ID>-brief.md
python skills/hohum-agents/scripts/workflow.py verify <TASK_ID> -- <approved check argv>
python skills/hohum-agents/scripts/delegate.py --role checker --task <TASK_ID>
python skills/hohum-agents/scripts/workflow.py gate
python skills/hohum-agents/scripts/workflow.py closeout
```

- `delegate.py --task <ID>` enforces preflight and post-run ownership audits without auto-reverting dirty files.
- `workflow.py gate` exits `0` only when candidate SHA, evidence, task approvals, and whole-branch L-level reviews all pass.
- Custom local role prompts must emit a standalone `Verdict: PASS` / `Verdict: FAIL` (Checker) or `STATUS: DONE` / `DONE_WITH_CONCERNS` / `NEEDS_CONTEXT` / `BLOCKED` (Builder).

</details>

<details>
<summary><strong>Repository layout</strong></summary>

```text
hohum-agents/
├── README.md                                 # English overview (default entry)
├── README.zh-CN.md                           # Simplified Chinese overview
├── AGENTS.md                                 # Repository collaboration contract
├── docs/                                     # Model-agnostic architecture specs (bilingual)
│   ├── assets/                               # Explanatory SVGs + data-driven generator script
│   ├── en/                                   # architecture, human-in-the-loop, fault-recovery, references
│   └── zh-CN/                                # Simplified Chinese specification suite
├── skills/hohum-agents/                      # Portable orchestration skill
│   ├── SKILL.md                              # Primary dispatch instructions
│   ├── references/
│   │   ├── contracts-and-guardrails.md       # Role contracts, red lines & recovery checklists
│   │   ├── workflow.md                       # Tracked M/L local workflow guide (EN)
│   │   └── workflow.zh-CN.md                 # Tracked M/L local workflow guide (zh-CN)
│   └── scripts/
│       ├── delegate.py                       # Hardened CLI bridge (Python 3.10+ stdlib)
│       ├── pack_diff.py                      # Deterministic fixed-SHA review diff packager
│       ├── workflow.py                       # Tracked M/L status, verify, gate & closeout CLI
│       ├── flow_plan.py                      # Workflow plan validation & ownership graph
│       ├── roles.example.json                # Example role-to-model routing map
│       └── patches/                          # Example headless runner patch overlays
├── templates/codex-agents/                   # Codex custom role TOML templates
└── tests/                                    # Zero-external-model unit tests (scripts & workflow)
```

</details>

## Documentation

| Document | English | 简体中文 |
| :--- | :--- | :--- |
| **Skill Dispatch SOP** | [SKILL.md](./skills/hohum-agents/SKILL.md) | — |
| **Tracked Feature Workflow** | [workflow.md](./skills/hohum-agents/references/workflow.md) | [workflow.zh-CN.md](./skills/hohum-agents/references/workflow.zh-CN.md) |
| **Architecture Specification** | [architecture.md](./docs/en/architecture.md) | [architecture.md](./docs/zh-CN/architecture.md) |
| **Human-in-the-Loop & Clarification** | [human-in-the-loop.md](./docs/en/human-in-the-loop.md) | [human-in-the-loop.md](./docs/zh-CN/human-in-the-loop.md) |
| **Quota & Fault Recovery Runbook** | [fault-recovery.md](./docs/en/fault-recovery.md) | [fault-recovery.md](./docs/zh-CN/fault-recovery.md) |
| **Section-by-Section Reference Index** | [references.md](./docs/en/references.md) | [references.md](./docs/zh-CN/references.md) |

## License

[MIT](./LICENSE)

---

<p align="center">
  <a href="https://hohum.cc/">
    <picture>
      <source media="(prefers-color-scheme: dark)" srcset="./docs/assets/cat-ho-hum-night.svg" />
      <source media="(prefers-color-scheme: light)" srcset="./docs/assets/cat-ho-hum-day.svg" />
      <img alt="ho-hum — You sleep, the cat handles the rest" src="./docs/assets/cat-ho-hum-day.svg" width="136" />
    </picture>
  </a>
</p>
