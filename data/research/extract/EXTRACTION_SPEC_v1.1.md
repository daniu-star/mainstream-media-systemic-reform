# EXTRACTION_SPEC v1.1（P2 定向抽取规范）

- 版本：v1.1（2026-11-24），supersedes v1；变更来源：validation `qa_report.md` §5 的 15 条条款级修订建议 + G1 条件 C1。
- 适用：P2 Track A（项目事件，614 篇）与 Track B 复核抽样。
- 不可协商：本规范的枚举、字段名、判定规则一经冻结，抽取 Agent 不得自行增删；遇到规范未覆盖的情形，写入 `notes` 并在 `summary.difficulties` 上报，**不得自创字段**。

## 0. 输出文件（每个 shard 三件）

| 文件 | 内容 |
|---|---|
| `events_shard<N>.jsonl` | 一行一个事件对象（§1 schema） |
| `doc_level_shard<N>.jsonl` | 一行一篇文档的文档级判定（§2），覆盖本 shard 全部文档 |
| `summary_shard<N>.json` | 汇总与自检（§5） |

复核文件命名：`review_shard<目标shard>_by_shard<本shard>.jsonl`，事件 id 用 `-R<本shard><序号>`。

## 1. 事件对象 schema（字段顺序固定）

```json
{
  "event_id": "<project_id>-<publication_id>-E<n>",
  "publication_id": 123456,
  "project_id": "P58",
  "event_type": "deployed",
  "event_subtype": "function_online",
  "status": "reported_completed",
  "subject_role": "adopter",
  "receiver_org_name": "某某日报社",
  "receiver_media_id": "m1234abcd",
  "receiver_granularity": "named",
  "provider_org_name": "浙江日报报业集团",
  "direction": "provider_to_receiver",
  "adoption_mode": ["full_system"],
  "evidence_tier": "claim_only",
  "event_date": "2024-09-02",
  "date_source": "body",
  "date_range": ["2024-09-02", "2024-09-06"],
  "evidence_quote": "原文逐字连续片段",
  "quote_char_start": 1024,
  "quote_char_end": 1078,
  "fact_key": "cb_model_launch_2024",
  "dup_group_id": "acd0dd2a7956",
  "confidence": 0.8,
  "notes": "判定说明，≤120 字"
}
```

### 1.1 枚举（不得越界）

- `event_type`（13 值）：`publicity` / `learning` / `intent` / `signed` / `deployed` / `operating` / `self_configured` / `independent_redevelopment` / `original_innovation` / `onward_supply` / `ended` / **`institutional_establishment`**（新·机构设立/揭牌/成立） / **`product_launch`**（新·产品发布，非上线）
- `event_subtype`（仅 deployed/operating 必填，其余 null）：`system_launch` / `function_online` / `platform_access` / `infrastructure` / `other`
- `status`（5 值）：`planned` / `reported_occurring` / `reported_completed` / `explicit_negative` / `unknown`
- `subject_role`（5 值）：`applicant_self`（申报方自身） / `adopter`（接收/采用方） / `provider`（供给方） / `third_party` / `unclear`
- `receiver_granularity`（3 值）：`named` / `collective`（"近百家媒体""各级媒体"等不可枚举群体） / `unknown`
- `direction`（4 值）：`provider_to_receiver` / `receiver_to_provider` / `joint`（对等共建，无单向供受） / `unclear`
- `adoption_mode`（多值，可空数组）：`full_system` / `module` / `content_cooperation` / `training` / `consulting` / `none`
- `evidence_tier`（4 值，仅创新类必填，其余 null）：`self_rnd_verbatim` / `joint_rnd` / `claim_only` / `unknown`
- `date_source`（5 值）：`body` / `title` / `publish_date_fallback` / `inferred_from_context` / `none`
- `confidence`：0—1，一位小数

### 1.2 硬性规则（违反即判 type_wrong）

