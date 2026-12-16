# G2 前置：统一事件账本 + 契约校验 + F2 v2 复算（最终报告）

> 生成：validation agent（task-22 / G2 最终账本轮）
> 口径：**shard 1—6 全部到齐**（v1.12 抽取规范）；本文所有数字可一键复跑：
> `cd 正式研究` → `PYTHONUTF8=1 ../.venv/Scripts/python.exe code/build_ledger.py` → `code/resolve_receivers.py` → `code/validate_facts.py` → `code/f2/track_events_v2.py` → `-m pytest tests -q`
> 源 jsonl 未做任何修改（sha256 见 §1，Lead 可独立核对）。

---

## 1. 文件与 sha256

### 1.1 输入（冻结，只读）

| 文件 | 行数 | 字节 | sha256 前 16 |
| --- | --- | --- | --- |
| `outputs/extract/events_shard1.jsonl` | 37 | 32,110 | `47c6bff271b9ca72` |
| `outputs/extract/events_shard2.jsonl` | 31 | 27,192 | `2e8420f8b5921f39` |
| `outputs/extract/events_shard3.jsonl` | 25 | 22,358 | `23aae2ce34413f52` |
| `outputs/extract/events_shard4.jsonl` | 15 | 13,132 | `fb7bea5a6eec9145` |
| `outputs/extract/events_shard5.jsonl` | 23 | 19,962 | `f3e26a7524dea3eb` |
| `outputs/extract/events_shard6.jsonl` | 31 | 26,885 | `abdeb6ef45222b11` |
| **合计** | **162** | — | — |

doc_level 六件合计 **614 行**（101/102/103/103/102/103），与 `outputs/extract/p2_pool.parquet` 的 614 篇逐篇对齐。

### 1.2 产出（`outputs/staged/`）

| 文件 | 形状 | 字节 | sha256 前 16 |
| --- | --- | --- | --- |
| `events.parquet` | 162 × 54 | 68,998 | `1a1af6243d2629a8` |
| `doc_level.parquet` | 614 × 15 | 39,026 | `6732a1cf6aabf4cd` |
| `fact_ledger.parquet` | 134 × 30 | 35,829 | `e38017f0846ea1f5` |
| `receiver_org_map.parquet` | 50 × 30 | 15,266 | `e8261d25b4eba362` |

> `events.parquet` 的 54 列 = 抽取端 24 字段 + 账本审计列（`in_ledger`/`excluded_reason`/`fact_group_key`/`dup_group_id_source` 等）+ 接收方解析派生列（`receiver_media_id_resolved`/`receiver_pair_class`/`receiver_is_party_gov_body` 等）。**未覆盖源 jsonl，新增列只落在 staged。**

---

## 2. 账本行数与构成

- **事件行 162**（入账 162 / 剔除 0，`recite_failures.csv` 为空）
- **事件文档 614**（doc_level 614 行，`n_events` 逐篇对齐，`n_events_count_mismatch=0`）
- **事实 134**（主键 `fact_group_key` = 归一化引证哈希 sha1 前 12；若按人读 `fact_key` 去重则为 115；162 行中有 17 个事实由多行证据支撑，单事实最多 5 行）
- 引证命中率 **162/162 = 1.000**（`body_text[start:end] == evidence_quote` 逐字复算）
- 文档相关性：`false_positive` 393 / `about_project` 123 / `mention_only` 59 / `partial` 39
- 行级 event_type：publicity 98 / deployed 13 / signed 13 / onward_supply 9 / operating 8 / product_launch 7 / original_innovation 7 / institutional_establishment 4 / learning 2 / intent 1（ended、self_configured、independent_redevelopment 为 0）

**去重规则（gate_G1 C6）**：同一 `fact_group_key` 即同一事实（不管 `fact_key` 是否一致）；`fact_key` 相同但引证不同 → 记 `same_key_diff_quote` 报 QA、**不自动合并**（Lead 2026-11-24 裁决）。

---

## 3. 八项契约（C1—C8）

`outputs/validate/contract_report.json` / `.md`，`summary.overall = **pass**`（8 pass / 0 fail / 0 skip）。

