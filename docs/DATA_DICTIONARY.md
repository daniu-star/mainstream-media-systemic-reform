# 数据字典

本字典描述仓库中主要数据集的文件位置、粒度、字段与取值。完整文件清单（382 个文件、逐文件 SHA-256、行数/列数）见 [`../metadata/file_inventory.tsv`](../metadata/file_inventory.tsv) 与 [`../metadata/manifest.json`](../metadata/manifest.json)。

约定：所有 CSV 为 UTF-8（带 BOM），所有 Parquet 为 ZSTD 压缩；日期为 `YYYY-MM-DD` 字符串或日期类型；缺失一律为空 / null，**不以 0 代替未知**。

---

## 1. 原始索引与统计（`data/raw/`）

### 1.1 `全库索引.csv.xz`（40.3 MiB，2,220,249 行 × 6 列）
全库刊发记录的轻量索引，不含正文；xz 压缩。字段：

| 列 | 说明 |
|---|---|
| `publication_id` | 刊发记录唯一 ID（数值字符串，全库唯一） |
| `日期` | 发布日期（2024-01-01 至 2026-10-31，越窗 0 行） |
| `media_id` | 媒体 ID，对应 `media_199.csv`；177 家媒体有稿 |
| `标题` | 报道标题 |
| `路径` | 原始页面路径或 URL 路径 |
| `内容形态` | `article`（2,173,724）或 `video`（46,525） |

### 1.2 `全库索引.parquet`（74.5 MiB，2,220,249 行 × 7 列）
同上索引的 Parquet 版本，增加 `ym`（年月，`YYYY-MM`）并把日期解析为 `pub_date`。字段：`publication_id, pub_date, media_id, title, path, content_kind, ym`。由交付 CSV 转换，字段一一对应。

### 1.3 `media_199.csv`（199 行 × 11 列）
媒体池元数据。字段：`media_id, official_name, media_type, level, level_status, region, province, city, supervisor, press_no, inclusion_reason`。
- `media_type`：`newspaper`（114）、`website`（57）、`broadcast`（28）。
- `level`：`central`（7）、`province`（64）、`city`（128）；**无县级机构**。
- `level_status`：`inferred`（197，按媒体名录推断）、`verified`（2，经原始页面核实）。
- `region`：`east`（56）、`west`（46）、`north`（34）、`central`（30）、`south`（26）、`national`（7）。
- `inclusion_reason`：纳入媒体池的理由（分层抽样说明）。
- 媒体池 199 家 = 在库有稿 177 家 + 无稿 22 家（无稿媒体在 `panel/media_map.parquet` 中 `in_library=false`）。

### 1.4 `全库统计_按媒体.csv`（199 行 × 11 列）
**注意：本文件表头列序已修正**（原始交付包表头第 7 列误标为「站点」，导致与数据列错位；原样文件见 `_as_delivered/全库统计_按媒体_原表头.csv`）。修正后字段：`media_id, 媒体, 类型, 层级, 大区, 省份, 篇数, 有稿天数, 最早日期, 最晚日期, 站点`。199 行 `篇数` 合计 2,220,249。

### 1.5 `全库统计_按年月.csv`（34 行 × 3 列）
`年月, 篇数, 有稿媒体数`；34 行合计 2,220,249。2024-01 为 105,228 篇 / 98 家，2024-06 为 56 家（覆盖谷底），2026-10 为 78,139 篇 / 138 家。

### 1.6 `抓取任务状态.csv`（40 行 × 3 列）
`状态, 最后错误, 任务数` 聚合计数；合计 3,500,317（done 2,943,721 / failed 556,579 / pending 17）。与原始 README 所记 3,502,433 存在 2,116 条差异，见 `docs/KNOWN_LIMITATIONS.md`。

### 1.7 `全库总量统计.md`、`统计_筛选结果.md`、`主题规则_v6.md`、`主题规则_v6.json`、`lexicon/systemic-reform.yaml`
原始交付包所附文字统计与规则文件。`主题规则_v6.json` 含词表（词、权重、子话题族）、匹配字段、`rules_hash=97ea45dff59acf7e`、词库版本 6；`lexicon/systemic-reform.yaml` 为 yaml 版词库。

### 1.8 `samples/样本_A.csv`、`样本_B.csv`、`样本_C.csv`、`样本_W.csv`
主题分层抽样各 50 条（A/B/C/W 四层），用于筛选精度审计；字段同 `筛选数据.csv` 的精简子集。

