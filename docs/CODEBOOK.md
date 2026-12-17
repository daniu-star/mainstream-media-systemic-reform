# 变量与判读手册（CODEBOOK）

本手册给出研究数据的分析单位、变量取值、判读规则与证据等级，供复用与复核。

## 1. 分析单位

| 发现 | 分析单位 | 数据表 |
|---|---|---|
| F1 成功的空壳 | 知识项（源端知识项 × 目标版本） | `data/research/f1/f1_items_agg.parquet` |
| F2 卓越的距离 | 项目队列 × 事件 / (项目, 接收机构) 配对月 | `staged/events.parquet`、`staged/fact_ledger.parquet` |
| F3 创新的贫困 | 采用机构 × 项目 | `f3/paths.json`、`staged/events.parquet` |
| F4 联结的稀薄 | 功能 × 供给方—接收方边 | `f4/edges_clean.parquet`、`f4/provider_edges_*.parquet` |
| F5 追赶的悖论 | 改革主体 × 季度 | `staged/panel/eligible_org_panel.parquet`、`f5/org_function_period_v2.parquet` |

## 2. 时间变量

- D0（项目时钟原点）：**2024-09-02**（名单刊发日）。
- 项目窗口：30 / 90 / 180 / 365 天（互斥区间：0—30、31—90、91—180、181—365）。
- 随访窗口：认可后 6 / 12 / 18 / 24 个月（181 / 365 / 546 / 730 天）。
- 历史时间：34 个月，11 个完整季度；各年统一取 1—10 月（2024 年 305 天、2025/2026 年 304 天）。
- 统一截尾：2026-10-31；2026-08-01 起 6 个月窗口标 `truncated`。

## 3. 媒体变量（`media_199.csv`）

- `level`：`central` 7 / `province` 64 / `city` 128 / 县级 0；`level_status`：`inferred` 197 / `verified` 2。
- `media_type`：`newspaper` 114 / `website` 57 / `broadcast` 28。
- `region`：`east` 56 / `west` 46 / `north` 34 / `central` 30 / `south` 26 / `national` 7。
- `inclusion_reason`：入池依据（有稿、名单申报单位、同集团等）。

## 4. 主题筛选分层（6,716 篇）

| 层级 | 篇数 | 含义 | 使用 |
|---|---|---|---|
| A | 2,677 | 核心词在标题或导语命中，精度最高 | 主分析 |
| B | 2,803 | 核心词在正文命中 | 主分析 |
| C | 560 | 弱共现命中 | 主分析（敏感性核对） |
| W | 676 | 仅命中印记词 | 单列，不并入主曲线 |

## 5. 项目队列（60 项）

类别：内容供给 21 / 传播建设 17 / 运营服务 12 / 数字技术 7 / 体制机制 3。
`recognition`：`confirmed_awarded`（名单可核）/ `unknown`（未确认，不推断未获奖）。
`traceability`：`traceable`（≥10 篇 ∧ ≥3 家 ∧ 别名精确率达标）/ `semi_traceable`（3—9 篇）/ `untraceable`。
`doc_tier`：可观测性 高 5 / 中 15 / 低 40。

## 6. 事件判读（`events.parquet`）

13 类事件：`publicity`（宣传、发布、获奖）、`learning`（调研、考察、培训）、`intent`（意向、洽谈）、`signed`（签约、合作）、`deployed`（部署上线）、`operating`（运行）、`self_configured`（自行配置）、`independent_redevelopment`（独立二次开发）、`original_innovation`（原创创新）、`onward_supply`（对外供给）、`ended`（终止）、`institutional_establishment`（机构设立）、`product_launch`（产品发布）。

17 条硬规则（v1.2，节选）：计划≠发生；签约≠部署；发布≠上线；设立≠部署；`deployed` 主体须为机构且 `subject_role=adopter`；`operating` 需 ≥2 时点或运行 ≥3 月且晚于 deployed；`learning` 主体须为接收机构（申报方自述记 publicity）；`original_innovation` 须逐字证据（`evidence_tier=self_rnd_verbatim`），仅宣称记 `claim_only`；否定不记正向；方向不清不猜；一行一接收方；集体接收方不建接收配对；泛泛提及不抽；跨篇同事实同 `fact_key` + `dup_group_id`；时间从严；引证逐字 ≤120 字并为原文半开区间。

## 7. 接收方与供给方

- `receiver_granularity`：`named`（具名）/ `collective`（集体或省级列举）/ `unknown`。
- `receiver_pair_class`：`self`（申报方自身）/ `same_group`（同集团）/ `external`（具名外部）/ `unresolved`。
- `receiver_org_map.parquet` 记录名称到媒体主键的映射：49 个接收方名中 24 个映射成功（48.98%），其余 `not_in_panel / not_media / not_single_outlet / party_gov_body` 等单列。
- F4 供给边：`provider_edges_rules`（R1 宽规则）→ `_r2`（排除渠道别名、同句连接词、跨度 ≤60）→ `_r3`（结构主语规则）；`edges_clean` 为 6 条可验证边。

## 8. 知识项（F1）

`item_class`：`outcome`（成绩、荣誉、指标、评估、领导肯定）、`implementation`（步骤、人员分工、技术要求、资金资源、失败与调整）。
`item_subtype`：`award / metric / recognition / evaluation / other_outcome`；`step / org_role / tech_requirement / resource / failure_adjust / other_impl`。
`specificity`（1—3）：1 = 口号式，3 = 含可复现细节；`transferability`（1—3）：1 = 不可迁移，3 = 可直接照做。
`has_howto_doc`：该文档至少含一条 `specificity ≥ 2` 的实施类知识项。

## 9. 指标定义（F2—F5）

- F2：`n_pairs` = 可观测的 (project, receiver_org) 配对；`n_pair_months` = 配对 × 月；不可观测比例与 `main_outcome` 单列；不报危险比、扩散率、转化率。
- F3：路径计数（独立实施 / 联合研发 / 持续服务接入 / 不可归类），不作占比推断。
- F4：可验证边 6 条；三套规则精度 0.100 / 0.148 / 0.857（Wilson 区间见 `f4/edge_precision_report.md`）；不报 HHI、集中度、份额、收缩。
- F5：`U` = 功能覆盖比例，`I` = 独立创新事件数，`G_U / G_I` = 两组差距；规则层精确率 2.0%（Wilson 0.6%—7.0%），标 `provisional`；不报 `U/I/G/ΔG` 数值结论。

## 10. 证据等级与状态

- claim 状态：`confirmed / exploratory / limited / pending_source`。论文正文按发现分别标注：F1 exploratory、F2 descriptive、F3 exploratory、F4 limited、F5 feasibility_only。
- 缺失处理：未观测记 `null` 或 `has_doc=false`，不记 0；未搜到奖项记 `unknown`，不推断未获奖。
