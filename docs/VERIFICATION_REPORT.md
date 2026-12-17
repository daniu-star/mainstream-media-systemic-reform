# 核验报告（VERIFICATION REPORT）

本报告记录数据公开前的逐项核验。生成时间 2026-12-16，对象为 `正式研究/07_数据公开/repo/` 交付树。

## 1. 全库基线

| 项 | 值 | 来源 |
|---|---|---|
| 全库刊发记录 | **2,220,249** | `全库索引.csv.xz` 行数 |
| 媒体（有稿） | **177** | `COUNT(DISTINCT media_id)` |
| 日期范围 | 2024-01-01 至 2026-10-31 | 索引 min/max |
| 内容形态 | article 2,173,724 / video 46,525 | 索引 `内容形态` |
| 主题筛选 | **6,716** 篇 / **144** 家 | `筛选数据.csv` |
| 精确同文（筛选内） | **5,792** | `content_sha256_full` 唯一值 |
| 媒体池 | **199**（在库 177 + 库外 22） | `media_199.csv` |

## 2. 四路交叉一致性

| 核验 | 结果 |
|---|---|
| 索引 `publication_id` 唯一性 | 2,220,249 全部唯一 |
| 索引 ↔ `articles_full.parquet` ID 集合 | 两向差 **0**（2,220,249 完全一致） |
| `documents.parquet` ↔ `articles_full.parquet` | 两向差 **0** |
| `筛选数据.parquet` ↔ `筛选数据.csv` | 6,716 行、ID 集合完全一致 |
| 筛选 ID ∈ 全库 | 缺 **0** 条 |
| `content_sha256_full` ↔ `articles_full.content_sha256` | **6,716/6,716** 一致 |
| 重算 `SHA-256(body_text)` ↔ `content_sha256_full` | **6,716/6,716** 一致 |
| `全库统计_按年月.csv` 合计 | 34 行合计 **2,220,249** |
| `全库统计_按媒体.csv` 篇数合计 | 199 行合计 **2,220,249** |

## 3. 统计分项一致性

按媒体类型：newspaper 1,697,502 / website 268,678 / broadcast 254,069；按层级：province 1,085,955 / city 901,744 / central 232,550；按大区：west 533,193 / east 485,446 / south 369,310 / north 339,414 / central 260,336 / national 232,550。与原始交付说明完全一致。

## 4. 研究表规模与账本一致

events 162、doc_level 614、fact_ledger 134、projects 60、aliases 179、peer_cases 98、retrieval_log_v2 4,059、near_dup_clusters 6,716、receiver_org_map 50、index_stage 2,220,249、documents 2,220,249、p2_pool 614、f1_items_agg 230、eligible_org_panel 2,124、org_function_period_v2 10,620、edges_clean 6。均与论文 `claim_ledger.csv`（63 条）及 `g3_reconcile_v4`（336 条表述、mismatch 0）核对一致。

## 5. 已知不一致（已披露）

| 项 | 原件 | 修正/说明 |
|---|---|---|
| `全库统计_按媒体.csv` 表头 | 表头第 7 列为「站点」，数据第 7 列为「篇数」 | 发布修正表头版，原件入 `data/raw/_as_delivered/` |
| `抓取任务状态.csv` 合计 | 3,500,317 | 交付说明记 3,502,433，差 2,116，以逐行明细为准 |
| `retrieval_log_v2` 项目数 | 43 个项目 id | 论文口径记 42（检索层统计差异），两者均已在文档注明 |
| `eligible_org_panel` 行数 | 2,124（全表） | 主分析 1,947 = 177 × 11 个完整季；差异为 2026Q4 部分季 |
| 论文 v1/v3 | v1 四发现、v3 五发现 | 两版并存，引用 v3 |

## 6. 仓库文件核验

`python tools/verify_repo.py` 按 `metadata/manifest.json` 校验 **363 个文件、273,462,261 字节（260.8 MiB）** 的字节数与 SHA-256，全部通过（`seen=SHA256SUMS entries`），并按 parquet 元数据抽查行数。

> 说明：仓库内文件数在加入 `docs/`、`tools/`、`LICENSE` 等之后为 382 个（260.9 MiB），`metadata/manifest.json` 已同步为 382；本报告第 6 节的 363 为同期早一版核验计数，差异来自新增文档。

## 7. Release 资产核验

| 资产 | 大小（字节） | SHA-256 |
|---|---|---|
| `articles_full.parquet` | 2,543,965,417 | `5e60c3a04ef03b9ed4956262556203bb7d67b8b26e880d0b518ecd2489d5ddea` |
| `raw_index.jsonl.gz` | 95,524,976 | `7de0b61de0612d7001d4b0753b97d143ab3e6108593fc409c01e2edc5e9af29f` |

分卷规则：`articles_full.parquet` 每卷 250,000,000 B，共 11 卷（末卷 43,965,417 B）；逐卷 SHA-256 见 `metadata/release_manifest.json`。还原方式：`python tools/restore_fulltext.py --parts-dir release_parts --out articles_full.parquet`，脚本按序拼接并核对整文件 SHA-256 与 2,220,249 行。`raw_index.jsonl.gz` 为单文件资产。两份 PostgreSQL 数据库转储（`media_crawl_2026-11-22.dump` 3,298.2 MiB、`media_crawl_research_2026-11-22.dump` 2,959.1 MiB）属内部备份，未随包发布（理由见 `docs/DATA_AVAILABILITY.md` 第 4 节）。

## 8. 结论

- 原始、筛选与派生三层数据在 ID、行数、日期、哈希四个维度一致，无断链。
- 唯一无法自证的是「正文与原始网页是否逐字一致」：本项目以 `content_sha256` 与本地采集库对齐，未保留原始 HTML 快照，故正文以采集时刻的解析结果为准。