### 1.9 `pipeline/`
主题筛选与交付导出脚本副本：`topic.py`、`label_topic.py`、`export_handoff.py`、`emit_topic_rules.py`（原仓库 `scripts/`）。仅作口径留档，运行依赖采集系统环境。

---

## 2. 主题筛选正文（`data/filtered/`）

### 2.1 `筛选数据.csv`（92.6 MiB，6,716 行 × 25 列）与 `筛选数据.parquet`（20.5 MiB，6,716 行 × 26 列）

| 列 | 类型 | 说明 |
|---|---|---|
| `publication_id` | int/str | 刊发记录 ID，与全库索引一致 |
| `tier` | str | 匹配精度层：`A`（2,677）、`B`（2,803）、`C`（560）、`W`（676，W 为印记词稿，语义最弱，分析中单列或作敏感性） |
| `score` | int | 命中词权重得分（词库 v6） |
| `thin` | bool | 是否为薄正文记录（135 条；正文短于阈值） |
| `lexicon_version` | int | 词库版本，6 |
| `terms` | str | 命中的主题词，多个以顿号分隔 |
| `families` | str | 子话题族：总论、技术平台、内容生产、经营政务、治理导向、体制机制、国际传播等（可多值） |
| `matched_fields` | str | 命中位置：`title`、`body`、`title+body` 等 |
| `dup_sha` | str | 正文哈希前 12 位（用于同文归并） |
| `media_id` | str | 媒体 ID |
| `official_name` | str | 媒体官方名称 |
| `media_type` | str | `newspaper` / `website` / `broadcast` |
| `level` | str | `central` / `province` / `city` |
| `region` | str | `east` / `west` / `north` / `central` / `south` / `national` |
| `province` | str | 省份（中文） |
| `publish_date` | date | 发布日期（时间分析统一用此字段） |
| `title` | str | 标题 |
| `author` | str | 作者署名（原始文本，可空） |
| `source_label` | str | 来源标注（可空） |
| `canonical_url` | str | 原始页面 URL |
| `content_sha256_full` | str | `body_text` 的 SHA-256（全 64 位）；6,716 条与全库 `content_sha256` 完全一致 |
| `content_kind` | str | `article` / `video` |
| `text_kind` | str | 正文类型（可空） |
| `date_source` | str | 日期来源（可空） |
| `body_text` | str | 新闻正文全文（筛选记录 6,716 条，随本仓库公开） |

Parquet 版额外含 `body_len`（正文字符数）。`筛选数据_精简.csv`（4.2 MiB，6,716 行 × 22 列）为去掉长正文的浏览版，列名中文化（`记录ID, 媒体ID, 媒体名称, 媒体类型, 层级, 区域, 省份, 城市, 发布日期, 标题, 相关层级, 相关分数, 命中词, 子话题族, 命中位置, 薄正文, 去重哈希, 词库版本, 原文链接, 内容类型, 来源标注, 作者`）。

### 2.2 `去重组/duplicate_groups.csv`（12.9 MiB，92,752 组 × 7 列）
全库精确同文组表（按 `content_sha256` 归并），一组一行：`content_sha256, group_size, publication_ids（逗号分隔全部刊发记录 ID）, media_ids, first_date, last_date, representative_id`。用于跨篇同事实去重与转载分析；筛选语料的 6,716 条对应 5,792 个正文哈希（5,792 组）。

---

## 3. 全库正文（Release `v1.0-fulltext`）

### 3.1 `articles_full.parquet`（2,220,249 行 × 28 列，2.4 GiB）
全库刊发记录全字段，含 `body_text`。字段：

`publication_id, media_id, channel_id, entry_id, site_article_id, original_url, canonical_url, title, subtitle, lead, author, source_label, published_at, date_precision, publish_date, body_text, content_sha256, fetched_at, content_kind, program_name, source_channel, broadcast_time, duration_seconds, media_url, transcript_state, date_source, text_kind, quality_state`

要点：`body_text` 非空 2,218,668 条（空 1,581）；正文≥200 字 1,972,074 条（88.8%）；`published_at` 缺失率高（90.94%），时间分析用 `publish_date`；`content_sha256` 为正文 SHA-256，唯一值 2,049,180（重复主要来自转载与同稿多端发布）。

### 3.2 `raw_index.jsonl.gz`（91 MiB）
精简索引 JSONL：每行一条刊发记录的 `publication_id, media_id, media_name, date, title, url`（2,103,982 条，历史导出批次，供与 `articles_full` 对照）。

