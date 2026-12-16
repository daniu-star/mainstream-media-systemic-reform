# data/ 目录说明

| 子目录 | 内容 | 大小 |
|---|---|---|
| `raw/` | 全库索引（2,220,249 条，含 `全库索引.csv.xz` 与 `全库索引.parquet`）、199 家媒体元数据、全库统计、抓取任务状态、主题规则 v6、词库、分层样本、导出脚本 | 115.2 MiB |
| `filtered/` | 主题筛选正文 6,716 篇（`筛选数据.csv` 25 列含全文、`筛选数据.parquet` 26 列、`筛选数据_精简.csv` 无长正文）、全库精确同文组 `去重组/duplicate_groups.csv` | 129.8 MiB |
| `fulltext/` | 全库 222 万篇正文（`articles_full.parquet`，2.4 GiB）的 Release 获取与还原说明；正文本体不随 git 仓库分发 | — |
| `research/` | 研究派生表：`staged/`（事件、文档级、事实、项目、别名、检索日志、面板）、`extract/`、`f1/`、`f2/`—`f5/`、`audit/`、`validate/`、`config/` | 13.8 MiB |
| `paper/` | 论文全文 v3（md/docx）、分稿、图表、图表设计方案、研究样本表、风格自检 | 1.2 MiB |

字段说明见 [`../docs/DATA_DICTIONARY.md`](../docs/DATA_DICTIONARY.md)，编码口径见 [`../docs/CODEBOOK.md`](../docs/CODEBOOK.md)。

快速提示：
- 需要"带正文的清洗后数据"→ `data/filtered/筛选数据.parquet`（6,716 行，含 `body_text`）；
- 需要"全库 222 万条索引"→ `data/raw/全库索引.parquet`；
- 需要"全库 222 万篇正文"→ Release `v1.0-fulltext`（见 `data/fulltext/README.md`）；
- 需要"研究用的共享表"→ `data/research/staged/`。
