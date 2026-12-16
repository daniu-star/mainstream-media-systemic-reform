# -*- coding: utf-8 -*-
"""追加 G3 对账 run_log 条目（R-###）：动态取当前最大号 +1，幂等。

用法：PYTHONUTF8=1 python outputs/validate/append_runlog_g3.py
"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]      # 正式研究/
LOG = ROOT / "04_运行日志" / "run_log.md"
MARK = "G3 对账"

BODY = (
    "task-33 / G3 对账（P3.5 门禁前置） | 论文全文逐句数字对账 + F1 四条 pending 回填 | "
    "outputs/paper/论文全文.md（485 行，正文 1—311 行）、outputs/validate/claim_ledger.csv（49 条）、"
    "outputs/F1/f1_effects.json|effects.md|findings.md、outputs/staged/{events,doc_level,fact_ledger,receiver_org_map}.parquet、"
    "outputs/F2/events_v2_summary.json、outputs/F3/paths.json、outputs/F4/{provider_edges_stats,network_summary,edge_precision_stats}.json|edge_precision_report.md、"
    "outputs/F5/{panel_v2_summary,rule_layer_summary}.json|rule_precision_report.md、outputs/audit/{_alias_precision_stats,_alias_rule_eval}.json|alias_precision_report.md、"
    "outputs/paper/figures/fig1—fig4_data.csv、04_运行日志/gate_G2.md | "
    "outputs/validate/{build_g3_reconcile.py,render_g3_reconcile.py,g3_reconcile.json,g3_reconcile.md}；"
    "claim_ledger.csv 由 48→49 条（F1 四条 pending 按 f1_effects.json 回填：C-F1-02/03/04/05 exploratory、C-F1-06 limited） | "
    "结果：正文 212 条数据表述、571 个数字 token（剔除 38 个结构性 token 后 533 个实质数字，0 个裸数字）；"
    "match 185 / mismatch 24 / policy_violation 2 / untraceable 1；账本覆盖 41/49 claim 被引，"
    "18 条正文数字无 claim（8 个缺口：月度覆盖、双编码、doc_level 行数、项目可观测性分层、F1 引证 220/220、独立实施 5 项目、91 家引文、2,740 字），"
    "8 条账本 claim 未被正文引用（C-DATA-11、C-F1-04、C-F2-02/08/09/10/11、C-F5-03）；"
    "mismatch 三类根因：数字搬运 4 处（2,049→2,060/385→389/343→345/203→204、R2 区间 0.075—0.271→0.080—0.257、48→49 条、0.61→0.65）、"
    "分母/定义错位 9 处（6,586+135 重叠 5；134 条实施类实为 77 篇/1.74/85；可观测 76 应为 130；21 条采用类 16 self+5 unresolved；未映射 26 分解只覆盖 25；13 条集体→12；11 条→10；7 条 OI 可核验 4 条；4 项目占比需标 100 篇分母）、"
    "旧口径残留 4 处（严格 4/别名 9/文档量 10；695 探针口径 vs 915/79.02%；20% 的 21 条表述）；"
    "policy_violation：§4.5.3 L267 写入 U 0.3713/0.366、ΔU −0.0053、G_U 0.0926→0.1114，违反 gate_G2 §6 硬约束 23 与 fig4 forbidden 清单，须删段或移附录；"
    "untraceable：L71『规则哈希 97ea45df』全项目不存在；"
    "图-文冲突 2 处（fig3_data 第 2 阶段写『同句±120 字』应为 ±300；fig4_data 的 F1 行仍是 R_mention 旧口径，须按 230 条/96·134 重生成） | "
    "结论：不可直接放行，需修 24 处 + 删/移 1 段 + 补 8 条 claim 后重跑；论文主线（五项发现定性与量级）不受影响；"
    "运行：python outputs/validate/build_g3_reconcile.py（212 条，problems 0）→ render_g3_reconcile.py（9,615 字符）；"
    "check_claim_ledger.py 复跑 rows=49 compared=48 mismatches=0，F1 三方对账一致（shard1/2/3 合计 162/230/96-134/75）"
)


def main() -> None:
    text = LOG.read_text(encoding="utf-8")
    if MARK in text:
        print("already present, skip")
        return
    ids = [int(m) for m in re.findall(r"^R-(\d{3})\b", text, flags=re.M)]
    nxt = max(ids) + 1 if ids else 1
    entry = f"R-{nxt:03d} | 2026-11-24 21:38 | validation | {BODY}\n"
    with LOG.open("a", encoding="utf-8") as fh:
        fh.write("\n" if not text.endswith("\n") else "")
        fh.write(entry)
    back = LOG.read_text(encoding="utf-8")
    print("wrote", f"R-{nxt:03d}", "occurrences:", back.count(f"R-{nxt:03d} |"), "entries:", len(re.findall(r"^R-\d{3}\b", back, flags=re.M)))


if __name__ == "__main__":
    main()