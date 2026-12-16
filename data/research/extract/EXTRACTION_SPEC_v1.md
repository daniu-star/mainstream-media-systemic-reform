# 事件抽取规范 v1（P1 小试冻结版）

> 版本：`extract_spec_v1` ｜ 生效：2026-11-24 ｜ 适用：F2/F3 事件账本、F1 配对归组、F5 创新事件
> 依据：02 任务书 §3.3/§3.4/§3.5、`config/analysis_plan.yaml` 事件定义。任何字段名不得改写，机读依赖此 schema。

## 0. 输入

| 项 | 值 |
| --- | --- |
| 文档池 | `正式研究/outputs/extract/pilot_shards.parquet`（63 篇，列见下） |
| 关键列 | `publication_id`（去重键，不用 url）、`title`、`body_text`（正文全量）、`body_excerpt`（前 6,000 字，阅读用）、`truncated`、`projects`（该文档命中的项目，逗号分隔）、`match_terms`（命中词）、`shard`、`review_shard` |
| 项目表 | `正式研究/outputs/extract/pilot_projects.csv`（project_id / project_name / applicant / category_short） |
| 口径 | 一篇文档可对多个项目各抽事件；`projects` 列给了候选项目，但**是否真属于该项目须由正文判断**，判断不了就不抽（记入 summary 的 false_positive_candidates） |

只允许读这两份文件与本文档，不读 `documents.parquet` 全库（2.5GB，且非本任务范围）。若需看某篇被截断的全文，用 DuckDB 按 `publication_id` 从 `pilot_shards.parquet` 取 `body_text`。

## 1. 输出

1. `正式研究/outputs/extract/events_shard<s>.jsonl`：一行一个事件，UTF-8，无 BOM，行末无多余空格。
2. `正式研究/outputs/extract/review_shard<k>_by_shard<s>.jsonl`：`<s>` = 自己的 shard，`<k>` = `review_shard` 列等于自己 shard 的那批文档（每 shard 4 篇）。
3. `正式研究/outputs/extract/summary_shard<s>.json`：见 §5。
4. 追加 `正式研究/04_运行日志/run_log.md` 一条（R-###，取当前最大号 +1；本轮从 R-023 起）。**只追加，不改他人条目。**

## 2. 事件 JSON 字段（严格，缺一不可）

```json
{
  "event_id": "P35-101916-E1",
  "publication_id": 101916,
  "project_id": "P35",
  "receiver_org_name": "广州日报报业集团",
  "receiver_media_id": null,
  "provider_org_name": null,
  "event_type": "publicity",
  "status": "reported_completed",
  "adoption_mode": [],
  "event_date": "2026-04-03",
  "date_source": "publish_date",
  "evidence_quote": "……原文连续片段≤120字……",
  "quote_char_start": 120,
  "quote_char_end": 168,
  "confidence": 0.9,
  "notes": ""
}
```

- `event_id`：`<project_id>-<publication_id>-E<序号>`，同一文档内从 1 递增。
  **复核文件用 `-R<shard><序号>`**（如 `P26-298117-R11`）：交叉复核会重抽他人主场文档，若沿用 `-E` 会与主场文件撞 id（v1 首轮实测 5 处重复，已按此规则修正）。
