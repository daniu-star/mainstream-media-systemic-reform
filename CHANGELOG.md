# 更新记录

## v1.0 — 2026-12-16

首次公开。

- 新增全库索引 2,220,249 条（`全库索引.csv.xz` 与 `全库索引.parquet`）与 199 家媒体池元数据；
- 新增主题筛选正文 6,716 篇 × 25 列（`筛选数据.csv` / `筛选数据.parquet`）、精简版与全库精确同文组；
- 新增研究派生表：事件 162、事实 134、文档级相关度 614、知识项 230、项目 60、别名 179、检索日志 4,059、机构季度面板 2,124 格、F1—F5 输出与审计/校验材料；
- 新增论文 v3 全文（md/docx）、分稿、五组图设计规格与图表数据；
- 新增数据字典、编码手册、可得性声明、伦理与权利、复现说明、已知缺陷与核验报告；
- 新增 `tools/verify_repo.py`、`tools/restore_fulltext.py` 与 `metadata/` 清单（363 文件、逐文件 SHA-256）；
- Release `v1.0-fulltext`：全库 222 万篇正文（`articles_full.parquet`，11 个分卷，每卷 250 MB）与精简索引 `raw_index.jsonl.gz`。
- 两份 PostgreSQL 数据库转储（共 6.2 GiB）属内部备份，按数据最小化原则不随包发布，理由见 `docs/DATA_AVAILABILITY.md` 第 4 节。

**公开前修正**：
- `全库统计_按媒体.csv` 表头列序错位（原表头第 7 列为「站点」，实际为篇数）→ 发布修正表头版，原样存 `data/raw/_as_delivered/`；
- `抓取任务状态.csv` 合计 3,500,317 与原始 README 3,502,433 的差异在 `docs/KNOWN_LIMITATIONS.md` 披露，未改动原始数字；
- 研究代码中本地数据库 DSN 与本地模型代理地址改为环境变量占位（`MEDIA_CRAWL_DSN`、`ANTHROPIC_BASE_URL`、`ANTHROPIC_API_KEY`），仓库不含任何密钥。

## v1.0 发布说明 — 2026-12-17

- Release `v1.0-fulltext` 已由草稿转为公开发布，共 12 个资产：`articles_full.parquet` 11 个分卷（10 × 250,000,000 B + 43,965,417 B）与 `raw_index.jsonl.gz`；逐资产 SHA-256 与 GitHub 侧 `digest` 一致。
- 端到端还原核验：本地按序拼接 11 卷得 2,543,965,417 B，SHA-256 `5e60c3a04ef03b9ed4956262556203bb7d67b8b26e880d0b518ecd2489d5ddea`，Parquet 行数 2,220,249，与源文件完全一致。
- 仓库克隆核验：`git clone` 后运行 `tools/verify_repo.py`，382/382 个文件按 `metadata/manifest.json` 校验通过（字节数、SHA-256、Parquet 行数），克隆总体积约 451 MiB（含 `.git`），低于 1 GB 约束。
- 行尾字节修正：`.gitattributes` 由 `* text=auto eol=lf` 改为 `* -text` 并以 `git add --renormalize` 重写索引，使检出字节与源交付件（如 `筛选数据.csv` 的 SHA-256 `fe3f143a…`）完全一致。
