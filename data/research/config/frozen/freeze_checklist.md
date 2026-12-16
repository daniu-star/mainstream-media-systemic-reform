# G1 冻结检查清单 · 分析计划 v3（保留 v2 / v1 历史）

- 计划文件：`正式研究/config/analysis_plan.yaml`（plan_version=**v3**，schema_version=4，**status=frozen**；`supersedes: v2`）
- 冻结时间：2026-11-24T20:42+08:00　｜　冻结人：R3 research-design　｜　门禁：G2-pre（DEC-9 生效后的冻结变更；G1 条件通过记录见 `04_运行日志/gate_G1.md`）
- 本版 sha256：**`7d0b29269ac1712a81c72f8b15e110140f0798ca5b2becfa4622a92fad757b34`**（130,234 B，39 个顶层键）
- 前身 v2：`8fa9c266745c428a805156fe0f1a1b0f223a4849c97b2ef31d4740d3082e8ea0`（111,495 B，status=frozen）→ 本 v3 `supersedes: v2`、`parent_sha256` 已记
- 前身 v1：`9af556e939b6624809a6273bf259aa147430adec588f0f81d1c8906207b39de6`（76,958 B，status=v1_pending_G1_freeze）→ v2 `supersedes: v1`
- 更早 v0：`5d4c0a1bbe5dea2db3af33929895a20e255a5bf635217f31840e28274db4c8b5`（原文件未改动）
- 冻结产物：`正式研究/config/frozen/analysis_plan_v3.sha256`（当前版）；`analysis_plan_v2.sha256` 作为历史留档，未改动
- 决策依据：DEC-3（F2 descriptive）、DEC-4（F5 core set）、DEC-7（B 双轨重建，用户 m00702）、DEC-8（v1 账本不通过→v1.1 重抽）、**DEC-9（F4 不可支撑集中度→limited）**、F5 规则层 100 篇判读精确率 2.0%（DG-F5-4→feasibility_only）
- 勾选规则：`[x]` 通过；`[ ]` 未通过；`[~]` 依赖 G2 / P2 回填（已写判定式，不空转）
- 总原则（03 计划 §5）：宁可少一项发现，不可多一条假证据；允许 1—2 项 limited/exploratory 交付，但必须写清限制。

> v2 版检查清单（2026-11-24 18:42，13,342 B）已被本文件取代；v2 冻结判定与 sha 记录见 `analysis_plan_v2.sha256` 与 `change_log`。更早的 v1 版（17,338 B）记录见 `gate_G1.md`。

---

> 本文件同时是 v3 的冻结记录。v3 只改定级与可报告量，不改研究窗口、单位与去重规则。

## 0. v3 冻结记录（G2-pre · DEC-9 生效后的冻结变更）

| 发现 | v2 定级（G1） | v3 定级（本版） | 变更触发 |
|---|---|---|---|
| F1 | exploratory | **exploratory**（不变，只报 R_mention_t） | 知识项成果/实施二分未做 |
| F2 | descriptive | **descriptive**（不变） | main_outcome=null，只报构成/时间分布/分母 |
| F3 | exploratory | **exploratory**（不变，案例对照） | 起点仅 16 条、可分类 10 条 |
| F4 | confirmatory_pending_G2 | **limited** | DEC-9：三套边规则精度 R1 0.100 / R2 0.148 / R3 0.857（Wilson 下界 0.487），仅 6 条可验证边 → DG-F4-2 |
| F5 | confirmatory_pending_G2 | **feasibility_only** | 规则层判读精确率 2.0%（Wilson [0.6%, 7.0%]），分功能 0/0.05/0/0/0.05 → DG-F5-4 |