### 3.3 `media_crawl_2026-11-22.dump` / `media_crawl_research_2026-11-22.dump`
采集系统 PostgreSQL 数据库的 `pg_dump -Fc` 备份（3.3 GiB / 2.9 GiB），含 `publication`、`media`、`topic_label`、`crawl_task` 等 25 张表。仅在 Release 提供，供需要逐表复现采集/清洗流程者使用（`pg_restore`）。

---

## 4. 研究派生表（`data/research/`）

### 4.1 `staged/`（研究用共享表）

| 文件 | 行 × 列 | 说明 |
|---|---|---|
| `events.parquet` | 162 × 54 | **事件账本**（核心表）。一行一条「项目—刊发—事件」。关键列见 4.1.1 |
| `doc_level.parquet` | 614 × 15 | 文档级相关度与排除原因：`publication_id, projects_mentioned, doc_relevance, relevance_reason, is_duplicate_reprint, dup_group_id, has_adoption_language, n_events, shard, source_file, source_row, n_events_actual, n_events_counted, n_events_match, excluded_reason` |
| `fact_ledger.parquet` | 134 × 30 | **事实账本**：按 `fact_group_key` 聚合的事件事实（134 事实；人读 `fact_key` 口径 115）。含 `fact_group_key, fact_key, fact_keys, project_id, n_evidence, evidence_ids, publication_ids, event_types, event_type_primary, statuses, subject_roles, receiver_granularities, receiver_names, providers, directions, evidence_tiers, first_event_date, last_event_date, first_publish_date, dup_group_ids, n_docs, n_named_external_adoption_evidence, has_adoption, max_confidence, needs_review, receiver_media_ids, receiver_media_ids_self, n_receiver_resolved_external, n_receiver_unresolved` |
| `projects.parquet` | 60 × 21 | 冻结项目队列：`project_id, seq, category, category_short, project_name, applicant, recommender, note, recognition, recognition_source, applicant_media_id, applicant_media_name, map_method, map_score, alias_count, pre_candidate_docs, observability, parsed_at, script_version, candidate_docs, observability_note` |
| `aliases.parquet` | 179 × 13 | 项目别名：`project_id, seq, alias, alias_type, risk_curated, source, note, title_hits, title_hits_other, body_hits_filtered, risk_data, risk_final, alias_shared_by_projects` |
| `peer_cases.parquet` | 98 × 20 | 同期同类名单事件/条目：`list_id, list_name, list_level, list_type, organizer, list_date, recognition_source, source_title, source_date, reported_total, record_type, item_name, unit, category_in_list, recognition, note, peer_id, is_anchor_applicant, generated_at, script_version` |
| `retrieval_log_v2.parquet` | 4,059 × 30 | 项目检索命中明细（主口径）：`candidate_id, publication_id, project_id, seq, match_type, matched_term, alias_type, field, snippet, char_start, char_end, recall_batch, batch_id, cooccur_ok, media_id, official_name, publish_date, title, thematic_group, has_plan_marker, has_sign_marker, has_neg_marker, dup_cluster, cluster_size, anchor_jaccard, created_at, alias_risk, is_anchor_self, in_main_caliber, caliber_batch_id` |
| `near_dup_clusters.parquet` | 6,716 × 5 | 筛选语料近重复聚类：`publication_id, dup_cluster, cluster_size, anchor_jaccard, n_5gram` |
| `receiver_org_map.parquet` | 50 × 17 | 接收方名称→机构映射：`receiver_org_name_raw, matched_official_name, media_id, score, method, needs_review, approximation, reason, fuzz_best_candidate, n_events_in_ledger, n_events_excluded, province, city, level, coverage_flag, in_library, is_eligible_2024h1` |

**4.1.1 `events.parquet` 关键列**（54 列中）
`event_id`（`<project>-<publication>-E<n>` 或 `-R<shard><n>`），`publication_id`，`project_id`，`event_type`（13 类），`event_subtype`，`status`（5 态），`subject_role`（`applicant_self` / `provider` / `adopter` / `third_party` / `unclear`），`receiver_org_name`，`receiver_media_id`（源文件为空），`receiver_media_id_resolved`（解析后），`receiver_granularity`（`named` / `collective` / `unknown`），`provider_org_name`，`direction`，`adoption_mode`（多值：`full_system` / `module` / `content_cooperation` / `training` / `consulting` / `none`），`evidence_tier`（`self_rnd_verbatim` / `joint_rnd` / `claim_only` / null），`event_date`, `date_source`, `date_range`, `evidence_quote`（≤120 字逐字连续）, `quote_char_start`, `quote_char_end`（半开区间，满足 `body_text[start:end]==quote`）, `fact_key`, `fact_group_key`, `dup_group_id`, `confidence`, `notes`, `event_month`, `publish_date`, `reception_class`, `is_adoption_type`, `is_innovation_type`, `in_ledger`, `receiver_pair_class`（`self` / `same_group` / `external` / `unresolved` / 无名），`receiver_match_method`, `receiver_match_score`, `receiver_is_self_pair` 等。

