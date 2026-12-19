#!/usr/bin/env python3
"""Data-driven generator for hohum-agents bilingual explanatory architecture SVGs.

Produces single-card dual-theme-safe SVGs (renders cleanly on both GitHub Light #ffffff
and GitHub Dark #0d1117) using native system fonts with CJK sans-serif fallbacks.
"""
from __future__ import annotations

import html
from pathlib import Path

SANS = '-apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", "Microsoft YaHei", sans-serif'
MONO = 'ui-monospace, SFMono-Regular, Menlo, Consolas, "PingFang SC", "Microsoft YaHei", monospace'

LOCALES = {
    "en": {
        "title": "hohum-agents · Star-Topology Multi-Agent Workflow",
        "subtitle": "All handoffs route through Lead and .agent/ files — zero worker cross-talk",
        "human_title": "Human (On-the-Loop)",
        "human_sub": "Design sign-off · Model confirm · 6 non-defaultables · 5 red lines",
        "ro_group": "READ-ONLY INTELLIGENCE",
        "scout_title": "Scout",
        "scout_badge": "READ-ONLY",
        "scout_l1": "Maps large codebases",
        "scout_l2": "File + line evidence",
        "adv_title": "Advisors",
        "adv_badge": "ON-DEMAND",
        "adv_l1": "Tech: Root-cause & ADR",
        "adv_l2": "Design: UI & blind critique",
        "lead_title": "Lead",
        "lead_badge": "ORCHESTRATOR",
        "lead_l1": "S / M / L effort routing",
        "lead_l2": "Slices & .agent/ briefs",
        "lead_l3": "Adjudicates breakers & Ruling:",
        "exec_group": "BOUNDED EXECUTION & INDEPENDENT GATE",
        "builder_title": "Builder",
        "builder_badge": "BOUNDED WRITE",
        "builder_l1": "Assigned slice + public tests",
        "builder_l2": "builder-mech / R3 escalation",
        "verify_title": "verify:fast + pack_diff",
        "verify_sub": "Fixed-SHA diff & independent check evidence",
        "checker_title": "Checker",
        "checker_badge": "CROSS-MODEL · RO",
        "checker_l1": "Fresh independent review",
        "checker_l2": "Verdict: PASS  |  Verdict: FAIL",
        "loop_label": "FAIL -> fix cap <= 3 (R1-2 author, R3 escalation, >R3 breaker -> Lead Ruling:)",
        "pass_label": "PASS -> next slice / final whole-branch gate",
        "footer": "Hard invariants:  No silent model fallback on quota/sandbox errors   |   Ephemeral .agent/ strictly isolated from versioned docs/",
    },
    "zh-CN": {
        "title": "hohum-agents · 星形多 Agent 协同编排架构",
        "subtitle": "所有任务均经 Lead 与 .agent/ 文件中转 — 子角色互不私联",
        "human_title": "人类（在环把关）",
        "human_sub": "方案签字 · 模型确认 · 6 类不可默认 · 5 条红线暂停",
        "ro_group": "只读侦察与按需顾问",
        "scout_title": "Scout",
        "scout_badge": "只读",
        "scout_l1": "大仓只读代码侦察",
        "scout_l2": "输出文件行号与调用链",
        "adv_title": "顾问角色",
        "adv_badge": "按需只读",
        "adv_l1": "Tech：架构根因与 ADR",
        "adv_l2": "Design：界面规范与盲评",
        "lead_title": "Lead",
        "lead_badge": "主控中枢",
        "lead_l1": "S / M / L 风险分级路由",
        "lead_l2": "拆解切片与 .agent/ 任务单",
        "lead_l3": "熔断裁决并公开 Ruling:",
        "exec_group": "有限写施工与跨模型独立门禁",
        "builder_title": "Builder",
        "builder_badge": "限定范围写",
        "builder_l1": "按文件归属施工与单测",
        "builder_l2": "builder-mech / 第 3 轮升级",
        "verify_title": "verify:fast + pack_diff",
        "verify_sub": "绑定固定 SHA 的审查差异与独立验证证据",
        "checker_title": "Checker",
        "checker_badge": "跨模型 · 只读",
        "checker_l1": "全新上下文独立审查",
        "checker_l2": "Verdict: PASS  |  Verdict: FAIL",
        "loop_label": "FAIL -> 最多 3 轮修复（1-2 轮原施工方，第 3 轮升级，超限熔断由 Lead 裁定）",
        "pass_label": "PASS -> 进入下一切片 / L 级整分支终审门禁",
        "footer": "硬边界：模型或沙盒故障绝不自动降级切模型   |   临时 .agent/ 交接区与长期 docs/ 真源彻底隔离",
    },
}