- [x] 变更理由与证据路径写入 `change_log`（v0/v1/v2/v3 四条）与 `evidence_files`（16 个证据文件 sha256 + bytes）。
- [x] F4 处置：只报「可辨供给边 6 条 + 语料可辨性极低（18,398 候选文档 → 6 条可验证）」的下界事实；**禁止**任何 HHI / 集中度 / 收缩 / 垄断数字（`concentration_indices.computed: false`）；发现四标题「联结的稀薄（不可见）」；`limited_evidence` 记录损失漏斗 18,398 → 7,476 行 / 5,394 篇 → 404 行有方向（5.4%）→ 326 行去噪 → 148 对 → 61 对（R2）→ 7 对（R3）→ 6 条；噪声族四类（第三方接收方 68.9% / 渠道分发 / 泛称 / 旧闻清单）。
- [x] F5 处置：`feasibility_only`，**不出 U / I / G_U / G_I / ΔG 任何数字**；只报面板结构（177 机构 × 12 季 × 5 功能 = 10,620 行；观测 5,790 行 / 1,158 机构-季度；观测率 54.52%）、规则层不可用（精确率 2.0%）、300 篇判读包已备（`f5_reading_pack.parquet`）、重建成本（7 项，93.3 / 21.0 / 14.5 / 43.1 / 18.9 / 139.2 / 532.9 agent-hours）；发现五标题「追赶的悖论（本轮不可测）」。
- [x] 撤回：C-F4-1（附 DEC-9）、C-F5-1（附精确率证据）→ 连同 v2 已撤回的 C-F1-1 / C-F2-1 / C-F3-1，`confirmatory_registry` **active 0 / withdrawn 5**；D-F2-1（descriptive）保留。
- [x] 降级规则新增触发记录：DG-F4-2 `triggered=true`（DEC-9）；DG-F5-4 `triggered=true`（规则层 2.0%）。
- [x] 阈值：63 条（新增 TH-062 F4 limited 报告下限；TH-063 规则层可用性下限 0.50 / 恢复 0.80）。
- [x] `pending_data`：F4.n_edges = `filled_limited`（6 条 / 5 家媒体 / 3 家供方 / 3 个控制集团）；F4.n_snapshot_edges、F5.n_lead、F5.n_innovation_events = `closed_not_estimable`（null + reason）；F5.function_identifiable_orgs 补规则层 70 / 22 / 145 / 51 / 160；CAND 由 DEC-1 关闭。
- [x] 校验：`cd <项目根> && sha256sum -c 正式研究/config/frozen/analysis_plan_v3.sha256` → OK。

---

## A. 五个发现 × 七要素（v3 复核：无空缺）

七要素 = 单位 / 主指标 / 分母 / 窗口 / 模型 / 最小验收 / 竞争解释。

| 发现 | v3 定级 | 单位 | 主指标 | 分母 | 窗口 | 模型 | 最小验收 | 竞争解释 | 结论 |
|---|---|---|---|---|---|---|---|---|---|
| F1 | exploratory | [x] | [x] R_mention_t（探路） | [x] | [x] 四 bin | [x] 无推断模型（归档） | [x] exploratory 报告项 | [x] 6 条 | 7/7 |
| F2 | descriptive | [x] 事件层 | [x] 描述性构成/时间分布 | [x] 事件行 + pair-month 上限 | [x] 自 D0 月/季 | [x] descriptive_counts，禁 hazard | [x] 描述性验收 | [x] 7 条（解释性） | 7/7 |
| F3 | exploratory | [x] 机构×项目 | [x] 路径类型计数 | [x] n_paths=可分类 | [x] D1+6/12 月 | [x] 无推断模型 | [x] 案例对照验收 | [x] 6 条 | 7/7 |
| F4 | **limited** | [x] 可辨供给边（6 条） | [x] 边计数 + 漏斗比例（禁 HHI） | [x] 候选文档 18,398（R1 7,476 行 / 5,394 篇） | [x] 全窗口 2024-01-01—2026-10-31 | [x] 描述性（禁集中度） | [x] 6 条可辨边 + 三套精度 + Wilson 下界说明 | [x] 6+2 条（标注已排除） | 7/7 |
| F5 | **feasibility_only** | [x] 机构—季度（面板已建） | [x] 无主指标（U/I/G/ΔG 不出数） | [x] 面板 1,158 / 2,124 观测单元 | [x] base 2024H1 / late 2026Q2—Q3（设计保留，不执行） | [x] 可行性判定 + 口径设计 | [x] 面板结构 + 规则层不可用 + 300 篇判读包 + 重建成本 | [x] 7+1 条 | 7/7 |