### 4.2 `staged/panel/`（统一时间模块，10 张表）

| 文件 | 行 × 列 | 说明 |
|---|---|---|
| `calendar.parquet` | 49 × ? | 34 个月 + 12 个季度（11 完整 + 2026Q4 截尾）+ 各年 1—10 月窗口与 30/90/180/365 天项目时钟定义 |
| `publisher_month.parquet` | 6,766 × ? | 媒体 × 月 刊发计数（在库媒体；无稿月为观测 0） |
| `coverage_curve.parquet` | 34 × 21 | 逐月覆盖：`month_id, n_docs, n_media_with_doc, n_media_in_library, n_filtered, n_filtered_abc, n_filtered_w, n_media_with_filtered, …, share_media_with_doc, is_coverage_trough, quarter_id` |
| `event_time.parquet` | 40 × ? | 事件时间边界与 30/90/180/365 天、6/12 月窗口（相对 D0=2024-09-02） |
| `project_clock.parquet` | 60 × ? | 60 个项目各自的项目时钟（D0 相对日期、窗口起止、截尾状态） |
| `network_period.parquet` | 19 × ? | 网络期：11 个季度 + 6 个月等长窗口定义 |
| `media_map.parquet` | 199 × 27 | 媒体池总表（层级/形态/区域/在库/覆盖/资格）：`media_id, official_name, media_type, level, level_status, region, province, city, supervisor, press_no, inclusion_reason, in_media_pool, in_library, coverage_flag, n_docs_total, n_docs_2024h1, n_docs_2024full, n_months_with_doc, first_doc_date, last_doc_date, n_projects_applicant, projects_as_applicant, is_eligible_2024h1, is_eligible_2024full, calendar_version, generated_at, n_rows` |
| `reform_subject_map.parquet` | 93 × ? | 改革主体（申报单位/集团/项目主体）→ 媒体映射（刊发机构与改革主体严格分开） |
| `org_function_period.parquet` | 3,480 × 24 | 58 个改革主体 × 5 功能 × 12 季（F5 预计算面板，`evidence_layer_status=null` 表示未做证据层实测） |
| `eligible_org_panel.parquet` | 2,124 × 23 | 177 家媒体 × 12 季固定面板；`in_main_analysis=true` 共 1,947 行（177 × 11 完整季）；含 `baseline_output_quartile`（2024H1 发稿量四分位）与 `is_eligible_2024h1` |
| `panel_manifest.json` | — | 10 表行数与 SHA-256 清单 |

### 4.3 `extract/`（语义抽取池与分片）
- `p2_pool.parquet`（614 × 21）：抽取池全量，含 `body_excerpt`（前 9,000 字）、`truncated`、`projects`、`in_r2`、`match_types`、`alias_types`、`cooccur`、`has_adoption_language`、`dup_group_id`。字段：`publication_id, shard, media_id, official_name, title, publish_date, body_len, body_excerpt, truncated, projects, n_projects, applicant_units, in_r2, match_types, alias_types, cooccur, has_adoption_language, dup_group_id, cluster_size, content_kind, text_kind`。
- `p2_shard1—6.parquet`（101/102/102/102/102/103 行）：6 个编码分片。
- `events_shard1—6.jsonl`（37/31/25/15/23/31 条 = 162）与 `doc_level_shard1—6.jsonl`（614 行）：原始编码产出（JSONL，一事件一行）。
- `summary_shard1—6.json`：每分片汇总（`n_docs_read, n_events, by_event_type, by_status, citation_hit_rate, runtime_minutes, self_check` 等）。
- `fix_report_shard1—6.md`：v1.2 补正说明（`adoption_mode` 补齐、`fact_key` 规范化、引文收缩）。
- `pilot_pool.parquet` / `pilot_shards.parquet` / `pilot_projects.csv`：P1 小试 6 项目 63 篇；`pilot_v1/` 存 P1 原始产出与复核。
- `EXTRACTION_SPEC_v1.md`、`v1.1`、`v1.2`：事件抽取规范三个版本（13 类事件类型、17 条硬规则、21 字段）。
- `p1_project_ranking.csv` / `p1_project_tiers.json`：60 项项目可观测性分层与排名。

