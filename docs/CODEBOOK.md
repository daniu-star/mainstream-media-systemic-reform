# 编码手册（Codebook）

本手册说明研究中的核心变量、编码规则、指标定义与证据等级，供复核与二次分析使用。字段级说明见 [`DATA_DICTIONARY.md`](DATA_DICTIONARY.md)，完整推理与口径见论文 `data/paper/论文全文_v3.md` 与 `data/research/config/analysis_plan.yaml`。

---

## 1. 分析单位与时间

| 分析单位 | 数量 | 用于 |
|---|---|---|
| 刊发记录（article / video） | 2,220,249 | 全库底座 |
| 主题筛选正文 | 6,716（144 家媒体） | 主题语料 |
| 精确同文组 | 5,792 | 去重与转载分析 |
| 冻结项目 | 60 | 项目队列（F2、F3） |
| 语义抽取池（文档） | 614（75 家媒体） | 事件与知识项抽取 |
| 事件（event） | 162 | F2、F3、F4 证据 |
| 事实（fact） | 134（人读 fact_key 口径 115） | 事件聚合 |
| 知识项（knowledge item） | 230 | F1 |
| 供给边（provider edge） | 6 条可验证（候选 18,398 篇） | F4 |
| 机构—季度（org-quarter） | 1,158 可观测 / 1,947 主分析格 | F5 |

时间口径：
- **历史时间**：2024-01-01 至 2026-10-31，34 个月，11 个完整季度（2024Q1—2026Q3），2026Q4 截尾于 10-31；年度统一取 1—10 月。
- **项目时间**：原点 D0 = 2024-09-02（案例名单刊发日）；窗口 30 / 90 / 180 / 365 天（相对 D0 为 181 / 365 / 546 / 730 天，均为 complete；2026-08-01 之后的 6 月窗标 truncated）。认可后 6 / 12 月为主窗口，18 / 24 月为补充。
- **组织时间**：部署后 6 / 12 月；成熟队列 18 / 24 月（本轮仅认可日可用，部署时钟不可估，故未启用）。
- **左截断 / 右删失**：2024-01-01 之前不可见（左），2026-10-31 之后未观测（右）；`project_clock` 与 `calendar` 标明状态。

---

## 2. 媒体变量（事前变量，测量截止 2024-06-30）

| 变量 | 取值 | 定义 |
|---|---|---|
| `level` | `central` / `province` / `city` / （`county`=0） | 行政层级。197 家按媒体名录推断，2 家经原页面核实；县级机构未入池。 |
| `media_type` | `newspaper` / `website` / `broadcast` | 机构形态（报纸、网站、广播电视）。 |
| `region` | `east` / `west` / `north` / `central` / `south` / `national` | 六大区，按机构所在地。 |
| `baseline_output_quartile` | Q1—Q4 | 2024H1 发稿量四分位（切点 1,533 / 3,025 / 6,010 篇），用于事前分组与固定效应控制。 |
| `is_eligible_2024h1` | bool | 2024H1 至少 1 篇 → 进入 F2 风险集与 F5 主面板候选。 |

**覆盖漂移**：月内有稿媒体数 2024-01 为 98 家 → 2024-06 谷底 56 家 → 2026-10 为 138 家；`coverage_curve.parquet.is_coverage_trough` 标出 2024-04—08。跨期比较须使用 `eligible_org_panel` 固定面板或附覆盖曲线，不对未归一化趋势作推断。

---

## 3. 主题筛选与项目队列

- `tier`：A（强匹配）、B（中）、C（宽）、W（印记词稿，仅词表印记，语义最弱；主分析不并入，作敏感性）。
- `score`：命中词权重和（0—100+，随词表版本）；`matched_fields`：title / body / title+body。
- `families`：子话题族（总论、技术平台、内容生产、经营政务、治理导向、体制机制、国际传播等）。
- `thin`：薄正文标记（135 条）。
- **项目队列**：60 项，`project_id` 按名单顺序（P01—P60），`category` 五类：内容供给 21、传播建设 17、运营服务 12、数字技术 7、体制机制 3；`recognition=confirmed_anchor`；`observability`：高 5 / 中 15 / 低 40（按可命中文档量分档，低档只进分母）。
- **别名**：179 个，`alias_type`（全称、简称、产品名、变体、平台名、栏目名、英文等），`risk_final`：low 139 / medium 28 / high 12；`risk_final` 为高者不入主口径。
- **主口径**：`exact（项目全称）+ alias(risk_final∈{low,medium})`，排除锚点名单自身（publication_id=1951603）→ 3,203 条命中 / 614 篇 / 42 个项目（检索层口径）；`R2` 收紧口径（再要求申报单位核心名同篇共现、排除栏目名与英文别名）→ 252 行 / 114 篇 / 23 项目，样本精确率 0.909（20/22，Wilson [0.72, 0.97]）。

---

## 4. 事件编码（`events.parquet`）

