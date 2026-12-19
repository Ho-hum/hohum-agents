# 开发任务接管与交付指南

[English](workflow.md) · [返回主流程](../SKILL.md)

适用于有初始提交的 Git 仓库。一个工作区一次跟踪一个功能。S 级小改、只读调研、设计阶段仍沿用原流程。准备开始 M/L 开发时，Lead 把已经确认的任务范围写成计划。所有命令从目标仓库根目录运行，示例中的 `<scripts>` 替换成已安装 Skill 的脚本目录。也可在子命令前传 `--cwd`。

## 1. 准备计划

确保 Git 忽略 `.agent/`。把以下示例保存为 UTF-8 的 `.agent/workflow.json`，填入开发前的完整提交号，换成项目实际命令和路径，并创建列出的简报。只有已确认的规则和需求才写入计划。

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

- `owns` 只写相对文件名或以 `/` 结尾的目录，不接受通配符。`watch` 列出调用方、接口或其他会让原验收失效的路径。由 Lead 按真实调用关系声明，脚本不会解析每种语言的调用图。
- `needs` 写前置任务 ID，循环或不存在的依赖会报错。`context` 写当前任务需要的稳定文件，内容变化会让该任务及下游重新验收。不要放持续更新的日志和报告。
- `evidence` 可列出检查命令必须新生成的文件，如 `.agent/evidence/export.txt`。命令要负责建目录，文件必须非空。本地脚本核对时间和内容摘要，证据是否证明产品行为仍由 Checker 判断。
- M 级为单任务。L 级可有多个任务，根对象另加 `"full": ["npm", "run", "verify:full"]` 和 `"flows": ["输入 → 脱敏 → 下载"]` 等真实值。保留 `final` 给系统自动创建的整分支终审。Windows 上按实际环境选择 `npm.cmd` 等可执行文件名。
- `fast` 和 `full` 为参数数组。由 Lead 审阅并在命令行显式传入，脚本逐项比对后直接执行。不要把凭据放进命令或简报。

## 2. 一次正常交接

逐条运行，确认各步结果后继续。示例覆盖 M 级的一次成功路径。先按主规范完成必要的模型和人工确认。

```text
python <scripts>/workflow.py status
python <scripts>/workflow.py context export
python <scripts>/delegate.py --role builder --task export --prompt-file .agent/tasks/export-brief.md
python <scripts>/workflow.py verify export -- python -m unittest discover -s tests
python <scripts>/delegate.py --role checker --task export
python <scripts>/workflow.py gate
python <scripts>/workflow.py closeout
```

1. `status` 返回任务状态、下一步、脏文件、计划外改动和并行候选。无依赖的调研可并行，写入仍应串行。独立施工建议只考虑声明过的路径冲突，隔离工作区的提交需人工集成到目标分支再验收。
2. Builder 在已有改动与归属重叠时不会启动。派发后核对新增提交、暂存与未提交变更、重命名两端和已存在的改动。发现越界只阻断，保留现场。它是事前检查和事后审计，运行时写权限仍由宿主提供。受 Git 忽略的文件和已还原的临时写入不在保证范围内。
3. Builder 必须单独一行返回 `STATUS: DONE`、`STATUS: DONE_WITH_CONCERNS`、`STATUS: NEEDS_CONTEXT` 或 `STATUS: BLOCKED`。只有 DONE 且有新提交才自动进入 built。Lead 已经完成并核实的直接提交可用 `workflow.py adopt export --base <切片前完整SHA>` 接入，仍要验证和独立审查。
4. `verify` 在干净候选上跑指定命令。成功后保存日志、证据摘要和审查包。检查改变了提交或留下源码变更时不能继续。检查失败保留日志，按原规则区分环境问题和质量返工。
5. Checker 使用新会话，初审和复审都必须有唯一的 `Verdict: PASS` 或 `Verdict: FAIL` 独立行。有效 FAIL 代表调用成功、验收失败。修复后重新验证，Checker 按 `fix_range`、原问题 ID 与受影响调用方复审。格式错误只需核对后重报，不消耗修复轮次。
6. L 级完成所有切片后，再执行 `workflow.py verify final -- <full 的参数>` 和 `delegate.py --role checker --task final`。终审需要 `Coverage Scope:`，区分直接核查和依赖既有测试的范围。整分支修复回到受影响切片，然后重跑全验和终审。
7. 仅当 `gate` 退出 0 且 `deliverable` 为真时交付这个 SHA。退出 1 表示未满足条件，2 表示参数、计划或执行有误。会核对证据和提交、全部任务、工作区、未归属的变更。它不会合并、发布或替人批准敏感变更。

## 3. 中断、需求变更与收尾

- 新会话先运行 `status`，只看 `context <ID>` 指向的简报和证据。任务已提交但桥接中断时，先核对 Git、日志和报告，确认原进程及子进程都已停止、必要的人工决策已完成，再运行 `workflow.py recover <ID> --confirm-stopped`。保留已提交代码，重新计算下一步。未提交的现场需先人工核对，脚本不会清理、回滚或重派。配额和沙盒失败仍需人工决定，不自动换模型。
- 需求改变时编辑受影响任务的 `accept`、`watch` 或固定简报，检查 `impact` 和下游等待项。修改依赖、上下文或检查命令后不能复用旧验收。基线发生变更、历史被重写或需删除已记录任务时，先归档旧状态并人工对齐新计划。不要手改 `workflow-state.json` 伪造进度。
- 收尾时 `closeout` 从 `.agent/ledger.md` 中提取带 `Ruling: [architecture]` 的 ADR 候选和 deferred 项。扫描根 AGENTS.md、docs/ARCHITECTURE.md、docs/adr/*.md 的失效相对链接和同名 `Rule[id]: 内容` 行。重复或文本不同只供人工复核。不会推断语义矛盾或自动改规范。
- 工作区内的脚本锁只能约束同一工作区内遵守协议的调用。手工编辑、其他工作区与本地受信任的检查命令仍需 Lead 协调。日志、任务与证据均保留在本地，移交长期结论后按原规范归档。