def e(s: str) -> str:
    return html.escape(s, quote=True)


def render_svg(t: dict[str, str]) -> str:
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 920 512" width="920" height="512" role="img" aria-label="{e(t['title'])}">
  <defs>
    <marker id="arrow-dark" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
      <path d="M 1 1.5 L 8.5 5 L 1 8.5 z" fill="#192B24"/>
    </marker>
    <marker id="arrow-muted" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
      <path d="M 1 1.5 L 8.5 5 L 1 8.5 z" fill="#58635E"/>
    </marker>
    <marker id="arrow-accent" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
      <path d="M 1 1.5 L 8.5 5 L 1 8.5 z" fill="#4B6622"/>
    </marker>
  </defs>

  <!-- Dual-theme-safe framed surface (clean on both GitHub #ffffff and #0d1117) -->
  <rect x="1" y="1" width="918" height="510" rx="10" fill="#F4F5F2" stroke="#9AA49E" stroke-width="1.5"/>

  <!-- Header bar -->
  <rect x="1" y="1" width="918" height="56" rx="10" fill="#192B24"/>
  <rect x="1" y="45" width="918" height="12" fill="#192B24"/>
  <rect x="24" y="18" width="6" height="22" rx="1.5" fill="#C4DF52"/>
  <text x="40" y="34" font-family='{SANS}' font-size="16" font-weight="700" fill="#F4F5F2">{e(t['title'])}</text>
  <text x="896" y="33" text-anchor="end" font-family='{SANS}' font-size="12" fill="#B8C4BE">{e(t['subtitle'])}</text>

  <!-- Top: Human On-the-Loop -->
  <rect x="240" y="74" width="440" height="52" rx="6" fill="#EAE7DF" stroke="#192B24" stroke-width="1.5"/>
  <text x="460" y="96" text-anchor="middle" font-family='{SANS}' font-size="14" font-weight="700" fill="#192B24">{e(t['human_title'])}</text>
  <text x="460" y="115" text-anchor="middle" font-family='{SANS}' font-size="11.5" fill="#42504A">{e(t['human_sub'])}</text>

  <!-- Bidirectional connector: Human <-> Lead -->
  <line x1="460" y1="130" x2="460" y2="168" stroke="#192B24" stroke-width="1.8" marker-start="url(#arrow-dark)" marker-end="url(#arrow-dark)"/>

  <!-- Left Zone: Read-Only Intelligence -->
  <rect x="24" y="156" width="238" height="260" rx="8" fill="#EEF0EC" stroke="#B6BFB9" stroke-width="1.2" stroke-dasharray="5 4"/>
  <text x="38" y="176" font-family='{SANS}' font-size="11" font-weight="700" fill="#58635E" letter-spacing="0.4">{e(t['ro_group'])}</text>

  <!-- Scout Card -->
  <rect x="38" y="190" width="210" height="90" rx="6" fill="#FFFFFF" stroke="#58635E" stroke-width="1.3"/>
  <text x="50" y="213" font-family='{SANS}' font-size="14" font-weight="700" fill="#192B24">{e(t['scout_title'])}</text>
  <rect x="166" y="199" width="72" height="19" rx="3" fill="#EAE7DF"/>
  <text x="202" y="212" text-anchor="middle" font-family='{SANS}' font-size="10" font-weight="700" fill="#42504A">{e(t['scout_badge'])}</text>
  <text x="50" y="241" font-family='{SANS}' font-size="12" fill="#42504A">{e(t['scout_l1'])}</text>
  <text x="50" y="262" font-family='{SANS}' font-size="12" fill="#58635E">{e(t['scout_l2'])}</text>

  <!-- Advisors Card -->
  <rect x="38" y="298" width="210" height="102" rx="6" fill="#FFFFFF" stroke="#58635E" stroke-width="1.3" stroke-dasharray="4 3"/>
  <text x="50" y="321" font-family='{SANS}' font-size="14" font-weight="700" fill="#192B24">{e(t['adv_title'])}</text>
  <rect x="166" y="307" width="72" height="19" rx="3" fill="#EAE7DF"/>
  <text x="202" y="320" text-anchor="middle" font-family='{SANS}' font-size="10" font-weight="700" fill="#42504A">{e(t['adv_badge'])}</text>
  <text x="50" y="350" font-family='{SANS}' font-size="12" fill="#42504A">{e(t['adv_l1'])}</text>
  <text x="50" y="373" font-family='{SANS}' font-size="12" fill="#58635E">{e(t['adv_l2'])}</text>

  <!-- Center Hub: Lead -->
  <rect x="316" y="172" width="224" height="150" rx="8" fill="#192B24" stroke="#192B24" stroke-width="1.5"/>
  <rect x="316" y="172" width="224" height="7" rx="3" fill="#C4DF52"/>
  <text x="334" y="205" font-family='{SANS}' font-size="17" font-weight="700" fill="#F4F5F2">{e(t['lead_title'])}</text>
  <rect x="430" y="190" width="94" height="21" rx="3" fill="#C4DF52"/>
  <text x="477" y="204" text-anchor="middle" font-family='{SANS}' font-size="10.5" font-weight="700" fill="#192B24">{e(t['lead_badge'])}</text>
  <line x1="334" y1="222" x2="522" y2="222" stroke="#31473E" stroke-width="1"/>
  <text x="334" y="246" font-family='{SANS}' font-size="12.5" fill="#EAE7DF">• {e(t['lead_l1'])}</text>
  <text x="334" y="271" font-family='{SANS}' font-size="12.5" fill="#EAE7DF">• {e(t['lead_l2'])}</text>
  <text x="334" y="296" font-family='{SANS}' font-size="12.5" fill="#C4DF52">• {e(t['lead_l3'])}</text>

  <!-- Connectors: Lead <-> Scout / Advisors -->
  <path d="M 314 235 L 252 235" fill="none" stroke="#58635E" stroke-width="1.6" marker-end="url(#arrow-muted)" marker-start="url(#arrow-muted)"/>
  <path d="M 314 292 L 284 292 L 284 349 L 252 349" fill="none" stroke="#58635E" stroke-width="1.5" stroke-dasharray="4 3" marker-end="url(#arrow-muted)"/>

  <!-- Right Zone: Bounded Execution & Independent Gate -->
  <rect x="586" y="156" width="310" height="260" rx="8" fill="#EEF0EC" stroke="#9AA49E" stroke-width="1.3"/>
  <text x="602" y="176" font-family='{SANS}' font-size="11" font-weight="700" fill="#42504A" letter-spacing="0.4">{e(t['exec_group'])}</text>

  <!-- Builder Card -->
  <rect x="602" y="188" width="278" height="66" rx="6" fill="#FFFFFF" stroke="#192B24" stroke-width="1.4"/>
  <text x="616" y="210" font-family='{SANS}' font-size="14" font-weight="700" fill="#192B24">{e(t['builder_title'])}</text>
  <rect x="768" y="196" width="98" height="19" rx="3" fill="#E3EDBA"/>
  <text x="817" y="209" text-anchor="middle" font-family='{SANS}' font-size="10" font-weight="700" fill="#192B24">{e(t['builder_badge'])}</text>
  <text x="616" y="232" font-family='{SANS}' font-size="11.5" fill="#42504A">{e(t['builder_l1'])}</text>
  <text x="616" y="247" font-family='{MONO}' font-size="10.5" fill="#58635E">{e(t['builder_l2'])}</text>

  <!-- Arrow: Builder -> verify:fast -->
  <line x1="741" y1="254" x2="741" y2="270" stroke="#192B24" stroke-width="1.6" marker-end="url(#arrow-dark)"/>

  <!-- Verify + pack_diff Pill -->
  <rect x="602" y="272" width="278" height="44" rx="5" fill="#EAE7DF" stroke="#42504A" stroke-width="1.2"/>
  <text x="741" y="290" text-anchor="middle" font-family='{MONO}' font-size="12" font-weight="700" fill="#192B24">{e(t['verify_title'])}</text>
  <text x="741" y="307" text-anchor="middle" font-family='{SANS}' font-size="11" fill="#42504A">{e(t['verify_sub'])}</text>

  <!-- Arrow: verify -> Checker -->
  <line x1="741" y1="316" x2="741" y2="332" stroke="#192B24" stroke-width="1.6" marker-end="url(#arrow-dark)"/>

  <!-- Checker Card (two clean lines, generous padding) -->
  <rect x="602" y="334" width="278" height="70" rx="6" fill="#FFFFFF" stroke="#192B24" stroke-width="1.5"/>
  <text x="616" y="356" font-family='{SANS}' font-size="14" font-weight="700" fill="#192B24">{e(t['checker_title'])}</text>
  <rect x="752" y="342" width="114" height="19" rx="3" fill="#192B24"/>
  <text x="809" y="355" text-anchor="middle" font-family='{SANS}' font-size="10" font-weight="700" fill="#C4DF52">{e(t['checker_badge'])}</text>
  <text x="616" y="378" font-family='{SANS}' font-size="11.5" fill="#42504A">{e(t['checker_l1'])}</text>
  <text x="616" y="395" font-family='{MONO}' font-size="11" font-weight="700" fill="#192B24">{e(t['checker_l2'])}</text>

  <!-- Arrow: Lead -> Builder -->
  <line x1="540" y1="221" x2="598" y2="221" stroke="#192B24" stroke-width="1.8" marker-end="url(#arrow-dark)"/>

  <!-- Return arrow: Checker -> Lead (PASS/FAIL loop) -->
  <path d="M 602 369 L 428 369 L 428 326" fill="none" stroke="#4B6622" stroke-width="1.8" marker-end="url(#arrow-accent)"/>

  <!-- Loop & Pass callout strip -->
  <rect x="24" y="428" width="872" height="44" rx="6" fill="#FFFFFF" stroke="#B6BFB9" stroke-width="1.2"/>
  <circle cx="42" cy="443" r="4" fill="#4B6622"/>
  <text x="54" y="447" font-family='{SANS}' font-size="11.5" font-weight="600" fill="#192B24">{e(t['pass_label'])}</text>
  <circle cx="42" cy="461" r="4" fill="#8A4B08"/>
  <text x="54" y="465" font-family='{SANS}' font-size="11.5" fill="#42504A">{e(t['loop_label'])}</text>

  <!-- Bottom Invariants Bar -->
  <text x="460" y="495" text-anchor="middle" font-family='{SANS}' font-size="11.5" font-weight="600" fill="#58635E">{e(t['footer'])}</text>
</svg>
"""


def main() -> None:
    out_dir = Path(__file__).resolve().parent
    for lang, data in LOCALES.items():
        out_path = out_dir / f"architecture-{lang}.svg"
        out_path.write_text(render_svg(data), encoding="utf-8")
        print(f"Wrote {out_path} ({out_path.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