### 4.1 `event_type`（13 类）

| 值 | 定义 |
|---|---|
| `publicity` | 宣示、报道、获奖、入选、领导肯定、发布会等对外展示，不构成接收方行为 |
| `learning` | 接收机构调研、考察、培训、学习（主体须为接收机构；申报方自述记 `publicity`） |
| `intent` | 表达合作/采用意向，无签约或行动 |
| `signed` | 签约、战略合作、协议（不等于部署） |
| `deployed` | 机构层面部署/接入/上线（主体须为机构，`subject_role=adopter`；发布≠上线，设立≠部署） |
| `operating` | 实运行/常态化使用（需 ≥2 时点或运行≥3 个月，日期不早于 deployed） |
| `self_configured` | 接收方自行配置/二次开发 |
| `independent_redevelopment` | 接收方独立重构/自研改造 |
| `original_innovation` | 申报方原创功能或产品首次出现（须逐字证据；`evidence_tier` 区分） |
| `onward_supply` | 项目方向其他机构输出/供给技术、平台、服务 |
| `product_launch` | 产品/平台发布（发布会、上线仪式），不含机构采用 |
| `institutional_establishment` | 机构设立（公司、实验室、中心），不等于部署 |
| `ended` | 明确终止/退出/停运 |

### 4.2 其他关键字段

- `status`：`planned`（计划）、`reported_occurring`（报道进行中）、`reported_completed`（报道完成）、`explicit_negative`（明确否定）、`unknown`。
- `subject_role`：`applicant_self`（申报方自身）、`provider`（供方）、`adopter`（接收/采用方）、`third_party`（第三方）、`unclear`。
- `receiver_granularity`：`named`（具名单一机构）、`collective`（集体/不可枚举，如「多地融媒体中心」）、`unknown`。
- `direction`：`provider_to_receiver`、`joint`、`receiver_to_provider`、空。
- `adoption_mode`（多值）：`full_system`、`module`、`content_cooperation`、`training`、`consulting`、`none`（采用类事件必填，不明填 `["none"]`）。
- `evidence_tier`：`self_rnd_verbatim`（逐字自研表述）、`joint_rnd`（联合研发）、`claim_only`（仅有宣称）；空 = 非创新类事件。`claim_only` 不计入创新事件计数（`I`）。
- `date_source`：`body`（正文明确日期）、`title`、`publish_date`、`inferred_from_context`、`none`；无日期事件 42 条，单列。
- `confidence`：0—1，编码把握度；`notes` 记录判例与边界情况。
- `fact_key` / `fact_group_key` / `dup_group_id`：事实去重键。`fact_group_key` = 归一化引文 SHA-1 前 12 位；事实键为 `(project_id, fact_group_key)`；跨篇转载按 `dup_group_id` 归并。`same_key_diff_quote` 19 个键 / 40 事实、`same_fact_diff_key` 7 事实、`mixed_types` 1 事实（双行保留，`event_type_primary=operating`）。

### 4.3 17 条硬规则（摘要，全文见 `EXTRACTION_SPEC_v1.2.md`）

R1 计划≠发生；R2 签约≠部署；R3 发布≠上线；R4 设立≠部署；R5 `deployed` 主体须机构且 `subject_role=adopter`；R6 `operating` 需 ≥2 时点或运行≥3 月；R7 `learning` 主体须接收机构；R8 `original_innovation` 逐字白名单分级 `evidence_tier`；R9 否定不记正向；R10 方向不猜；R11 一行一接收方；R12 集体接收方不建 pair；R13 泛泛提及不抽；R14 跨篇同事实同键；R15 时间从严（区间取首日、累计快照不当日）；R16 引证逐字 ≤120 字且偏移可回原；R17 项目归属以证据为准。

### 4.4 接收方分类（`receiver_pair_class`）

`self`（申报方自身，123 行）、`same_group`（同集团，3）、`external`（具名外部，7）、`unresolved`（29）、无名/无法匹配（15）。`receiver_media_id` 原始全空；`receiver_media_id_resolved` 由 fuzzy 匹配回填，映射 24/49 = 48.98%（unmapped 26：not_in_panel 14 / not_media 7 / not_single_outlet 3 / party_gov_body 1；needs_review 8）。

---

## 5. 知识项编码（F1）

- 两类：`outcome`（成果类）与 `implementation`（实施类）。
- `item_subtype`：成果类 `award`、`metric`、`recognition`、`evaluation`、`other_outcome`；实施类 `step`、`org_role`、`tech_requirement`、`resource`、`failure_adjust`、`other_impl`。
- `statement`：≤60 字摘要；`evidence_quote`：≤120 字逐字引文，`quote_char_start`/`quote_char_end` 半开区间可回原正文。
- `specificity`（具体程度 1—3）与 `transferability`（可迁移程度 1—3）：1=抽象/不可迁移，2=部分，3=具体可操作。
- `has_howto`：文档含至少一条 `specificity≥2` 的实施类知识项（75/162 篇）。
- 密度：每万字知识项数 = 知识项数 / 文档字数 × 10,000；主口径分母为全文 450,249 字（每万字密度 outcome 2.1322、implementation 2.9761；读入口径 290,007 字敏感性 3.3103 / 4.6206）。
- 配对差：项目等权，bootstrap 1,000 次（seed 20261124）。