- [x] A 区结论：五发现 35 格全部有实质内容；descriptive / exploratory / limited / feasibility_only 的 model 与 min_acceptance 按 `seven_element_contract.v2_note` 允许写「无推断模型 / 报告要求 / 可行性判定」，但不得为空。v3 下 F4 的 model 与 min_acceptance 改为描述性（禁 HHI、报 6 条边与下界说明），F5 改为可行性判定（不出 U/I/G/ΔG 数字），两行仍非空。
- [x] claim_type 字段已写入各发现 `status` / `g1_classification`（v3：limited 1、descriptive 1、exploratory 2、feasibility_only 1；confirmatory 0 active）。

---

## B. 三处留白（v1 补规则，v2/v3 冻结校验）

### B1. F2 风险集（`findings.F2.risk_set`，status=frozen_for_descriptive_role）

- [x] 人口阶梯：199 家全库 → 177 家有稿 → 22 家无稿（not_observable，不记 0）；禁止把 199 家全设风险集。
- [x] 机构 IN-1—IN-4 / EX-1—EX-5 全部保留；O_main(p)=109 家固定面板（G1 实测）。
- [x] 项目 IN：IN-P1 recognition=confirmed_awarded；IN-P2 traceable 改为 **R2 口径**（≥10 篇 ∧ ≥3 家 ∧ 精确率 0.909）→ R2 traceable **4 项**（P16/P58/P35/P02）；主口径 9 项仅作召回上界；semi（3—9 篇/2 家）只进敏感性；untraceable 不进主分母、不赋 0。
- [x] 零值规则 4 条：未获奖 ≠ 0；无稿月 ≠ 0；正文无指称 ≠ 未发生；仅明示否定可记 observed_no_event。
- [x] recognition=unknown 单列，不入"未获奖组"。
- [x] 因 main_outcome=null，风险集降为"描述性分母框架"：pair-month 仅用于报覆盖率与不可观测比例，不作率的分母（G1 约束 15）。

### B2. F2 资源禀赋事前分组（`findings.F2.ex_ante_grouping`，status=frozen_at_G1）

- [x] 6 变量：level / form / region / baseline_output_quartile / declarant_type / category；测量截止 2024-06-30，只用 2026-10-31 前可得信息。
- [x] **切点已冻结**（原 v1 占位消解）：109 家固定面板 2024H1 `n_docs` q25=**1533**、q50=**3025**、q75=**6010**（numpy linear；min 1 / max 16,705；边界并列归低档）。
- [x] 允许/禁止项保留：禁止用期末结果定义分组；level×form 9 格 cell n<20 并 other。

### B3. F5 功能集（`findings.F5.function_set`，status=frozen_at_G1；DEC-4）