- `event_type`（11 值，单选）：`publicity`（宣传报道/成果展示，无采用含义）、`learning`（调研/考察/培训/座谈学习）、`intent`（计划/拟/筹备）、`signed`（签约/协议）、`deployed`（上线/接入/部署/正式运行/采购交付）、`operating`（已在使用/日常运行/持续服务）、`self_configured`（自主配置/本地化改造，非独立研发）、`independent_redevelopment`（二次开发/改造/独立建设，有主体证据）、`original_innovation`（原创功能/产品/技术，有主体证据）、`onward_supply`（向第三方提供/输出/授权/共建）、`ended`（停用/终止/退出）。
- `status`（5 值）：`planned`、`reported_occurring`、`reported_completed`、`explicit_negative`、`unknown`。
- `adoption_mode`：可多值数组，取值 `full_system`、`module`、`content_cooperation`、`training`、`consulting`、`none`；无法判断用 `[]`。
- `event_date`：原文可定的日期（`YYYY-MM-DD`）；只能定到年月用 `YYYY-MM`；完全没有就 `null`。
- `date_source`：`body`（正文明确日期）、`title`、`publish_date`（仅当事件与报道同时发生时）、`inferred_from_context`（须在 notes 说明）、`none`。
- `evidence_quote`：**必须是 `body_text` 中逐字连续的片段**（≤120 字，允许含标点）；不得改写、不得拼接、不得加省略号。
- `quote_char_start` / `quote_char_end`：`body_text` 的 0-based 半开区间 `[start, end)`，须满足 `body_text[start:end] == evidence_quote`。
- `confidence`：0—1，仅表示"此事件是否真的发生了"，不表示"是否属于该项目"。
- `notes`：≤80 字；判断依据、歧义点、为何记 unknown。

## 3. 判定规则（硬约束）

1. **计划不是采用**：出现"拟/计划/将/筹备/预计/力争"等，`event_type∈{intent}` 或 `status=planned`；签约只记 `signed`，不得升格为 `deployed`。
2. **否定与终止**：出现"未/没有/暂停/叫停/终止/退出/不再"，`status=explicit_negative` 或 `event_type=ended`；不得记为正向事件。
3. **方向**：`provider→receiver` 只认原文句式（"为/向…提供/建设/部署"、"由…承建/开发"）；方向不清时 `provider/receiver` 留 null 并写 notes，**不得猜**。
4. **主体**：`independent_redevelopment` / `original_innovation` 必须有"本机构自己完成"的原文证据（如"自主研发""自主设计""独立开发"）；只是"使用了某系统"不算。
5. **泛泛提及不算事件**：仅出现"媒体融合""技术平台"等通用词、或仅出现项目名而无动作/主体的段落，不抽事件。`publicity` 只在报道确实在介绍该项目成果时抽（用于 F1 源端识别）。
6. **同一事实不重复抽**：同一文档内同一项目同一件事只抽 1 条（多篇报道各自抽，不去重跨篇）。
7. **不确定就不抽**：宁可漏，不可造。判断不了归属项目的，记入 summary 的 `false_positive_candidates`，不写事件。

## 4. 质量自查（写盘前必须执行）

用 Python 校验每条：`body_text[start:end] == evidence_quote` 为真、`event_type`/`status` 在枚举内、`event_id` 唯一、`publication_id` 在池内。把校验脚本与结果写入 summary 的 `self_check`。引证命中率低于 0.98 必须自查修正后重写。

## 5. summary_shard<s>.json 字段

```json
{
  "shard": 1, "agent": "extraction-a", "spec_version": "extract_spec_v1",
  "n_docs_read": 21, "n_docs_with_events": 12, "n_events": 27,
  "by_event_type": {"learning": 8, "deployed": 5},
  "by_status": {"reported_completed": 9},
  "citation_hit_rate": 1.0,
  "n_truncated_docs_read_full": 0,
  "false_positive_candidates": ["P35-xxxxxx：正文只出现栏目名，无项目实质内容"],
  "difficulties": ["……"],
  "runtime_minutes": 25,
  "self_check": {"unique_event_ids": true, "enum_ok": true, "quote_match_all": true}
}
```

## 6. 禁止事项

- 不得修改 `pilot_shards.parquet`、`pilot_projects.csv`、本规范、他人 jsonl。
- 不得改动/删除 run_log 既有条目；只追加自己的。
- 不得在未读正文的情况下凭标题或命中词造事件。
- 不得把 `projects` 列直接当成事实归属；它是候选，不是结论。