| 契约 | 内容 | 结果 | 违规数 / 指标 | 判据 |
| --- | --- | --- | --- | --- |
| C1 | 引证逐字命中率 | **pass** | 1.000（162/162，失败 0） | ≥ 0.98；失败行须剔除并落 `recite_failures.csv` |
| C2 | 字段完整性 + 枚举合法性 | **pass** | 0 违规；24 列齐全；`adoption_mode=[]` 131 行（非采用类，合法）；采用类空值 0 | 24 字段齐全；13 event_type / 5 status / 5 subject_role / 3 granularity / 4 direction / 6 adoption_mode / 4 evidence_tier / 5 date_source |
| C3 | event_id / fact_key / fact_group_key 唯一 | **pass** | 0 缺失、0 重复（ledger 与 source 双口径） | 三条主键不变量；QA 项不计 fail |
| C4 | 一行一接收方 | **pass** | 0 违规 | `receiver_org_name` 拆分后 ≤1 个机构；named 必有名、collective 必无名 |
| C5 | 时间顺序 | **pass** | 0 违规；**42 行无日期 → `n_undated_unchecked`**（不判通过、不记 0） | deployed ≤ operating；learning ≥ publicity；不得晚于 2026-10-31；不得早于 2000-01-01 |
| C6 | doc_relevance 与事件一致 | **pass** | 0 不一致 | `false_positive` 文档不得有事件；`mention_only` 不得有采用类事件 |
| C7 | claim_only 不计入创新 | **pass** | 创新行 raw 7 → 计数 4；claim_only 3 行保留但排除（涉及 1 个事实） | I_it = innovation_rows_after_claim_exclusion；claim_only 必须有 notes 标注 |
| C8 | unknown 不得被填 0 | **pass** | 0 违规；`receiver_granularity=unknown` 2 行；confidence 缺失 0 | 缺失一律 null/NaN；下游分母只认可观测月份 |

**C3 的 QA 项（不判 fail，供抽取端整改）**：
- `same_key_diff_quote`：**19 个 fact_key / 40 个事实**同名但引证不同（同一可读主题被多篇报道各写一次；v1.2 规则下不合并）；
- `same_fact_diff_key`：**7 个事实**同一引证被写成 2—3 个 fact_key（已按哈希合并，标签保留在 `fact_keys` 列表）；
- `claim_only_on_innovation` 1 个事实、`mixed_types` 1 个事实（见 §6 问题 2）。

**P43 处置**：`P43-1582211-E1` 的接收方为「中共吉林省委」→ 判 `unmapped_party_gov_body`（省级党委机关，非媒体、不做代理），`receiver_pair_class=unresolved`、`receiver_is_party_gov_body=True`，**按 Lead 裁决归 unresolved，不计为契约错误**，也不进 F2 分母。

---

## 4. 接收方映射（`outputs/staged/receiver_org_map.parquet`）

- 抽取端原字段 `receiver_media_id` 在 162 行中**全部为 null**（抽取 Agent 无 org→media 映射表，非其过错）。
- 接收方名称去重后 **50 个桶**（49 个非空名 + 1 个空值桶）。
- **映射成功 24 / 49 = 48.98%**；`unmapped` 26：`unmapped_not_in_panel` 14、`unmapped_not_media` 7、`unmapped_not_single_outlet` 3、`unmapped_party_gov_body` 1；`needs_review` 8（近似映射：集团→主报、子公司→母报、市级媒体中心→日报）。
- 行级 pair 分类：`self` 123（申报方自身，按 R5 排除）、`same_group` 3、`external` 7（**6 个不同外部媒体、6 个 project×媒体 pair，全部来自 P58 战略合作 signed**）、`unresolved` 29、无名称 15。
- 事实级：`n_facts_with_external_resolved_receiver=3`、`n_facts_with_unresolved_receiver=51`。
- 方法：`rapidfuzz.token_set_ratio` 只作证据/初筛，**判定全部走 `CURATED` 人工字典**（含 49 个非空名的全集断言，出现清单外新名称脚本直接报错阻止，防止静默漏判）。匹配脚本：`code/resolve_receivers.py`；报告：`outputs/F2/receiver_mapping_report.md`。

---

## 5. F2 v2 可报项（`outputs/F2/events_v2_summary.json` + `events_by_month.csv`）

**定级：`descriptive_only`；`main_outcome = null`；7 个禁止量（hazard / hazard_ratio / diffusion / diffusion_rate / conversion_rate / survival / adoption_rate）全部 `not_reported`。**