### 4.4 `f1/`（知识项编码与聚合）
- `f1_items_agg.parquet`（230 × 18）：知识项总表：`item_id, publication_id, project_id, item_class, item_subtype, statement, evidence_quote, quote_char_start, quote_char_end, specificity, transferability, notes, doc_relevance, publish_date, doc_chars_read, doc_chars_full, doc_truncated, has_howto_doc`。
- `kitems_shard1—3.jsonl`（91/59/80 条 = 230）与 `doc_summary_shard1—3.jsonl`（54×3=162 行）：分片编码产出。
- `f1_by_project.csv`（26 × 18）：项目级密度与均值；`f1_effects.json`：H1 效应（项目等权 bootstrap 1,000 次，seed 20261124）；`effects.md`、`findings.md`、`minimal.json`、`f1_pool_meta.json`、`f1_shard1—3.parquet`、`KNOWLEDGE_ITEM_SPEC_v1.md`。

### 4.5 `f2/`—`f5/`
- `f2/`：`events_v2_summary.json`（F2 描述性汇总：`n_pairs=6`、`n_pair_months=156`、`observable_share=0.8333`、`main_outcome=null`）、`events_by_month.csv`、`receiver_mapping_report.md`、`findings.md`、`minimal.json`。
- `f3/`：`paths.json`（30 条采用类事件的三类路径计数与项目级明细）、`case_pairs.md`、`findings.md`、`minimal.json`、`build_paths.py`。
- `f4/`：`edges_clean.parquet`（6 × 23，可验证供给边）、`control_group_map.csv`（10 行，供方→控制集团）、`edge_precision_judge.csv`（100 行 R1 判读）、`edge_precision_r2_judge.csv`（61 行）、`edge_precision_r3_judge.csv`（7 行）、`edge_precision_report.md`、`f4_verdict.md`、`f4_observability.md`、`network_summary.json`、`provider_lexicon.json`、`provider_edges_rules.parquet`、`provider_edges_r2.parquet`、`findings.md`、`minimal.json` 及抽样上下文文件。
- `f5/`：`org_quarter_function_rules.parquet`（10,620 × 20，规则层）、`org_function_period_v2.parquet`（10,620 × 23，面板 v2）、`panel_v2_summary.json`、`rule_precision_judge.csv`（100 行判读）、`rule_precision_report.md`、`f5_reading_pack.parquet`（226 篇 300 篇判读包）、`f5_reading_index.json`、`function_lexicon.json`、`rule_layer_summary.json`、`findings.md`、`minimal.json`。

### 4.6 `audit/` 与 `validate/`
- `audit/`：`ingest_report.json`、`manifest_staged.json`、`capability_check.md` / `capability_check_v2.md`（能力七问）、`capability_stats.json`、`retrieval_stats.json`、`retrieval_lexicon.json`、`alias_conflicts.md`、`alias_precision_report.md` + `alias_precision_judged.csv`（50 行判读）、`alias_precision_sample.csv`、`recall_sample.csv`、`recall_judgment.csv`、`registry_report.json`、`peer_cases.md`。
- `validate/`：`claim_ledger.csv`（**63 条 claim × 18 列**，正文数字唯一来源）、`claim_ledger_check.md`、`contract_report.md/json`（C1—C8 契约）、`g3_reconcile_v4.md/json`（全文数字对账，entries 336、match 193、mismatch 0）、`g2_ledger_report.md`、`five_minimal_analyses.md`、`c2_fix_plan.md`、`recite_failures.csv`、以及构建与对账脚本。
- `config/`：`analysis_plan.yaml`（分析计划 v3，冻结，SHA-256 `7d0b2926…`）、`frozen/`（冻结清单、哈希、v2 版计划）。

`claim_ledger.csv` 18 列：`claim_id, finding_id, claim_text, analysis_unit, sample_n, denominator, time_scale, window, panel_version, coverage_rule, estimate, ci, model_spec_id, table_path, figure_path, evidence_ids, source_scope, status`。`status` 取值：`confirmed`（34）、`exploratory`（11）、`limited`（18）、`pending_source`（0）。

---

## 5. 论文材料（`data/paper/`）

`论文全文_v3.md`（62.7 KB）、`论文全文_v3.docx`（72.3 KB）、`分稿/00_摘要.md` … `05_结论.md`、`图表设计方案.md`（50.2 KB，五组图 × 12 字段）、`研究样本表.csv`（13 行 × 5 列：变量/取值/观测单位/规模/口径说明）、`图表/`（fig1—fig5 的 pdf、png、`figN_data.csv` 与 README）、`style_check.json`、`build_report.json`、`less_ai_tone_detect.json`。