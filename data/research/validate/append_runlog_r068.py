# -*- coding: utf-8 -*-
"""幂等追加 run_log 的 R-068 条目（task-31 / claim_ledger 终版）。

写前检查：若文中已存在 "R-068 |" 则跳过；写后回读校验出现次数=1、无空占位。
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LOG = ROOT / "04_运行日志" / "run_log.md"

ENTRY = (
    "R-068 | 2026-11-24 21:20 | validation | task-31 / P3 claim_ledger 终版 | "
    "产出论文唯一数字来源 claim_ledger.csv（18 列）+ 逐条对账自检报告；数字全部从来源文件现算并与冻结产物硬断言比对，"
    "禁写量清单专项核对；未改 outputs/extract/*、config/* 与任何他人产物 | "
    "输入：`outputs/staged/{documents,filtered,events,fact_ledger,doc_level,receiver_org_map}.parquet`、"
    "`outputs/staged/panel/{media_map,publisher_month}.parquet`、`outputs/extract/p2_pool.parquet`、"
    "`outputs/F1/f1_pool_meta.json`、`outputs/F2/events_v2_summary.json`、`outputs/F3/paths.json`、"
    "`outputs/F4/{network_summary,edge_precision_stats,provider_edges_r2_stats}.json`、"
    "`outputs/F5/{panel_v2_summary,rule_layer_summary}.json` + `rule_precision_report.md`、"
    "`outputs/validate/{contract_report,receiver_map_summary}.json`、`04_运行日志/gate_G2.md` | "
    "产出：`outputs/validate/claim_ledger.csv`（48 行 × 18 列，UTF-8 无 BOM，19,102 B，sha256 17b673c9496a3f48）、"
    "`outputs/validate/claim_ledger_check.md`（4 节：逐条对账 48 行 / 禁写量对照 25 项 / 覆盖与缺口 / 14 个来源文件 sha256）、"
    "`outputs/validate/build_claim_ledger.py`、`outputs/validate/check_claim_ledger.py` | "
    "结论：①账本 **48 条 claim**，by_finding = DATA 13 / F1 5 / F2 11 / F3 3 / F4 8 / F5 8；"
    "status = confirmed 22 / exploratory 6 / limited 16 / pending_source 4（unsupported 0），无一条缺 sample_n 或 denominator"
    "（除 4 条 pending 本就无值）；②逐条对账 **compared=43 / mismatches=0**（其余 5 条为 pending_source 与 policy 行，不参与数值比对），"
    "每行写明来源文件+字段路径+来源原值；③禁写量核对：`estimate`/`sample_n`/`denominator` 三列**零禁写量**，"
    "`claim_text` 中仅 C-F2-11（hazard/扩散率）、C-F4-07（集中度）、C-F5-08（ΔG/Gini/Theil）出现禁写词，"
    "且全部是「不报/不估计」的纪律陈述，非数值；HHI/CR4/CR8/U_it/I_it/G_U/G_I 等 20 项在账本中完全不出现；"
    "④覆盖：数据与测量 13 条全 confirmed（2,220,249 / 6,716 / 5,792 / 144 / 199 / 6,766 / 614 / 162 / 134 / 引证 1.000 / "
    "doc_relevance 123-39-59-393 / receiver 24-49 与 unmapped 26 / 契约 8-8）；F1 池口径 162 篇 26 项目 confirmed，"
    "知识项构成-配对差-配对数-保留率 4 条 pending_source（等 `outputs/F1/effects.md`，现 F1 仅 shard1 91 项 + shard2 59 项落盘）；"
    "F2 11 条（n_pairs 6 / n_pair_months 156 / observable_share 0.8333 / main_outcome null / 具名外部采用 0 / 不可观测 26 / 无日期 32）；"
    "F3 3 条（30 条采用类事件：独立 12 / 持续 13 / 联合 3 / 不可归类 2；事实级 10-12-3-2；无日期 16-30、集体 12-30、反例 A 0 例、反例 B 4-5）；"
    "F4 8 条（18,398 → 7,476 行/5,394 篇 → 方向可辨 404 → 干净 326 → 唯一对 148 → 6 边；"
    "三套精度 0.100[10/100]、0.148[9/61]、0.857[6/7]；集中度 computed=false）；"
    "F5 8 条（面板 10,620 = 177×12×5、可观测 1,158/2,124 = 54.52%、规则层 915 格 = 79.02%、"
    "精确率 2.0%[0.6%,7.0%] 判对 2/100、分功能 0-5-0-0-5%、可辨机构 70-22-145-51-160）；"
    "⑤写作限定语 7 条已随账本落盘（事实数 134 与人读 115 同给、main_outcome=null 只能写「不具备估计条件」、"
    "F4 六边禁推比例、F5 U/I/G 禁入正文、unmapped 只能写「无法映射」、时间趋势附观测覆盖并标 2024-04—08 低谷、"
    "引文须来自 events.parquet ≤120 字且 claim_only 写「自称/宣称」）。"
)


def main() -> int:
    text = LOG.read_text(encoding="utf-8")
    if "R-068 |" in text:
        print("R-068 already present, skip")
    else:
        sep = "" if text.endswith("\n\n") else ("\n" if text.endswith("\n") else "\n\n")
        LOG.write_text(text + sep + ENTRY + "\n", encoding="utf-8")
        print("appended")
    back = LOG.read_text(encoding="utf-8")
    print("R-068 count =", back.count("R-068 |"))
    print("empty placeholder =", "、、、" in back)
    print("total entries =", sum(1 for ln in back.splitlines() if ln.startswith("R-")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