- [x] 固定 5 功能定义不增不减：F_EDIT 智能采编 / F_ASSET 媒资管理 / F_OPS 技术运维 / F_CONTENT 内容供给 / F_TRAINING 培训。
- [x] **core set = {F_OPS, F_CONTENT, F_TRAINING}（3）**，**sensitivity set = {F_EDIT, F_ASSET}（2）**；主分母 3、敏感性分母 5（TH-061）。
- [x] 依据：T0.8 Q5 实测 2024H1 可辨机构 F_EDIT 4、F_ASSET 19（<30）→ 触发 DG-F5-1；F_OPS 33、F_CONTENT 32、F_TRAINING 74（≥30）。2025H1 对照 12/15/30/16/37。
- [x] 互斥规则 priority [F_EDIT,F_ASSET,F_OPS,F_CONTENT,F_TRAINING]，tie-break 明确系统名 > 动宾 > 关键词；每事件只归 1 主功能；次功能不计数。
- [x] not_applicable 需 ≥2 Agent 一致 + 明示结构性证据；unknown_applicability 不扣；不适用记 not_applicable，不记 0。
- [x] 冻结纪律：不得因结果改功能集；DEC-4 仅允许在 G2 机构层重算后可辨 ≥30 时按解冻流程回主集。
- [x] **v3 说明**：功能集定义（5 功能 / core 3 / sensitivity 2）不变；F5 因规则层精确率 2.0% 降 `feasibility_only`（DG-F5-4），本轮不以 U/I 出数，功能集仅作 P3 重建口径。

---

## C. 阈值与占位（全部有数字或判定式）

- [x] `threshold_registry` **63 条**（TH-001—TH-063），全部 fixed；**TH-049 已消解**（1533/3025/6010）。
- [x] v3 新增：TH-062（F4 limited 只报可辨边 6 条与 18,398 候选漏斗）；TH-063（规则层可用性下限 0.50 / 恢复门槛 0.80）。
- [x] 新增 TH-055 边精度 ≥0.85（Wilson 下界 ≥0.80）；TH-056 规则层精确率 ≥0.80；TH-057 校正可识别 p+q−1>0.10 且 p>q；TH-058 边精度抽检 120 条；TH-059 规则层判读 300 篇；TH-060 归一化口径（每季每 1,000 篇）；TH-061 core 3 / sensitivity 5。
- [x] `pending_data` **14 条**：11 条 v2 实测回填，v3 再处置 5 条：
  - `F4.n_edges` = `filled_limited`（6 条可验证边 / 5 家媒体 / 3 家供方 / 3 控制集团；漏斗见 §0）；
  - `F4.n_snapshot_edges`、`F5.n_lead`、`F5.n_innovation_events` = `closed_not_estimable`（null + reason，不得编造）；
  - `F5.function_identifiable_orgs` 补规则层实测（70 / 22 / 145 / 51 / 160）；`CAND.candidate_cohort_size` 由 DEC-1 关闭。
- [x] 无残留占位文本（"待 T0.8 填入 / 待 G1 填入 / placeholder" 在正文段落中为 0；仅 change_log v1 历史描述保留一处）。

---

## D. 降级矩阵（03 §5 七条 + 新增 5 条 = 12 条，逐条带 g1_status / v3 触发记录）

| id | 触发 | 动作 | G1 实测状态 |
|---|---|---|---|
| DG-F2-1 | traceable<10 | 描述性事件史+分母披露 | **triggered**（R2 4 项） |
| DG-F2-2 | 部署事件<30 | 不报 hazard，只报计数/时间分布 | **triggered**（具名外部 0；全部 16） |
| DG-F2-3 | n_orgs<30 或 pair-month<100 | 只报配对计数 | not_triggered（109 / 4,652） |
| DG-F3-1 | 路径起点<20 | 路径分布+3—5 案例对照 | **triggered**（16） |
| DG-F4-1 | 证据完整边<100 | 只描述不显著性 | not_triggered（全库探针 884+ 边）；最终由 DG-F4-2 触发降 **limited** |
| DG-F5-1 | ≥2 功能可辨<30 | core set 3—5 | **triggered**（F_EDIT 4 / F_ASSET 19） |
| DG-F5-2 | 覆盖率极差≥2 倍且方向相反 | 限固定面板 | [~] pending_G2（机构层面板待 P2） |
| DG-F5-3 | lead<10 且 follow<20 | 降描述性单组趋势 | **triggered@pilot**（6 主体）；机构层待 P2 重算 |
| DG-EXT-1 | 引证<98% 或阳性一致率<80% | 字段降级 limited | **triggered**（type error 20%；引证 1.0 不替代语义准确率） |
| DG-F1-1 | bin N<30 或项目<5 | 该 bin 不估 D | **triggered**（N=16、项目 4） |
| DG-F4-2（新） | 边精度<0.85 或 Wilson 下界<0.80 | F4 降描述性 | **triggered**（R1 0.100 / R2 0.148 / R3 0.857[0.487,0.974]；6 条可辨边；DEC-9） |
| DG-F5-4（新） | 规则层精确率<0.80 或校正不可识别 | F5 只报原始值+limited | **triggered**（规则层 2.0%，Wilson [0.6%, 7.0%]；F5 降 **feasibility_only**） |

