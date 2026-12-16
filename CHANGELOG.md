# 更新记录

## v1.0 — 2026-12-16

首次公开。

- 新增全库索引 2,220,249 条（`全库索引.csv.xz` 与 `全库索引.parquet`）与 199 家媒体池元数据；
- 新增主题筛选正文 6,716 篇 × 25 列（`筛选数据.csv` / `筛选数据.parquet`）、精简版与全库精确同文组；
- 新增研究派生表：事件 162、事实 134、文档级相关度 614、知识项 230、项目 60、别名 179、检索日志 4,059、机构季度面板 2,124 格、F1—F5 输出与审计/校验材料；
- 新增论文 v3 全文（md/docx）、分稿、五组图设计规格与图表数据；
- 新增数据字典、编码手册、可得性声明、伦理与权利、复现说明、已知缺陷与核验报告；
- 新增 `tools/verify_repo.py`、`tools/restore_fulltext.py` 与 `metadata/` 清单（363 文件、逐文件 SHA-256）；
- Release `v1.0-fulltext`：全库 222 万篇正文（`articles_full.parquet` 分卷）、`raw_index.jsonl.gz` 与两份数据库转储。

**公开前修正**：
- `全库统计_按媒体.csv` 表头列序错位（原表头第 7 列为「站点」，实际为篇数）→ 发布修正表头版，原样存 `data/raw/_as_delivered/`；
- `抓取任务状态.csv` 合计 3,500,317 与原始 README 3,502,433 的差异在 `docs/KNOWN_LIMITATIONS.md` 披露，未改动原始数字；
- 研究代码中本地数据库 DSN 与本地模型代理地址改为环境变量占位（`MEDIA_CRAWL_DSN`、`ANTHROPIC_BASE_URL`、`ANTHROPIC_API_KEY`），仓库不含任何密钥。
