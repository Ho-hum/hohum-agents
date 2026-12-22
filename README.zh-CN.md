# hohum-agents

[English](./README.md) | **简体中文**

面向中大型、需长期维护软件项目的 **星形多 Agent 协同开发规范** 与 **零第三方依赖 Python CLI 调度套件**，完全解耦具体大模型与宿主生态。

[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-3776AB.svg)](./skills/hohum-agents/scripts/delegate.py)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](./LICENSE)

[快速开始](#快速开始) · [工作流机制](#工作流机制) · [角色体系](#角色体系) · [核心护栏](#核心护栏) · [配套文档](#配套文档)

![hohum-agents 星形多 Agent 协同编排架构](./docs/assets/architecture-zh-CN.svg)

所有任务交接均经 `.agent/` 文件与 `Lead` 中转；子角色互不私联，遇到门禁或模型故障绝不静默绕过或自动切换备选模型。

## 快速开始

### 1. 安装 Skill

将 `skills/hohum-agents/` 复制（或软链接 / Windows Junction 挂载）到所用 Agent 宿主的技能目录：

- **Antigravity**：`~/.gemini/config/skills/hohum-agents/`
- **Claude Code**：`~/.claude/skills/hohum-agents/`
- **项目级共享**：`<repo>/.agents/skills/hohum-agents/`

### 2. 配置本地模型路由并运行探活测试

将示例路由表复制为本地覆盖文件（已加入 `.gitignore`），随后探活本机 CLI 与目标沙盒：

```bash
cp skills/hohum-agents/scripts/roles.example.json skills/hohum-agents/scripts/roles.local.json
python skills/hohum-agents/scripts/delegate.py --smoke-test --probe-sandboxes
```

> [!TIP]
> 若本机 CLI 不在全局 `PATH` 中，运行前通过环境变量 `DSH_BIN` 或 `CODEX_BIN` 指定可执行文件路径。

### 3. 运行本仓库单元测试（无需外部模型）

```bash
python -m unittest discover -s tests -p "test_*.py" -v
```

### 示例提示词

> 先阅读 `hohum-agents/SKILL.md`。按 S/M/L 评估本次需求级别，先只读排查仓库再提出阻断性澄清问题；动工前先输出 `.agent/design.md` 与切片计划。

## 工作流机制

`Lead` 严格按改动风险匹配调度成本，避免小改动过度编排：

| 级别 | 适用场景 | 执行路径 |
| :--- | :--- | :--- |
| **S（小型）** | 1–2 个已知文件、小改、不影响公开契约或数据结构 | Lead 直接编辑 -> `verify:fast` -> 交付（零子代理） |
| **M（中型）** | 3–10 个文件、非平凡逻辑/界面、需局部探索 | 按需 Scout/Design 顾问 -> 精简任务单 -> Builder -> `verify:fast` -> 独立 Checker -> 修复复测 |
| **L（大型）** | 跨模块、0->1 新功能、改动 Schema/公开接口或高不确定性 | 澄清 -> `design.md` + 无上下文 Builder check + 人工签字 -> 切片 `plan.md` -> 确认模型 -> 逐片闭环 -> `verify:full` + 整分支终审 |

## 角色体系

| 角色 | 权限 | 核心职责 |
| :--- | :--- | :--- |
| **Lead** | 读写 | 拆解切片、敲定接口、派发任务单、处理熔断裁决并公开所有 `Ruling:` 记录 |
| **Scout** | 只读 | 侦察大型代码库，输出带行号的关键路径与调用依赖摘要 |
| **Builder**（`builder-mech`、`builder-escalation`） | 限定范围写 | 按任务归属实现代码并补公开接口测试；第 3 轮升级以全新视角介入 |
| **Checker** | 只读 | 跨模型独立审查，严格返回单独一行的 `Verdict: PASS` 或 `Verdict: FAIL` |
| **Tech / Design 顾问** | 只读 | 按需介入架构根因诊断，或负责界面层级规范与双端截图盲评 |

## 核心护栏

- **清晰的人类在环边界**：守住 6 类不可默认事项，Slice 1 前确认各角色当前模型、首片 UI 确认初版截图后再盲评；触发 5 条红线或模型/沙盒故障时立即暂停，永不自动降级切模型。
- **3 轮修复熔断**：1–2 轮由原实现方续接修复，第 3 轮派发 `builder-escalation`，超限即触发熔断由 `Lead`（结构性问题会同 `Tech Advisor`）裁定并记入 `Ruling:`。
- **长期防腐化分层**：临时交接物留在 git-ignored 的 `.agent/`，长期架构真源沉淀在 `AGENTS.md`、`docs/ARCHITECTURE.md` 与 `docs/glossary.md`。
- **零依赖硬化脚本**：Python 3.10+ 标准库实现 JSONL 解析与 `.agent/logs/` 日志卸载、只读工作区零改动核验，并将审查与交付门禁绑定固定提交 SHA。

<details>
<summary><strong>Tracked M/L 进度跟踪与交付门禁（`.agent/workflow.json`）</strong></summary>

对于 Git 工作树中的 M/L 委派任务，可在 `.agent/workflow.json` 声明文件归属、前置依赖、关联调用方和验收条件。完整操作手册：[中文指南](./skills/hohum-agents/references/workflow.zh-CN.md) | [English](./skills/hohum-agents/references/workflow.md)。

```text
python skills/hohum-agents/scripts/workflow.py status
python skills/hohum-agents/scripts/workflow.py context <TASK_ID>
python skills/hohum-agents/scripts/delegate.py --role builder --task <TASK_ID> --prompt-file .agent/tasks/<TASK_ID>-brief.md
python skills/hohum-agents/scripts/workflow.py verify <TASK_ID> -- <approved check argv>
python skills/hohum-agents/scripts/delegate.py --role checker --task <TASK_ID>
python skills/hohum-agents/scripts/workflow.py gate
python skills/hohum-agents/scripts/workflow.py closeout
```

- `delegate.py --task <ID>` 派发前检查已有脏改动，结束后审计提交、暂存与未跟踪文件，绝不自动回滚用户文件。
- `workflow.py gate` 仅在候选 SHA、验收证据、各任务审查及 L 级整分支终审全部通过时才返回退出码 `0`。
- 自定义本地角色提示词需遵守协议：Checker 输出单独一行的 `Verdict: PASS` / `Verdict: FAIL`，Builder 输出 `STATUS: DONE` / `DONE_WITH_CONCERNS` / `NEEDS_CONTEXT` / `BLOCKED`。

</details>

<details>
<summary><strong>目录结构</strong></summary>

```text
hohum-agents/
├── README.md                                 # 英文总览（默认入口）
├── README.zh-CN.md                           # 简体中文总览
├── AGENTS.md                                 # 本仓库协作契约
├── docs/                                     # 通用、模型无关的完整架构规范（中英双语）
│   ├── assets/                               # 解释型星形架构 SVG 与数据驱动生成脚本
│   ├── en/                                   # English specifications
│   └── zh-CN/                                # 简体中文规范四件套
├── skills/hohum-agents/                      # 可移植的多 Agent 调度 Skill
│   ├── SKILL.md                              # 主调度指令（渐进披露）
│   ├── references/
│   │   ├── contracts-and-guardrails.md       # 角色契约、红线与恢复细则
│   │   ├── workflow.md                       # 本地 Tracked 工作流指南（英文）
│   │   └── workflow.zh-CN.md                 # 本地 Tracked 工作流指南（简体中文）
│   └── scripts/
│       ├── delegate.py                       # 硬化 CLI 桥接脚本（Python 3.10+ 标准库）
│       ├── pack_diff.py                      # 确定性固定 SHA review diff 打包脚本
│       ├── workflow.py                       # Tracked M/L 进度、验收、交付门禁与收尾 CLI
│       ├── flow_plan.py                      # 工作流计划校验与文件归属依赖图
│       ├── roles.example.json                # 角色-模型路由示例配置
│       └── patches/                          # dsh 无头账号与模型补丁示例
├── templates/codex-agents/                   # Codex 自定义角色 TOML 模板
└── tests/                                    # 零外部模型依赖的脚本与工作流单元测试
```

</details>

## 配套文档

| 文档 | 简体中文 | English |
| :--- | :--- | :--- |
| **Skill 主调度 SOP** | — | [SKILL.md](./skills/hohum-agents/SKILL.md) |
| **本地 Tracked 工作流指南** | [workflow.zh-CN.md](./skills/hohum-agents/references/workflow.zh-CN.md) | [workflow.md](./skills/hohum-agents/references/workflow.md) |
| **多 Agent 架构规范正文** | [architecture.md](./docs/zh-CN/architecture.md) | [architecture.md](./docs/en/architecture.md) |
| **人类介入与主动询问规范** | [human-in-the-loop.md](./docs/zh-CN/human-in-the-loop.md) | [human-in-the-loop.md](./docs/en/human-in-the-loop.md) |
| **额度耗尽与故障恢复手册** | [fault-recovery.md](./docs/zh-CN/fault-recovery.md) | [fault-recovery.md](./docs/en/fault-recovery.md) |
| **逐章参考来源索引** | [references.md](./docs/zh-CN/references.md) | [references.md](./docs/en/references.md) |

## 许可协议

[MIT](./LICENSE)

---

<p align="center">
  <a href="https://hohum.cc/">
    <picture>
      <source media="(prefers-color-scheme: dark)" srcset="./docs/assets/cat-ho-hum-night.svg" />
      <source media="(prefers-color-scheme: light)" srcset="./docs/assets/cat-ho-hum-day.svg" />
      <img alt="ho-hum — 人只管睡，事交给猫" src="./docs/assets/cat-ho-hum-day.svg" width="136" />
    </picture>
  </a>
</p>
