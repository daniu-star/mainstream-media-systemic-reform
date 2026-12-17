# 数据可得性声明

## 1. 数据范围

本研究的数据覆盖 2024-01-01 至 2026-10-31（34 个月）199 家媒体池的 2,220,249 条公开刊发记录，其中 177 家媒体在库有稿。语料由三部分构成：

1. **全库索引**（2,220,249 条，6/7 列，不含正文）；
2. **全库正文**（`articles_full.parquet`，2,220,249 条 × 28 列，含 `body_text`）；
3. **主题筛选正文**（6,716 条 × 25 列，含 `body_text`）与据此衍生的研究表、编码、面板、账本、论文与图表。

## 2. 可获得性一览

| 对象 | 位置 | 大小 | 说明 |
|---|---|---|---|
| 全库索引 `全库索引.csv.xz` / `全库索引.parquet` | 仓库 `data/raw/` | 40.3 / 74.5 MiB | 2,220,249 条，不含正文 |
| 媒体池与统计（199 家、逐月、任务状态） | 仓库 `data/raw/` | < 60 KB | 含修正表头版与原始版 |
| 主题筛选正文 6,716 篇（CSV / Parquet / 精简版） | 仓库 `data/filtered/` | 92.6 / 20.5 / 4.2 MiB | 含 `body_text`、哈希、分层与元数据 |
| 精确同文组 | 仓库 `data/filtered/去重组/` | 12.9 MiB | 全库 92,752 组 |
| 研究派生表（事件、事实、知识项、项目、别名、检索日志、面板、F1—F5、审计、校验、配置） | 仓库 `data/research/` | 13.8 MiB | 242 个文件 |
| 论文、分稿、图表、图表设计方案 | 仓库 `data/paper/` | 1.2 MiB | v3 工作稿 |
| 代码与测试 | 仓库 `code/` | 0.8 MiB | 研究代码 + 151 项 pytest |
| 文档与清单元数据 | 仓库 `docs/`、`metadata/`、`tools/` | < 0.2 MiB | 数据字典、编码手册、核验、清单 |
| **全库 222 万篇正文** `articles_full.parquet` | **Release `v1.0-fulltext`**（11 分卷，每卷 250 MB） | 2.4 GiB | SHA-256 `5e60c3a0…9d5ddea`；还原见 `tools/restore_fulltext.py` |
| 精简索引 `raw_index.jsonl.gz` | **Release `v1.0-fulltext`** | 91 MiB | 2,103,982 条历史导出 |

> 两份 PostgreSQL 数据库转储（`media_crawl_2026-11-22.dump`、`media_crawl_research_2026-11-22.dump`，共 6.2 GiB）属内部备份，未随公开包发布；研究所需的全部表已以 CSV/Parquet 形式公开，理由见第 4 节。

**仓库工作树**：382 个文件、约 260.9 MiB（逐文件大小见 `metadata/manifest.json`）；克隆后含 `.git` 历史仍小于 1 GB。

## 3. 为什么全库正文放在 Release

- 任务要求仓库小于 1 GB。全库正文 2.4 GiB（ZSTD parquet，`body_text` 列占约 95%）；对 10 万行正文样本实测：zstd -19 压缩至 26%、xz -9e 压缩至 23.4%（耗时 5 分钟），外推全库最优约 1.6 GB——**无损压缩无法满足 1 GB**。
- 采用"仓库放索引 + 筛选全文 + 全部研究表，Release 放全库正文分卷"的方案，既保留全部原始数据、又不损失任何记录：全库 2,220,249 行在仓库里有完整索引（ID、日期、媒体、标题、路径、形态），正文通过 Release 一键还原并校验 SHA-256 与行数。
- 若只需要"清洗后的研究数据"：`data/filtered/` 已含 6,716 篇完整正文，无需下载 Release。

## 4. 未公开的内容及理由

| 对象 | 未公开理由 |
|---|---|
| 采集系统源码（`src/`、`scripts/` 的爬虫与调度部分） | 含代理、Cookie、站点适配等运行配置；公开会带来滥用风险与凭据泄露风险。主题筛选与交付脚本（`data/raw/pipeline/`）已公开。 |
| 采集任务调度与失败明细（逐条） | 仅公开聚合状态（`抓取任务状态.csv`）；逐条任务含内部 URL 与运行日志。 |
| 数据库凭据、Cookie、API Key、`.env` | 属敏感信息，按数据公开原则不发布；代码中已改为环境变量占位。 |
| 模型调用缓存与 Agent 运行日志（含本机路径） | 非研究证据；编码结果、引文与复核记录已完整公开，可逐条回原核验。 |
| 原始 HTML 快照与视频/音频媒体文件 | 采集时未作为研究数据保留（仅解析后的文本与元数据）。 |
| 两份 PostgreSQL 数据库转储（6.2 GiB） | 属采集系统与内部研究库的运维备份，含代理配置、逐条任务日志等运行信息；研究所需的 `publication`、`media`、`topic_label` 等表已全部以 CSV/Parquet 完整公开，按数据最小化原则不发布转储文件。 |

## 5. 使用与再分发

- 元数据、统计、派生表与论文：CC BY 4.0（`DATA_LICENSE.md`）；
- 新闻正文与标题：权利归原出版单位，仅学术研究与教学使用，**不得再分发**；
- 代码：MIT；
- 引用请用 `CITATION.cff` 并注明版本 v1.0 与 Release 标签 `v1.0-fulltext`。

## 6. 持久化与版本

- 仓库与 Release 由 GitHub 托管；仓库内 `metadata/manifest.json` + `SHA256SUMS` 提供文件级校验，Release 分卷的逐卷与整文件 SHA-256 见 `metadata/release_manifest.json`。
- 数据版本以 `CHANGELOG.md` 为准；有任何删改（含权利人请求）都会记录在该文件中并更新 `metadata/` 哈希。
- 仓库没有启用 LFS，全部 git 跟踪文件均在普通提交内（<1 GB 约束）。

## 7. 联系

问题、勘误与权利请求：GitHub Issues（https://github.com/daniu-star/mainstream-media-systemic-reform/issues）。
