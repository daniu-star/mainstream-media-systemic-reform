# 数据字典（DATA DICTIONARY）

本仓库公开三类数据：原始索引、主题筛选语料、研究派生数据。全库 2,220,249 篇正文见 Release（见 `data/fulltext/README.md`）。

口径说明：所有文件均为 UTF-8；CSV 用逗号分隔、首行为表头（部分含 BOM）；日期为 `YYYY-MM-DD`；空值一律留空或 `null`，不做零填充。

---

## 1. 原始数据（`data/raw/`）

### 1.1 `全库索引.csv.xz` / `全库索引.parquet`

全库刊发记录的索引，**不含正文**。2,220,249 行，177 家媒体，日期 2024-01-01 至 2026-10-31。

| 列 | 类型 | 说明 |
|---|---|---|
| `publication_id` | int64 | 刊发记录主键，全库唯一；与 `articles_full.parquet` 一一对应 |
| `日期` / `pub_date` | date | 刊发日期；`date_precision` 见 3.1 |
| `media_id` | str | 媒体主键，对应 `media_199.csv` |
| `标题` / `title` | str | 报道标题 |
| `路径` / `path` | str | 若来源于站内栏目页则为栏目路径，否则为空 |
| `内容形态` / `content_kind` | str | `article`（2,173,724 条）或 `video`（46,525 条） |
| `ym` | str | 发布年月，`YYYY-MM`（34 个取值） |

`.parquet` 与 `.csv.xz` 内容等价，后者为交付原件（含表头），前者便于直接读取。

### 1.2 `全库统计_按媒体.csv`

199 家媒体的年度统计。列：`media_id, 媒体, 类型, 层级, 大区, 省份, 篇数, 有稿天数, 最早日期, 最晚日期, 站点`。

> ⚠ 已知缺陷：交付原件（`data/raw/_as_delivered/`）中该表表头第 7 列为「站点」、第 8 列为「篇数」……与数据列序不一致。本仓库发布的为**修正表头版**（见 `docs/KNOWN_LIMITATIONS.md` 第 1 条）。`篇数` 合计 2,220,249，按类型/层级/大区汇总与 `全库总量统计.md` 完全一致。

### 1.3 `全库统计_按年月.csv`

34 行，列 `年月, 刊发记录数, 媒体数`；`刊发记录数` 合计 2,220,249。

### 1.4 `抓取任务状态.csv`

采集任务状态快照，40 行，列 `状态, 最后错误, 任务数`；合计 3,500,317（done 2,943,721 / failed 556,579 / pending 17）。与原始交付说明所记 3,502,433 差 2,116 条，差异原因见 `docs/KNOWN_LIMITATIONS.md` 第 2 条。

### 1.5 `media_199.csv`

媒体池。列：`media_id, official_name, media_type, level, level_status, region, province, city, supervisor, press_no, inclusion_reason`。

- `media_type`：`newspaper` 114 / `website` 57 / `broadcast` 28。
- `level`：`central` 7 / `province` 64 / `city` 128；`level_status` 为 `inferred`（197 家）或 `verified`（2 家）。
- `region`：`east` 56 / `west` 46 / `north` 34 / `central` 30 / `south` 26 / `national` 7。

### 1.6 词库与规则（`data/raw/lexicon/`、`data/raw/samples/`）

- `主题规则_v6.json` / `主题规则_v6.md`：主题筛选词表（`lexicon_version=6`，`rules_hash=97ea45dff59acf7e`），含词条、所属子话题族、匹配字段与权重。
- `样本_A.csv` / `样本_B.csv` / `样本_C.csv` / `样本_W.csv`：四层分层抽检样本各 50 篇，用于人工核验筛选精度（见 `docs/VERIFICATION_REPORT.md`）。

---

## 2. 主题筛选语料（`data/filtered/`）

### 2.1 `筛选数据.csv` / `筛选数据.parquet`

6,716 篇主题相关正文，144 家媒体，5,792 个唯一正文哈希。与 `articles_full.parquet` 的 6,716 条记录逐字段一致（标题、正文、日期、URL、哈希均已核验）。

