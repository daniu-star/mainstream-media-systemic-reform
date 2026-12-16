# -*- coding: utf-8 -*-
"""幂等追加 R-061（Lead 指定编号，预留未用）。运行：PYTHONUTF8=1 ../.venv/Scripts/python.exe outputs/validate/append_runlog_r061.py"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]  # 正式研究/
LOG = ROOT / "04_运行日志" / "run_log.md"

ENTRY = (
    "R-061 | 2026-11-24 20:28 | validation | task-22 / G2 最终账本（统一事件账本 + 契约校验 + F2 v2） | "
    "全 6 shard 全量重建账本 → 接收方映射 → 8 项契约 → F2 v2 复算 → pytest → G2 报告；"
    "按 Lead m00923 要求一次性完成，脚本一键复跑（幂等），未改任何 outputs/extract/*.jsonl | "
    "输入：`outputs/extract/events_shard1-6.jsonl`（37/31/25/15/23/31=162，sha256 47c6bff2/2e8420f8/23aae2ce/fb7bea5a/f3e26a75/abdeb6ef）、"
    "`doc_level_shard1-6.jsonl`（614）、`p2_pool.parquet`（614）、`documents.parquet`（引证回原文）、"
    "`panel/{media_map,publisher_month}.parquet`（199 媒体/6,766 月）、`projects.parquet`（60 项目）、`EXTRACTION_SPEC_v1.2.md` | "
    "产出：`outputs/staged/events.parquet`（162×54，sha256 1a1af6243d2629a8）、`doc_level.parquet`（614×15，6732a1cf6aabf4cd）、"
    "`fact_ledger.parquet`（134×30，e38017f0846ea1f5）、`receiver_org_map.parquet`（50×30，e8261d25b4eba362）；"
    "`outputs/validate/contract_report.{json,md}`（overall=pass，8/8）、`recite_failures.csv`（空）、`ledger_build_report.json`、`receiver_map_summary.json`、`g2_ledger_report.md`；"
    "`outputs/F2/events_v2_summary.json`（新增 conclusion 段）、`events_by_month.csv`、`receiver_mapping_report.md`（追加全 6 shard 口径 §8）；"
    "`outputs/validate/c2_fix_plan.md` 追加 §4.1；`code/{ledger_schema,build_ledger,validate_facts,resolve_receivers}.py`、`code/f2/track_events_v2.py`、`tests/test_ledger_contract.py`（26 项） | "
    "结论：①账本 **162 事件 / 614 doc_level / 134 事实**（按人读 fact_key 为 115；17 个事实多证据），剔除 0 行，"
    "引证逐字回原文 **162/162 = 1.000**；行级类型 publicity 98 / deployed 13 / signed 13 / onward_supply 9 / operating 8 / product_launch 7 / original_innovation 7 / institutional_establishment 4 / learning 2 / intent 1；"
    "②契约 **C1—C8 全 pass（8 pass / 0 fail）**：C2 采用类 adoption_mode 空值 0（131 行非采用类空列表属合法）、C3 event_id 与 fact_group_key 零重复零缺失（same_key_diff_quote 19 个 fact_key / 40 事实转 QA 不判 fail）、C4 一行一接收方 0、C5 时序 0（42 行无日期单列 unchecked）、C6 doc_relevance 不一致 0、C7 claim_only 3 行保留但排除计数（创新行 raw 7→计数 4）、C8 unknown 填 0 违规 0；"
    "③接收方：162 行原 receiver_media_id 全 null（抽取端无映射表），去重 50 桶 → **映射 24/49 = 48.98%**，unmapped 26（not_in_panel 14 / not_media 7 / not_single_outlet 3 / party_gov_body 1）、needs_review 8；行级 self 123 / same_group 3 / external 7 / unresolved 29 / 无名 15；P43-1582211-E1「中共吉林省委」按 Lead 裁决归 unresolved 非错误；"
    "④F2：**n_pairs=6**（全 P58 signed，n_pairs_with_adoption_event=0）、**n_pair_months=156**（6×26，2024-09—2026-10）、可观测 54 有稿 + 76 无稿 + 不可观测 26、**observable_share=0.8333**、敏感性 135、事实含采用类 19、**具名外部采用事实 0**、**main_outcome=null**，conclusion 明写「全 6 shard 口径下仍无具名外部机构的 deployed|operating 事实」；禁报 hazard/扩散率 7 项全 not_reported；"
    "⑤`pytest tests -q` **151 passed**（含 tests/test_ledger_contract.py 26 项，覆盖 8 契约 + 合成坏样本必须被抓、源 jsonl 哈希不变、空输入合法账本）；⑥遗留 3 项交 Lead 裁决（same_key_diff_quote 命名统一、mixed_types 1 事实择一、unmapped 53% 与外部采用=0 → F2 仅描述性）。"
)

def main() -> None:
    text = LOG.read_text(encoding="utf-8")
    if "R-061 |" in text:
        print("R-061 already present, skip")
    else:
        sep = "" if text.endswith("\n") else "\n"
        LOG.write_text(text + sep + ENTRY + "\n", encoding="utf-8")
        print("appended R-061")
    text2 = LOG.read_text(encoding="utf-8")
    print("R-061 count =", text2.count("R-061 |"), "| total entries =", sum(1 for ln in text2.splitlines() if ln.startswith("R-")))

if __name__ == "__main__":
    main()