---

## E. 确认 vs 探索边界（v3：confirmatory active 清零）

- [x] `confirmatory_registry` 5 条 → **active 0**：C-F4-1（机构—供应商 HHI 斜率）与 C-F5-1（机构—季度双差距）于 v3 **撤回**（DEC-9 / 规则层 2.0%）。
- [x] **1 条描述性主张**：D-F2-1（"认可后的可见传播以自述与集体泛指为主；具名外部 main_outcome=0"），必须带分母 4,652/8,450、不可观测 44.95%、检测覆盖 21.5%；不得写"没有采用"。
- [x] **5 条撤回**：C-F1-1（F1 exploratory）、C-F2-1（被 D-F2-1 替代）、C-F3-1（案例对照）为 v2；C-F4-1（DEC-9）、C-F5-1（规则层 2.0%）为 v3。
- [x] `exploratory_policy` 已更新：active confirmatory 0；F1/F3 exploratory、F2 descriptive、F4 limited、F5 feasibility_only；冻结后新增一律 `exploratory_postfreeze`。
- [x] G1 约束 12—18 已写入 `gate_g1_constraints` 并映射到具体 plan 路径（claim 类型、精确率、去重、claim_only、collective、噪声、校正、覆盖漂移）。

---

## F. 小试（P1 实际结果，非设计值）

- [x] 实际样本：**6 项目 / 63 篇 / 51 条事件**（P02/P18/P26/P35/P36/P58），三副本独立抽取，12 篇交叉复核（19.0%）。
- [x] 24—36 项设计不可行：G0 复算 60 项排除锚点后仅 39 项有命中、10 项 ≥10 篇、**traceable 9 项**（R2 后 4 项）→ G1 如实记录，降级而非改样本。
- [x] 五项最小分析均跑通（`outputs/F1..F5/minimal.json` + 五份 findings.md）：F1 exploratory；F2 limited_descriptive；F3 exploratory；F4 descriptive（项目层）；F5 feasibility_only。
- [x] 开销：单 Agent 0.515 分钟/万字、1.14 条/万字；全量 293 篇外推≈41 分钟（三并行≈14 分钟）。
- [x] G1 判定输入并列：task-9 **limited**；validation **FAIL_TYPE_ERROR**（type error 20%>10%）→ 已同时写入本清单与 gate_G1。

---

## G. 依赖数据口径与版本（T0.8 / P2）

- [x] `data_contract.input_versions`：plan=v3（parent v2）；calendar=**cal-v1.2024M01-2026M10**（2026-11-24T08:50:58Z）；panel=panel-v1（generated_at 09:13—09:15Z）；extraction=pending G2；rule_lexicon=`outputs/F5/function_lexicon.json`（sha256 d5fa9b1c…）；edge_table=pending（F4 仅描述，不阻塞 v3）。
- [x] `data_contract.data_sources` 三条已写：F4 机构—供应商层（884+ 边探针、边表 pending）、F5 机构—季度层（1,158 机构-季度/695 有证据）、F5 规则层（37,357 自主研发候选、37k 规模、词表 pending）。
- [x] 覆盖漂移（D5/约束 18）：F5 固定面板 109 家 + 覆盖率倒数权重；F4 固定节点 177+10；两版并列（未归一化 / 归一化每 1,000 篇）；禁止未归一化趋势作结论。
- [x] G1 C1—C6 状态见 I 区；未完成的 C2/C6 不阻塞冻结，但为 P2 前置且写入 `gate_C_status`。