| 列 | 说明 |
|---|---|
| `publication_id` | 主键，6,716 个，互不重复 |
| `tier` | 筛选层级：A 2,677 / B 2,803 / C 560 / W 676；A 精度最高，W 仅命中「印记词」 |
| `score` | 词表匹配得分 |
| `thin` | 是否为薄样本（正文短于阈值） |
| `lexicon_version` | 词库版本，`6` |
| `terms` | 命中的词条，`；`分隔 |
| `families` | 命中的子话题族，`；`分隔（总论 3,768 / 技术平台 3,184 / 内容生产 497 / 经营政务 487 / 治理导向 260 / 体制机制 66 / 国际传播 33） |
| `matched_fields` | 命中字段（`title`/`body`/`both`） |
| `dup_sha` | 正文精确同文的短哈希（跨媒体重复时相同） |
| `media_id` / `official_name` | 媒体主键与规范名 |
| `media_type` / `level` / `region` / `province` | 媒体属性，取自 `media_199.csv` |
| `publish_date` | 刊发日期 |
| `title` | 标题 |
| `author` | 署名 |
| `source_label` | 来源标签 |
| `canonical_url` | 规范网址 |
| `content_sha256_full` | 正文全文 SHA-256（与 `articles_full.parquet.content_sha256` 一致） |
| `content_kind` | `article` / `video` |
| `text_kind` | 文本类型：正文 / 目录 / 名单等 |
| `date_source` | 日期来源标记 |
| `body_text` | 正文全文 |
| `body_len` | 正文字符数（仅 parquet 提供） |

### 2.2 `筛选数据_精简.csv`

同上 22 列的精简版（中文列名，去掉正文与哈希细节），便于快速浏览。

### 2.3 `统计_筛选结果.md`、`主题规则_v6.md`

筛选统计与词表说明。

### 2.4 去重组（`data/filtered/去重组/`）

- `duplicate_groups.csv`：全库精确同文组 **92,752 组**，列 `content_sha256, group_size, publication_ids, media_ids, first_date, last_date, representative_id`；组内 `publication_ids` 以 `|` 分隔。注意此表基于**全库 222 万条**计算（不只 6,716 篇）。
- `near_dup_clusters.parquet`：6,716 篇的 5-gram MinHash 近重复簇，6,716 行 × 5 列（`publication_id, cluster_id, cluster_size, is_representative, minhash_sig`）。

---

## 3. 全库正文（Release `v1.0-fulltext`）

### 3.1 `articles_full.parquet`

2,220,249 行 × 28 列，全库刊发记录含正文。`publication_id` 唯一，日期范围与索引一致；`content_sha256` 唯一值 2,049,180（约 7.7% 为跨媒体同文）。

| 列 | 说明 |
|---|---|
| `publication_id` | 主键 |
| `media_id` | 媒体主键 |
| `channel_id` / `entry_id` / `site_article_id` | 采集端栏目与条目编号（内部字段） |
| `original_url` / `canonical_url` | 原始网址与规范网址 |
| `title` / `subtitle` / `lead` | 标题、副题、导语 |
| `author` | 署名 |
| `source_label` | 来源标签 |
| `published_at` / `publish_date` / `date_precision` / `date_source` | 发布时刻、刊发日期、日期精度与来源标记 |
| `body_text` | 正文 |
| `content_sha256` | 正文 SHA-256 |
| `fetched_at` | 采集时间 |
| `content_kind` | `article` / `video` |
| `program_name` / `source_channel` / `broadcast_time` / `duration_seconds` / `media_url` / `transcript_state` | 广播电视类记录的栏目、频道、播出时间、时长、媒体地址、转录状态 |
| `text_kind` | 文本类型 |
| `quality_state` | 采集质量标记 |

空值：`published_at` 缺失 90.9%（时间分析一律用 `publish_date`）；`original_url` 及部分采集端字段对历史批次为空。

### 3.2 `raw_index.jsonl.gz`

