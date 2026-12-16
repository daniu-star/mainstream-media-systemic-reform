# F1 知识项编码规范 v1（KNOWLEDGE_ITEM_SPEC_v1）

> 适用：P3 / T3.1。编码对象 = 162 篇 `doc_relevance ∈ {about_project, partial}` 文档（3 shard × 54 篇）。
> 目的：为发现一（"成功的空壳"）提供**成果类知识与实施类知识的非对称**证据。分析单位 = 知识项；报告单位 = 项目。
> 纪律：**宁可少编，不可编错**。本规范下"不确定"一律不编，并可在 doc_summary 的 notes 里记 `uncertain:<原因>`。

---

## 1. 什么算"知识项"

知识项 = 文档中一句（或连续几句）**关于该项目**的、可被其他机构读取的陈述，分两类：

| 类 | 含义 | 典型 |
| --- | --- | --- |
| `outcome`（成果类） | 该项目取得了什么、被谁认可、指标如何 | 获奖/入选名单/名次；传播量、用户量、收入、覆盖数；领导肯定、专家评价、转载与引用次数 |
| `implementation`（实施类） | 该项目是怎么做的、需要什么条件 | 组织与人员安排（成立专班/岗位设置）、流程步骤（采编流程改造、值班制度）、技术架构与要求（平台、算法、接口、数据规范）、资金与资源投入、失败与调整（改版、停用、复盘） |

**不算**：纯背景、政策口号、会议议程、与项目无关的总体论述、对他项目的描述、申报方的自我夸赞形容词（无具体指涉）、未来计划（计划≠已发生）。

---

## 2. 字段（每项一行 JSON）

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `item_id` | str | `<project_id>-<publication_id>-K<n>`，n 从 1 起，文档内唯一 |
| `publication_id` | int | 文档 id |
| `project_id` | str | 该文档的主项目（shard 文件已给 `project_id` 列，直接用；不要改判） |
| `item_class` | str | `outcome` / `implementation` |
| `item_subtype` | str | outcome: `award`（获奖入选）/`metric`（量化指标）/`recognition`（领导或上级肯定）/`evaluation`（外部评价、转载引用）/`other_outcome`；implementation: `step`（流程步骤）/`org_role`（组织人员）/`tech_requirement`（技术架构与要求）/`resource`（资金资源）/`failure_adjust`（失败与调整）/`other_impl` |
| `statement` | str | ≤60 字概括（可改写，须保留关键数字与对象） |
| `evidence_quote` | str | **逐字连续原文**，≤120 字；不得拼接、不得改标点 |
| `quote_char_start` | int | 半开区间起点（对 `body_text` 全文字符下标，0 基） |
| `quote_char_end` | int | 半开区间终点，满足 `body_text[start:end] == evidence_quote` |
| `specificity` | int | 1 = 泛泛（"加强技术建设"）；2 = 有对象无细节（"建设了统一平台"）；3 = 有具体做法/数字/结构（"设 6 个岗位、每日 3 次值班"） |
| `transferability` | int | 1 = 不可迁移（依赖本地关系、领导关注、独家资源）；2 = 需改编（同层级可借鉴但须改）；3 = 可直接照做（流程、配置、岗位、制度） |
| `notes` | str | ≤80 字；若为改写或存在歧义必须说明 |

**硬校验**：`body_text[start:end] == evidence_quote`（脚本会逐条复算，任一失败整份退回）；`item_id` 唯一；`item_class`/`item_subtype` 枚举合法；`specificity`/`transferability` ∈ {1,2,3}。

---

## 3. 编码流程（每篇）

1. 读文档（`body_excerpt` 可能截断，`truncated=true` 的**必须**回 `outputs/staged/documents.parquet` 取 `body_text` 全文，偏移按全文算）。
2. 找出所有**关于本项目**的知识陈述句，逐条判断类别。
3. 对每条：定位原文片段（≤120 字，尽量包含数字/动作/对象），记录起止下标，评 specificity 与 transferability。
4. 写完该文档后，写一行到 `doc_summary_shard<N>.jsonl`：`{"publication_id":..,"project_id":..,"n_outcome":..,"n_implementation":..,"has_howto":true/false,"notes":""}`；`has_howto` = 是否含至少一条 specificity≥2 的实施类知识（这是"生产知识是否可学"的关键标记）。
5. 全部完成后写 `summary_f1_shard<N>.json`：`{"shard":N,"n_docs_read":54,"n_items":..,"by_class":{"outcome":..,"implementation":..},"by_subtype":{..},"n_docs_with_howto":..,"citation_hit_rate":1.0,"difficulties":[...],"runtime_minutes":..,"self_check":[...]}`。

---

## 4. 判断细则（易错点）

- **获奖/入选**：只编与**本项目名称或其明确代称**直接对应的获奖事实；"某集团 3 个案例入选"若未点本项目名，不编本项目（可记 `uncertain:未点名`）。
- **指标**：必须有数字与口径（"全年阅读量 3.2 亿"算；"影响力大幅提升"不算）。
- **领导肯定**：算 `recognition`（这是"认可"，不是"实施知识"）；领导**到访调研**本身不是知识项，除非文中给出该项目的具体做法。
- **技术合作/签约**：`signed` 类事实**不是**实施知识；只有文中说明"如何部署/如何对接/接口与数据规范"才算 `tech_requirement`。
- **转载与引用**：媒体转述他机构做法时，仍按"该文档涉及的项目的知识项"编；若转述的是**别家项目**的做法，不编（记 notes）。
- **同一句包含两类**：拆成两条，各自给最小片段（不得共用同一片段两条）。
- **计划/目标**（"将建设""计划上线"）：不编；若文档主体是计划文，`doc_summary.notes` 记 `plan_only`。

---

## 5. 产出与写域

- `outputs/f1/kitems_shard<N>.jsonl`（每项一行）
- `outputs/f1/doc_summary_shard<N>.jsonl`（每篇一行，54 行）
- `outputs/f1/summary_f1_shard<N>.json`
- 如遇规范未覆盖情形：写进 `summary_f1_shard<N>.json` 的 `difficulties`，**不要自行扩字段**
- 写域仅 `outputs/f1/`；**不得改** `outputs/extract/*`、`outputs/staged/*`
- run_log：各自用 Lead 指派的编号（R-064 / R-065 / R-066），写前查当前最大号，若冲突则顺延并在条目内注明

## 6. 与下游的接口

- `research-design` 用 `kitems_shard*.jsonl` 聚合：每项目的 outcome/implementation 项数、平均 specificity/transferability、`has_howto` 文档占比、跨媒体复现（同一 `statement` 主题在几篇文档出现）。
- 论文中禁止把"知识项数"当作"知识量"直接比较不同长度的文档；聚合时必须给分母（文档数/字数）。