---

## H. 冻结程序（解冻流程已写）

- [x] `analysis_plan_v3.sha256` 已生成（单行 `sha256  正式研究/config/analysis_plan.yaml`，LF）；`analysis_plan_v2.sha256` 保留。
- [x] 校验命令：`cd <项目根> && sha256sum -c 正式研究/config/frozen/analysis_plan_v3.sha256`（在 `正式研究/` 下运行会因路径前缀报错）。
- [x] 解冻流程：写 `04_运行日志/decisions.md`（理由/影响/重跑清单）→ 修订 plan → 重算 sha256 → 新版本号（v4…）→ 重跑受影响发现；v1/v2/v3 文件与 sha 保留，不覆盖。
- [x] v0/v1 原文件保留；v2 `supersedes: v1`；v3 `supersedes: v2`、`parent_sha256` 与 `sha256_of_v1/v2` 均记录。
- [x] `not_comparable` 12 条（新增 F4 机构层 vs P1 项目层、F5 机构层 vs 改革主体层）。

---

## I. G1 条件通过 + v3 冻结 · C1—C6 状态与放行

| 前置 | 要求 | 状态 | 证据 / 缺口 | owner | 门 |
|---|---|---|---|---|---|
| C1 | EXTRACTION_SPEC v1.1（direction/granularity/evidence_tier/fact_key/dup_group_id/一行一接收方/时间规则） | **done** | `outputs/extract/EXTRACTION_SPEC_v1.1.md` | extraction | G1 |
| C2 | 重抽 16 条，type error ≤10%、FP ≤20% | **pending** | `events_shard*.jsonl` 仍 v1 51 条（type error 20%/FP 10%） | extraction | G2 |
| C3 | 双层池：Track A 614 篇 dup_group；Track B 规则层+300 判读 | **partial** | A done：`p2_pool.parquet` 614 docs/6 shards；B 未出 | data-retrieval + validation | G2 |
| C4 | F2 定级写入 plan（descriptive+main_outcome=null+禁止项） | **done** | `findings.F2.status/main_outcome/descriptive_reporting` | research-design | G1 |
| C5 | F4/F5 data_source/边定义/词表 sha/校正/固定面板与权重写入 plan | **done** | `findings.F4.org_vendor_layer` / `F5.org_quarter_layer` / `F5.rule_layer` / `data_sources` | research-design + data-retrieval | G1 |
| C6 | 事件表六列 + fact_key 去重 + F1 content_sha256 加权 | **pending** | SPEC 已定义六列；事件表重出 pending | extraction | G2 |

- [x] 放行结论：**G2-pre 冻结变更完成**——v3 已冻结；F1 exploratory / F2 descriptive / F3 exploratory / F4 limited / F5 feasibility_only；confirmatory 0 active；C2/C6、F4 边表、F5 300 篇判读包等仍为 P2 前置（不阻塞 v3 定级）。
- [x] 剩余 G2 必做清单：C2 重抽 16 条；C3 Track B；C6 事件表重出；F4 边表（v3 已定 limited，不再追 120 条精度）；F5 300 篇判读包（`f5_reading_pack.parquet`，v3 已定 feasibility_only，仅作 P3 重建输入）；规则词表 sha 已落盘（`function_lexicon.json`）。
- [x] 签核：research-design（本表）｜data-retrieval（C1—C3/C5 数据侧）｜longitudinal（版本与面板）｜validation（C2/C6 与精度）｜lead（G1 条件通过决议）。