精简索引的 JSONL 导出，2,103,982 行（历史批次快照，少于全库 222 万条），每行含 `publication_id, media_id, media_name, date, title, url`。

---

## 4. 研究派生数据（`data/research/`）

### 4.1 `staged/index_stage.parquet`

2,220,249 行 × 7 列：`publication_id, pub_date, media_id, title, path, content_kind, ym`。数据接入层，与原始索引一致。

### 4.2 `staged/documents.parquet`

2,220,249 行 × 16 列：`publication_id, media_id, title, publish_date, date_precision, published_at, body_text, content_sha256, content_kind, text_kind, canonical_url, media_url, source_label, quality_state, body_len, ym`。全库正文的接入副本（与 `articles_full.parquet` 的 ID 集合完全相等，已核验）。

### 4.3 事件账本 `staged/events.parquet`

162 行 × 54 列。核心字段（抽取规范 v1.2，13 类事件）：

| 列 | 说明 |
|---|---|
| `event_id` | 事件主键，`<project>-<publication_id>-E<n>`；交叉复核重抽者用 `-R<shard><n>` |
| `publication_id` | 来源刊发记录 |
| `project_id` | 项目主键（`p01`—`p60`） |
| `event_type` | 13 类：`publicity, learning, intent, signed, deployed, operating, self_configured, independent_redevelopment, original_innovation, onward_supply, ended, institutional_establishment, product_launch` |
| `event_subtype` | 事件子类型（如 `platform_access`, `award`, `joint` 等，见 `CODEBOOK.md`） |
| `status` | `planned / reported_occurring / reported_completed / explicit_negative / unknown` |
| `subject_role` | 主体角色：`applicant_self / provider / adopter / third_party / unclear` |
| `receiver_org_name` / `receiver_media_id` / `receiver_media_id_resolved` | 接收方名称、媒体主键（抽取时多留空）、映射后的媒体主键 |
| `receiver_granularity` | 接收方颗粒度：`named / collective / unknown` |
| `provider_org_name` | 供给方名称 |
| `direction` | 方向：`provider_to_receiver / joint / unclear` |
| `adoption_mode` | 多值数组：`full_system / module / content_cooperation / training / consulting / none` |
| `evidence_tier` | 证据等级：`self_rnd_verbatim / joint_rnd / claim_only` |
| `event_date` / `date_source` / `date_range` | 事件日期、日期来源、日期区间 |
| `evidence_quote` / `quote_char_start` / `quote_char_end` | 逐字引文与字符偏移（半开区间，`body_text[start:end]==quote` 已全量校验） |
| `fact_key` / `fact_group_key` / `dup_group_id` / `fact_group_key` | 事实键与去重键（引文规范化后 SHA-1 前 12 位） |
| `confidence` | 抽取置信度 0—1 |
| `notes` | 判读说明 |
| `receiver_match_method` / `receiver_match_score` / `receiver_match_needs_review` | 接收方映射方法、相似度与待复核标记 |
| `receiver_is_party_gov_body` / `receiver_is_self_pair` / `receiver_pair_class` | 接收方性质：党政机构、自身配对、配对分类 |
| 其余 | 质检列（`n_missing_core, enum_violations, excluded_reason, match_basis, pub_shard, reception_class, is_adoption_type, is_innovation_type, in_ledger` 等），复现校验用 |

### 4.4 文档级相关度 `staged/doc_level.parquet`

614 行 × 15 列，每篇抽取池文档一行：`publication_id, projects_mentioned[], doc_relevance, relevance_reason, is_duplicate_reprint, dup_group_id, has_adoption_language, n_events, shard, source_file, source_row, n_events_actual, n_events_counted, n_events_match, excluded_reason`。`doc_relevance`：`about_project 123 / partial 39 / mention_only 59 / false_positive 393`。

### 4.5 事实账本 `staged/fact_ledger.parquet`

