# 事件账本契约校验报告（C1—C8）

- 生成时间：`2026-11-24T12:13:39+00:00`；规范版本：`v1.1`
- 输入：事件行 162 / 入账 162 / doc_level 614 / 事实 134
- 结果：**PASS**（pass 8 / fail 0 / skip 0）

| 契约 | 名称 | 结果 | 违规数/指标 | 判据 |
| --- | --- | --- | --- | --- |
| C1 | 引证命中率 | pass | 1.0 | 0.98 |
| C2 | 枚举与字段完整性 | pass | 0 | 0 |
| C3 | event_id / fact_group_key 唯一性（v1.2） | pass | 0 | 0 |
| C4 | 一行一接收方 | pass | 0 | 0 |
| C5 | 时间顺序与观测窗口 | pass | 0 | 0 |
| C6 | doc_relevance 与事件抽取一致性 | pass | 0 | 0 |
| C7 | claim_only 不得计入创新/自主计数 | pass | 0 | 0 |
| C8 | unknown / 缺失不得被填 0 | pass | 0 | 0 |

## 逐项判据与计数

### C1 引证命中率 — **pass**（metric=1.0）
- note：失败行已从账本剔除并写入 outputs/validate/recite_failures.csv，源 jsonl 未改动
- detail：{"n_rows": 162, "n_citation_mismatch": 0, "note": "失败行已从账本剔除并写入 outputs/validate/recite_failures.csv，源 jsonl 未改动"}

### C2 枚举与字段完整性 — **pass**（metric=0）
- adoption_mode_rule：非采用类事件 adoption_mode=[] 合法（不是缺失）；采用类事件必须给具体形态或 none
- detail：{"n_rows": 162, "n_violations": 0, "has_all_24_fields": true, "n_adoption_mode_empty": 131, "n_adoption_mode_empty_on_adoption_type": 0, "adoption_mode_rule": "非采用类事件 adoption_mode=[] 合法（不是缺失）；采用类事件必须给具体形态或 none"}

### C3 event_id / fact_group_key 唯一性（v1.2） — **pass**（metric=0）
- dedupe_rule：fact_group_key 相同=同一事实；fact_key 相同但 fact_group_key 不同=same_key_diff_quote 报 QA 不合并
- detail：{"n_events": 162, "n_facts": 134, "n_missing_fact_key": 0, "n_duplicate_event_id_in_ledger": 0, "n_duplicate_event_id_in_source": 0, "dedupe_rule": "fact_group_key 相同=同一事实；fact_key 相同但 fact_group_key 不同=same_key_diff_quote 报 QA 不合并", "n_blank_fact_group_key": 0}

### C4 一行一接收方 — **pass**（metric=0）
- detail：{"n_rows": 162, "n_violations": 0}

### C5 时间顺序与观测窗口 — **pass**（metric=0）
- note：无 event_date 的行无法判时序，计入 unchecked（不当作通过、也不当作 0）
- detail：{"n_rows": 162, "n_violations": 0, "n_undated_unchecked": 42, "followup_end": "2026-10-31", "note": "无 event_date 的行无法判时序，计入 unchecked（不当作通过、也不当作 0）"}

### C6 doc_relevance 与事件抽取一致性 — **pass**（metric=0）
- detail：{"n_doc_rows": 614, "n_events_count_mismatch": 0}

### C7 claim_only 不得计入创新/自主计数 — **pass**（metric=0）
- counting_rule：I_it 计数 = innovation_rows_after_claim_exclusion；claim_only 行保留但必须排除，raw 与 ok 的差额即被排除数
- note：自述'首个/首创/填补空白'只算宣称，不进 F5 的 I_it
- detail：{"innovation_rows_raw": 7, "innovation_rows_after_claim_exclusion": 4, "n_claim_only_innovation": 3, "n_claim_only_excluded_from_count": 3, "n_facts_claim_only_excluded": 1, "counting_rule": "I_it 计数 = innovation_rows_after_claim_exclusion；claim_only 行保留但必须排除，raw 与 ok 的差额即被排除数", "note": "自述'首个/首创/填补空白'只算宣称，不进 F5 的 I_it"}

### C8 unknown / 缺失不得被填 0 — **pass**（metric=0）
- note：缺失一律 null/NaN；下游 F2 分母只认可观测月份，unknown 不得记 0
- detail：{"n_rows": 162, "n_unknown_granularity": 2, "n_missing_confidence_null": 0, "note": "缺失一律 null/NaN；下游 F2 分母只认可观测月份，unknown 不得记 0"}

> 生成脚本：`code/validate_facts.py`（fail 计数为产出侧真违规；QA 项不判 fail，仅供抽取端整改）