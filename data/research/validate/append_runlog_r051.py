# -*- coding: utf-8 -*-
"""追加 run_log 条目 R-051（task-22），幂等：已存在则只报告不重复写。"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LOG = ROOT / "04_运行日志" / "run_log.md"
NUM = "R-051"

ENTRY = (
    "R-051 | 2026-11-24 19:30 | validation | task-22 / G2 前置 | "
    "统一事件账本 + 8 项契约校验 + F2 v2 复算脚本（shard 1—4 已到位、5/6 未到；"
    "C2 的 89 条假阳性定位为校验器缺陷并归零，真实产出缺陷 21 行分离上报） | "
    "`outputs/extract/events_shard1..4.jsonl`（108 行）、`doc_level_shard1..4.jsonl`（409 行）、"
    "`outputs/extract/p2_pool.parquet`、`outputs/staged/documents.parquet`（仅截断文档取全文）、"
    "`outputs/staged/panel/{media_map,publisher_month}.parquet`、`outputs/extract/EXTRACTION_SPEC_v1.1.md`、"
    "`04_运行日志/gate_G1.md` | "
    "`code/ledger_schema.py`（v1.1 枚举/schema/引证核验/事实聚合）、`code/build_ledger.py`（417 行）、"
    "`code/validate_facts.py`（8 契约）、`code/f2/track_events_v2.py`、`tests/test_ledger_contract.py`（22 测试）、"
    "`outputs/staged/{events,doc_level,fact_ledger}.parquet`、`outputs/validate/{contract_report.json,ledger_build_report.json,recite_failures.csv,c2_fix_plan.md}`、"
    "`outputs/F2/{events_v2_summary.json,events_by_month.csv}` | "
    "结论：①账本（shard 1—4 部分口径）事件 **108 行全部入账**，引证回原文核验 **108/108=1.000**（`recite_failures.csv` 空），"
    "`doc_level` 409 行且逐篇 `n_events` 与事件文件对齐（0 处不一致），按 `fact_key` 聚合 **86 个事实**；"
    "事件构成（行级）publicity 58 / signed 13 / deployed 7 / onward_supply 7 / product_launch 6 / original_innovation 6 / "
    "institutional_establishment 4 / operating 4 / learning 2 / intent 1；接收方性质 self 83 / named 16 / collective 8 / unknown 1。"
    "②8 项契约：C1 引证命中 pass(1.000)、C4 一行一接收方 pass、C5 时间顺序 pass（`n_undated_unchecked` 25 行单列、不当 0）、"
    "C6 doc_relevance 与事件一致性 pass、C7 claim_only 计数口径 pass、C8 unknown 不填 0 pass；**C2 与 C3 fail**，"
    "但两者性质不同：**C2 的 89 条 `missing_core_field` 全部是我方校验器缺陷**——`rec.get(f) in (None, \"\", [], {})` 是相等比较，"
    "把 `adoption_mode=[]`（非采用类事件的合法值）判成缺失，89 行全覆盖；已改为只把 None/空串视为缺失并重跑归零。"
    "排除法同时证伪 lead 的三个假设：`direction` null=0/93（unclear 48/joint 24/provider_to_receiver 21）、`event_subtype` 仅采用类 10 行有值、"
    "`date_range` 仅区间事件 2 行有值，均符合 §1.1 约定，不是缺失；报告里 `has_all_24_fields:true` 与 89 条 violation 不矛盾——"
    "前者查列是否存在、后者查逐行取值，旧逻辑污染了后者。"
    "③重跑后浮现**真实产出缺陷 21 行**（去重后）：C2 新增 `adoption_mode_empty_on_adoption_type` **9 行**"
    "（deployed 4 行 P58-2175599-E1/P35-372929-E2/P05-1952576-E1/P58-1482217-E2、operating 4 行 P58-1482217-E3/P58-2002136-E3/P12-634177-E2/P26-312266-E1、"
    "另 1 行 P02-377675-E1），采用类事件形态为空使 F3 `path_type` 无从判定；C3 新增 `fact_key_conflict_same_quote` **6 组**"
    "（`cb_tianmulan_launch_2023`/`cbdd_tianmu_2023`、`p26_case4_2024`/`p40_case4_2024`/`p41_case4_2024` 两处、"
    "`modernchina_award_2024`/`xdh_cnja_2024`、`cb_net_91media_2025`/`cbdd_net91_2025`、`qiangwei_iterate_2026`/`xiangyu_iterate_2026`），"
    "前 3 类为跨 shard 命名不统一、后 2 类为一条引证覆盖多项目，R14 的 fact_key 去重因此会失效（同一事实被当两条独立采用）→ "
    "**按 shard 分布需回抽取端：shard1 8 行、shard2 3 行、shard3 8 行、shard4 2 行**，明细见 `outputs/validate/c2_fix_plan.md`。"
    "④契约洁净行 **87/108（80.6%）**；账本口径未变（不为过门填假值，`adoption_mode=[]` 原样保留、只不再误判缺失）。"
    "⑤F2 v2 复算已产出且只报描述性：`f2_status=descriptive_only`，hazard/hazard_ratio/diffusion/diffusion_rate/conversion_rate/survival/adoption_rate "
    "全部 `not_reported`；事件阶梯（事实口径）publicity 49/learning 2/intent 1/signed 4/deployed 7/operating 4/onward_supply 7/product_launch 6/"
    "institutional_establishment 2，其中 deployed|operating 事实 11 个、signed_only 4 个；**`main_outcome=null`**（具名外部接收的采用事实仅 1 条，"
    "与 P1 结构性发现一致）；pair-month 分母 `n_pairs=0`、`n_pair_months=0`、`observable_share=null`，原因是 `receiver_media_id` 108/108 全为 null "
    "且 9 个接收方名未映射到 `media_map.official_name`（日历 199 媒体×34 月=6,766 行已接入，out_of_library 748 个 pair-month 单列不可观测、未填 0）；"
    "无日期事实 25 个单列 `n_facts_undated`（R15 不回填）；24 个项目有事实、16 个 traceable（observability∈高/中）。"
    "⑥测试：`tests/test_ledger_contract.py` 22 项全过（含合成坏样本必须被抓：引证失败剔除、坏枚举、重复 event_id、一行多接收方、"
    "operating<deployed、超 followup_end、false_positive 有事件、claim_only 无 notes、fact_key 冲突、采用类 adoption_mode 空），"
    "全量 `pytest tests` **149 passed**，未破坏既有 10 个测试文件。"
    "⑦纪律与待办：未改 `outputs/extract/*`、`config/*`、`outputs/staged/documents.parquet`；只写 `code/`、`outputs/staged`、`outputs/validate`、`outputs/F2`、`tests`。"
    "**shard 5/6 到位后必须重跑三脚本（幂等）**，当前数字为部分口径、不得据此下 G2 结论；"
    "`contract_report.json` 在 21 行修完前保持 `overall=fail`，不建议为门禁改成 pass；F4 若触发 DG-F4-2 降级，可直接按 `evidence_tier` 过滤边、无需重抽。"
    "runtime ≈ 8 min（账本 8.0s / 契约 <2s / F2 <2s，其余为核验与报告撰写）。"
)


def main() -> None:
    text = LOG.read_text(encoding="utf-8")
    if re.search(rf"^{re.escape(NUM)} \|", text, flags=re.M):
        print(f"{NUM} 已存在，跳过")
        return
    with LOG.open("a", encoding="utf-8") as fh:
        if not text.endswith("\n"):
            fh.write("\n")
        fh.write(ENTRY + "\n")

    after = LOG.read_text(encoding="utf-8")
    print(f"{NUM} 出现次数: {len(re.findall(rf'^{re.escape(NUM)} \|', after, flags=re.M))}")
    print(f"空占位残留: {'、、、' in after}")
    print(f"总条目: {len(re.findall(r'^R-\\d{3} \\|', after, flags=re.M))}")


if __name__ == "__main__":
    main()