**R1 计划≠发生**：`拟/计划/将/有望/预计` → `status=planned`；只有"已上线/已投入/已建成/正式运行"才是 `reported_completed`。
**R2 签约≠部署**：`签订/达成战略合作/共同组建/共建` → `signed`（或 `direction=joint` 时同样 signed），不得记 deployed。
**R3 发布≠上线**：`发布产品/推出/亮相` → `product_launch`；`上线/投入运行/正式启用/接入` 才可 deployed。
**R4 设立≠部署**：`揭牌/成立/挂牌/组建` → `institutional_establishment`。
**R5 deployed 主体限定**：`deployed` 的 `receiver_org_name` 必须是**机构**（不是产品名、不是栏目名），且 `subject_role=adopter`；若采用方就是申报方自身 → `subject_role=applicant_self`，且该事件**不计入 F2 跨机构采用**。
**R6 operating 双约束**：需 ≥2 个时点证据，或原文明示"运行≥3 个月/已稳定运行 N 年"；同一事件若同时有 deployed，`operating.event_date ≥ deployed.event_date`。
**R7 learning 主体限定**：`learning` 的学习方必须是接收机构（他方到访/调研/培训/取经）；申报方自己"交流发言/分享经验/介绍做法" → `publicity`。
**R8 original_innovation 逐字白名单**：原文必须出现 `自主研发/自主设计/独立开发/自主研制/自研/自主开发` 之一 → `evidence_tier=self_rnd_verbatim`；出现 `联合研发/合作研发/共同开发/参与开发` → `joint_rnd`；仅有"首个/首创/国内首家/填补空白"等首创宣称 → `claim_only`（**claim_only 不进 F5 的 I_it**）。
**R9 否定不记正向**：`未/没有/尚未/并非` + 事件词 → `status=explicit_negative`，不构造正向事件。
**R10 方向不猜**：供受方向原文不可判 → `direction=unclear` 且 provider/receiver 留 null；对等共建 → `direction=joint`，双向机构都写进 `notes`，不使用 provider/receiver 字段。
**R11 一行一接收方**：一条证据涉及多个接收方 → 拆成多行，每行一个 `receiver_org_name`；不得把"5 家媒体"塞进单行。
**R12 collective 不建 pair**：`receiver_granularity=collective` 时 `receiver_org_name`/`receiver_media_id` 必须为 null，`notes` 写原文表述。
**R13 泛泛提及不抽**：仅出现项目名/术语而无任何事件证据 → 不抽，记入 `doc_level` 的 `doc_relevance=mention_only`。
**R14 跨篇同事实**：同一事实被多篇报道（含转载）→ 每篇各自抽（F1 需要），但必须给同一 `fact_key`（`<主题缩写>_<年份>` 形式，如 `cb_model_launch_2024`）；`dup_group_id` 取 `content_sha256` 前 12 位（同文转载自动相同）。
**R15 时间从严**：`event_date` 只取原文明确日期；区间陈述取**区间首日**并填 `date_range`；"截至 X 年 X 月"的累计快照**不得**当事件日 → `event_date=null`、`date_source=inferred_from_context`；仅有稿件的日期 → `date_source=publish_date_fallback`（publicity 类默认此值）。
**R16 引证逐字**：`evidence_quote` ≤120 字、必须连续、`body_text[quote_char_start:quote_char_end]==evidence_quote`（半开区间）；不得拼接、不得改写、不得省略号。
**R17 项目归属**：仅当原文的**主体**是该项目的成果/技术/经验才记 `project_id`；同名作品、同名栏目、他单位同名产品、通用词命中 → 不抽，记 `doc_level.doc_relevance=false_positive`。

## 2. 文档级判定（`doc_level_shard<N>.jsonl`，每篇一行）

```json
{
  "publication_id": 123456,
  "projects_mentioned": ["P58","P26"],
  "doc_relevance": "about_project",
  "relevance_reason": "≤80 字，说明主体在讲哪个项目的什么",
  "is_duplicate_reprint": false,
  "dup_group_id": "acd0dd2a7956",
  "has_adoption_language": true,
  "n_events": 2
}
```

- `doc_relevance`（4 值）：`about_project`（主体讲该项目） / `mention_only`（只提及） / `partial`（部分段落讲该项目） / `false_positive`（误命中：同名栏目/作品/他单位产品/通用词）
- `has_adoption_language`：文档是否出现 接入/上线/部署/采购/采用/合作/共建 等采用类表述（供 F2 分母与召回审计用）
- 每篇文档必须出现且仅出现一行；`n_events` 等于该文档在 events 文件中的条数。

## 3. 判定流程（每篇文档）

1. 先读标题+首段，判断 `doc_relevance`（R13/R17）；`false_positive` 直接写 doc_level，不抽事件。
2. 通读全文（截断文档必须取全文，见 §4），按 §1.1 的 13 类事件逐一定位；每定位一条，先确认主体角色（R5/R7）、再确认状态（R1—R4）、再定时间（R15）、再定方向（R10）、再定粒度（R12）、最后写引证（R16）。
3. 同一事实多表述只抽一次（选信息最全的引证），但跨篇必须各抽（R14）。
4. 不确定的一律不抽，进 `false_positive_candidates`（§5）。

## 4. 截断文档

`body_excerpt` 带 `truncated=true` 的文档必须回主库取全文（`documents.parquet` 的 `body_text`）后再判；引证偏移以全文为准并在 `notes` 标 `full_text`。

## 5. summary_shard<N>.json

```json
{
  "shard": 1,
  "n_docs_read": 102,
  "n_docs_full_text": 7,
  "n_events": 61,
  "by_event_type": {"publicity": 12, "deployed": 9},
  "by_subject_role": {"applicant_self": 30, "adopter": 15},
  "by_receiver_granularity": {"named": 12, "collective": 9, "unknown": 3},
  "by_status": {"reported_completed": 40},
  "doc_relevance": {"about_project": 55, "mention_only": 30, "partial": 12, "false_positive": 5},
  "citation_hit_rate": 1.0,
  "n_fact_keys": 41,
  "false_positive_candidates": [{"publication_id": 1, "reason": "≤40 字"}],
  "difficulties": ["..."],
  "self_check": {"dates_in_range": true, "no_enum_violation": true, "one_row_per_receiver": true},
  "runtime_minutes": 12
}
```

## 6. 禁止事项

1. 不得把"计划/签约/发布/设立"记成 deployed/operating（R1—R5）。
2. 不得把申报方自述记成 learning 或跨机构采用（R7）。
3. 不得为凑数补事件；宁可少抽，不得编造（R13）。
4. 不得改写/拼接引证，不得用省略号（R16）。
5. 不得跨 shard 复用 `-E<n>` 编号；复核用 `-R<shard><n>`。
6. 不得在 events 中删除跨篇重复事实（R14）。
7. 不得自行增改字段或枚举值；规范缺口写 `notes` 上报。