---

## 6. 发现层指标（F2—F5）

**F2（认可—采用，descriptive）**
- `publicity` 占比 = publicity 事件 / 全部事件 = 98/162 = 60.5%。
- `n_pairs`：具名外部接收方的可追踪（项目, 机构）对，= 6；`n_pair_months` = 6 × 26 月 = 156（2024-09—2026-10）；可观测 130（54 有稿 + 76 无稿）、不可观测 26，`observable_share` = 0.8333。
- `main_outcome = null`：具名外部 `deployed|operating` 事实为 0；**禁止**推断 hazard、扩散率、转化率、生存函数。

**F3（采用路径，exploratory）**
- 样本：30 条采用类事件（deployed 13 / operating 8 / onward_supply 9），27 个事实组，8 个项目。
- 路径：`independent`（独立实施，12 事件 / 10 事实）、`joint_rnd`（联合研发，3 / 3）、`continuous_service`（持续服务接入，13 / 12）、`unclassified`（2 / 2）。仅报计数，不作占比推断。

**F4（供给边，limited）**
- 漏斗：候选 18,398 篇 → R1 规则层 7,476 行 / 5,394 篇 → 方向可辨 404 行（5.4%）→ 去噪 326 行 / 148 对 → R2 收紧 61 对 → R3 结构主语 7 对 → **可验证 6 条边**。
- 精度：R1 0.100（10/100，Wilson [0.055, 0.174]）；R2 0.148（9/61，[0.075, 0.271]）；R3 0.857（6/7，[0.487, 0.974]）。噪声族：third_party_receiver 52.2%、distribution_channel 36.7%、old_news_or_listing、generic_phrase。
- **禁止**报告 HHI、集中度、收缩、份额、置换检验。

**F5（能力面板，feasibility_only）**
- 面板：177 机构 × 12 季 = 2,124 格；可观测 1,158（54.5%）；主分析 1,947（11 完整季）；规则层有证据 915（79.02%）；`U=0.3713→0.366`（Δ−0.0053）、`G_U=0.0926→0.1114` 均为 provisional。
- 规则层精确率 2.0%（2/100，Wilson [0.6%, 7.0%]，按 50 高 n + 50 随机分层判读）；分功能 0/5/0/0/5%。
- **禁止**报告 U / I / G / ΔG 作为结论。

---

## 7. 证据等级与账本状态

| 层级 | 含义 | 本轮 |
|---|---|---|
| `confirmed` | 契约与对账通过、口径冻结 | 34 条 claim |
| `exploratory` | 探索性、只可报描述量 | 11 条 |
| `limited` | 受限结论，只报下界/观测性事实 | 18 条 |
| `pending_source` | 待补来源 | 0 条 |

五项发现最终定级：**F1 exploratory｜F2 descriptive｜F3 exploratory｜F4 limited｜F5 feasibility_only**。`claim_ledger.csv` 的 `status` 与 `finding_id` 是正文表述的唯一依据；`g3_reconcile_v4` 对全文 336 条数据表述逐条对账（match 193 / resolved 27 / superseded 116 / mismatch 0）。

---

## 8. 缺失、零与不可观测

- `not_observed`（未观测）：语料中没有记录，**不等于 0**，不填 0。库外 22 家媒体在面板中为 null（748 格）；库内无稿月为观测 0（3,021 格）。
- `unknown`（未知）：有记录但无法判定（如 42 条无事件日期事件、F2 未映射接收方、F5 unknown_applicability）。
- `not_applicable`：结构性不适用（需结构性证据 + ≥2 名编码者一致），否则记 `unknown_applicability` 并按 applicable 处理。
- 事件年份 2023 年 16 条（D0 之前）与 2026 年 15 条，均保留并标记在窗口内/外。
- 去重：事件层不物理删除，按 `fact_group_key` 归并后计数（162 事件 → 134 事实 → F2/F3 用事实级）；F1 按引文 SHA-256 加权。

---

## 9. 术语对照（中英）

| 中文 | 英文 / 字段 |
|---|---|
| 主流媒体系统性变革 | mainstream media systemic reform |
| 改革经验 / 知识项 | reform experience / knowledge item |
| 成果类 / 实施类 | outcome / implementation |
| 行业认可 | industry recognition |
| 跨组织采用 | cross-organization adoption |
| 持续服务接入 | continuous service access |
| 独立实施 | independent implementation |
| 联合研发 | joint R&D |
| 供给边 | provider edge |
| 自主创新能力 | independent innovation capability |
| 可见性结构 | visibility structure |