134 行 × 30 列（134 个事实，人读口径的 `fact_key` 为 115 个）：事件按事实键归并后的账本，含 `fact_group_key, fact_key, fact_keys[], project_id, n_evidence, evidence_ids[], publication_ids[], event_types[], event_type_primary, statuses[], subject_roles[], receiver_granularities[], receiver_names[], providers[], directions[], evidence_tiers[], first_event_date, last_event_date, first_publish_date, n_docs, n_named_external_adoption_evidence, has_adoption, max_confidence, needs_review, receiver_media_ids[], n_receiver_resolved_external, n_receiver_unresolved`。

### 4.6 项目队列 `staged/projects.parquet` 与 `staged/aliases.parquet`

- `projects.parquet`：60 行 × 21 列，冻结项目队列（2024-09-02《广西日报》第四届中国报业深度融合发展创新案例名单）。列含 `project_id, project_name, category, applicant_org, applicant_media_id, eligibility_scope, recognition, recognition_source, traceability, docs_all, docs_curated, media_n, doc_tier, observable_high_med_low, alias_n` 等。
- `aliases.parquet`：179 行 × 13 列，项目名别名：`project_id, alias, alias_type, risk_final, source, note` 等；`risk_final` 为别名误命中风险分级（`low/medium/high`）。

### 4.7 检索与对照 `staged/retrieval_log_v2.parquet`、`staged/peer_cases.parquet`、`staged/receiver_org_map.parquet`

- `retrieval_log_v2.parquet`：4,059 行 × 30 列，v2 口径（`exact + alias(low/medium)`，排除锚点自身）的检索命中记录，含 `publication_id, project_id, alias, alias_type, risk_final, match_type, matched_field, score, snippet` 等。
- `peer_cases.parquet`：98 行 × 20 列，同期可比案例（12 份名单 + 86 条目）。
- `receiver_org_map.parquet`：50 行 × 17 列，接收方 → 媒体映射结果（`receiver_name, media_id, method, score, needs_review, reason`）。

### 4.8 时间模块 `staged/panel/`

| 表 | 行数 | 内容 |
|---|---|---|
| `calendar.parquet` | 49 | 34 个月 + 11 个完整季度 + 2026Q4 部分；含 `is_complete, period_start, period_end` |
| `publisher_month.parquet` | 6,766 | 媒体 × 月：`n_docs, has_doc`（观测为 0 与未观测分开记录） |
| `coverage_curve.parquet` | 34 | 逐月覆盖：`n_media_active, n_media_in_library, coverage_ratio` |
| `event_time.parquet` | 40 | 事件时间相对名单刊发日 D0=2024-09-02 的偏移 |
| `project_clock.parquet` | 60 | 项目时钟：`d0_date, w30_end, w90_end, w180_end, w365_end, m6_end, m12_end, m18_end, m24_end` 及可得性 |
| `network_period.parquet` | 19 | 网络期：11 个完整季 + 6 个月等长窗口 |
| `media_map.parquet` | 199 | 媒体池（在库 177 + 库外 22） |
| `reform_subject_map.parquet` | 93 | 改革主体映射 |
| `org_function_period.parquet` | 3,480 | 机构 × 功能 × 季（58 主体 × 5 功能 × 12 季） |
| `eligible_org_panel.parquet` | 2,124 | F5 固定面板：177 媒体 × 12 季；`in_main_analysis` 为 11 个完整季（1,947 行）；`is_eligible_2024h1` 标基期可观测 |

### 4.9 语义抽取池 `extract/`

`p2_pool.parquet`（614 行 × 21 列，v2 候选池）、`p2_shard1—6.parquet`（分片，每片 ≤103 篇、≤295k 字）、`pilot_pool.parquet` / `pilot_shards.parquet`（小试池 63 篇）、两份 `*_meta.json`；原始抽取输出为 `events_shard1—6.jsonl`、`doc_level_shard1—6.jsonl`（JSONL，每行一条事件/文档），规范见 `EXTRACTION_SPEC_v1.1.md`、`v1.2.md`。

### 4.10 F1 知识项 `f1/`