| 项目 | 数值 |
| --- | --- |
| 事实 134（其中含采用类 deployed/operating 19 个） | `n_facts_with_adoption = 19` |
| **具名外部机构的采用事实** | **0** |
| project×外部媒体 pair | **6**（全部 `signed_only`，`n_pairs_with_adoption_event = 0`） |
| pair-month 分母 | **156**（6 pair × 26 月，2024-09—2026-10） |
| 可观测且有稿 / 可观测无稿 / 不可观测 | 54 / 76 / **26**（阜阳日报整段 out_of_library） |
| `observable_share` | **0.8333**（130/156） |
| 缺日历行 | 0 |
| 敏感性：pair 自首事件月起算 | 135 pair-month（不作主分母） |
| 事件阶梯（事实级） | publicity 84 / learning 2 / intent 1 / signed 4 / deployed 11 / operating 8 / onward_supply 9 / product_launch 7 / institutional_establishment 4 |
| 无日期事实 | 32（单列，不按 0 或发布月回填） |
| 项目覆盖 | 31 个项目有事实，16 个 traceable（`observability ∈ {高,中}`） |

> **结论（可直接引用）**：全 6 shard 口径（162 条事件）下仍无具名外部机构的 deployed|operating 事实；可建 6 个 project×外部媒体 pair，但全部止步于 signed 级，故 F2 只能作描述性报告、`main_outcome=null`，不具备估 hazard / 扩散率的样本条件（min_acceptance：N≥30 且 ≥5 项目）。**不得用 199 家或 60×199 当分母。**

---

## 6. 仍遗留的 3 个问题（需 Lead / 抽取端裁决）

1. **`same_key_diff_quote` 19 组（40 个事实）**：同一人读 fact_key（如 `cb_company_found_2023` 对应 3 个引证组）跨多篇报道出现不同引证。v1.2 规则下**不合并**，故 `n_facts=134` 是"引证组数"，若这些确系同一事实，真实事实数可能低至 115。**影响**：F2/F5 的事实级计数偏大、`same_key` 命名未统一会让下游按名字分组时误合并。**建议**：P2 全量前由抽取端统一 fact_key 命名（同一事实用同一 fact_key，不同事实禁止同名），并把 `same_key_diff_quote` 从 19 降到 0。
2. **`mixed_types` 1 个事实（`17e9bdc42be4`，引证相同）**：`cb_net_91media_2025` 记 `onward_supply`、`cbdd_net91_2025` 记 `operating`。同一事实两类型会同时抬高 F2 阶梯的两个 rung 与 F5 的采用计数。**建议**：由抽取端按 R6（operating 需 ≥2 时点或明示 ≥3 个月）择一，另一个降为 notes；账本侧保留证据、`event_type_primary` 暂取 operating。
3. **接收方映射覆盖率 48.98%（26/49 unmapped）+ 外部采用事实为 0**：`receiver_media_id` 原始字段全 null，下游必须改用 `receiver_media_id_resolved`；`unmapped_not_in_panel` 14 个（多为地市级报社/融媒体中心不在 199 家面板内）**不能被当作"未采用"**，只能单列。**影响**：F2 pair 仅 6 个（全 P58 signed），任何"扩散/采用率"结论都不可估。**建议**：G2 决议明确 F2 只报描述性构成与分母纪律；若后续要扩大 pair，须由 Lead 决定是否把 out_of_library 机构纳入"不可观测"而非"未采用"。

> 附注：`P43-1582211-E1` 接收方已修为「中共吉林省委」，归 unresolved、非数据错误；`receiver_match_needs_review=True` 的 8 个 pair/行在进入任何主口径前需人工复核。

---

## 7. 复算指引

```bash
cd 正式研究
PYTHONUTF8=1 ../.venv/Scripts/python.exe code/build_ledger.py        # → staged/{events,doc_level,fact_ledger}.parquet
PYTHONUTF8=1 ../.venv/Scripts/python.exe code/resolve_receivers.py   # → staged/receiver_org_map.parquet + 回填派生列
PYTHONUTF8=1 ../.venv/Scripts/python.exe code/validate_facts.py      # → validate/contract_report.{json,md}
PYTHONUTF8=1 ../.venv/Scripts/python.exe code/f2/track_events_v2.py  # → F2/events_v2_summary.json + events_by_month.csv
PYTHONUTF8=1 ../.venv/Scripts/python.exe -m pytest tests -q          # 全绿（含 26 项账本契约测试）
```