`f1_items_agg.parquet`：230 行 × 18 列（`item_id, publication_id, project_id, item_class, item_subtype, statement, evidence_quote, quote_char_start, quote_char_end, specificity, transferability, notes, doc_relevance, publish_date, doc_chars_read, doc_chars_full, doc_truncated, has_howto_doc`）。`item_class`：`outcome 96 / implementation 134`。

`f1_effects.json`：知识项聚合与项目级配对差（bootstrap 1,000 次，seed 20261124），含密度、specificity、transferability 的差值与 95% CI。

### 4.11 F2 / F3 / F4 / F5 `f2/ f3/ f4/ f5/`

- `f2/events_v2_summary.json`：F2 事件构成与 `main_outcome=null` 说明；`f2/events_by_month.csv`；`f2/receiver_mapping_report.md`。
- `f3/paths.json`：30 条采用类事件的路径分类（独立实施 12 / 联合研发 3 / 持续服务接入 13 / 不可归类 2）；`f3/case_pairs.md`、`f3/findings.md`。
- `f4/provider_edges_rules.parquet`（7,476 行 × 候选边原始规则层）、`f4/provider_edges_r2.parquet`（R2 收紧层）、`f4/provider_edges_r3.parquet`（R3 结构主语层）、`f4/edges_clean.parquet`（6 行 × 23 列，可验证边）、`f4/edge_precision_*.csv`（人工判读）、`f4/f4_verdict.md`、`f4/f4_observability.md`、`f4/network_summary.json`。
- `f5/org_function_period_v2.parquet`（10,620 行 × 23 列，177 机构 × 12 季 × 5 功能）、`f5/org_quarter_function_rules.parquet`（规则层 10,620 行 × 20 列）、`f5/f5_reading_pack.parquet`（226 篇待判读样本）、`f5/panel_v2_summary.json`。

### 4.12 审计与校验 `audit/`、`validate/`

- `audit/ingest_report.json`：数据接入对账（2,220,249 / 6,716 / 5,792 / 144 四基线，`verdict: PASS`）。
- `audit/capability_check.md` / `capability_check_v2.md`：数据能力七问（三口径可观测性 27/39/41 项，traceable 2/9/10）。
- `audit/alias_precision_*`：别名精确率实测（严格 22/50=0.44，收紧 R2 20/22=0.909，样本与判读表齐全）。
- `audit/recall_sample.csv` / `recall_judgment.csv`：召回审计 100 篇抽样与判读（yes 0 / unsure 7 / no 93）。
- `validate/claim_ledger.csv`：63 行 × 18 列的 claim 账本（`claim_id, finding_id, claim_text, analysis_unit, sample_n, denominator, time_scale, window, panel_version, coverage_rule, estimate, ci, model_spec_id, table_path, figure_path, evidence_ids, source_scope, status`）；论文正文每一个数字均对应其中一条。
- `validate/g3_reconcile_v4.{md,json}`：全篇逐句数字对账（336 条表述、mismatch 0）。
- `validate/contract_report.md` / `g2_ledger_report.md`：契约校验 C1—C8 全过。

### 4.13 论文与图表 `data/paper/`

`论文全文_v3.md`、`论文全文_v3.docx`、六节分稿、`研究样本表.csv`（13 行 × 5 列）、`图表设计方案.md`（五组图 × 12 字段）、`style_check.json`；v1、v2 版本见仓库 `paper/` 目录。

---

## 5. 覆盖与口径要点

- 研究窗口 2024-01-01 至 2026-10-31，34 个月，11 个完整季度（2026Q4 截尾于 10-31）。
- 月度活跃媒体覆盖：2024-01 98 家 → 2024-06 谷底 56 家 → 2026-10 138 家；跨期比较须附覆盖曲线。
- 媒体层级无县级（县域融媒体中心在本语料中只作报道对象出现），层级比较止于市级。
- 22 家媒体在窗口内无稿，观测记 `has_doc=false`，不记 0。
- 项目队列 60 项为冻结队列；项目可观测性分高 5 / 中 15 / 低 40。
