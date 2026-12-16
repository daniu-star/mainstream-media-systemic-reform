# 全库正文（Release `v1.0-fulltext`）

本目录不存放正文文件；全库 **2,220,249 篇新闻正文**（`articles_full.parquet`，2.4 GiB）与两份原始数据库转储、精简索引以 GitHub Release 分卷资产的形式提供。

## 为什么放在 Release

- 任务约束要求公开仓库小于 1 GB。实测：`body_text` 在 ZSTD 压缩的 parquet 中约 2.4 GiB；对 100k 行正文样本做极限压缩，zstd -19 得 26%、xz -9e 得 23.4%（5 分钟），外推全库仍需 ≈1.6 GB，**无损压进 1 GB 不可行**。
- 仓库本体（260.9 MiB）完整包含：全库索引 2,220,249 条、主题筛选 6,716 篇全文、全部研究派生表、代码、论文与文档；只有"全库 222 万篇正文"与"数据库转储"走 Release。

## Release 资产

Release 标签：**`v1.0-fulltext`**（https://github.com/daniu-star/mainstream-media-systemic-reform/releases/tag/v1.0-fulltext）

| 资产 | 原始大小 | 分卷 | SHA-256（还原后整文件） |
|---|---|---|---|
| `articles_full.parquet` | 2,543,965,417 B | 3 卷（850,000,000 × 2 + 843,965,417） | `5e60c3a04ef03b9ed4956262556203bb7d67b8b26e880d0b518ecd2489d5ddea` |
| `raw_index.jsonl.gz` | 95,524,976 B | 1 个文件 | `7de0b61de0612d7001d4b0753b97d143ab3e6108593fc409c01e2edc5e9af29f` |
| `media_crawl_research_2026-11-22.dump` | 3,102,724,893 B | 2 卷（1,800,000,000 × 2） | `1655a2ee08f89e28c32ffd1ac8d4a4e998cafdeab792859298e55df0c6dc6982` |
| `media_crawl_2026-11-22.dump` | 3,524,423,864 B | 2 卷（1,800,000,000 + 1,724,423,864） | `63f73e16469e04b7e0340b746a2f1cc260f3696b747a802f37d10139b8c9bddf` |

分卷规则：按整字节顺序切分（`articles_full.parquet` 每卷 850,000,000 B，两个 `.dump` 每卷 1,800,000,000 B，均低于 GitHub 单资产 2 GiB 上限），文件名后缀 `part0000`、`part0001`……；还原即按序拼接，无需解压工具。

## 下载与还原

```bash
# 1) 下载全库正文分卷（约 2.4 GiB）
gh release download v1.0-fulltext \
  --repo daniu-star/mainstream-media-systemic-reform \
  --pattern 'articles_full.parquet.part*' --dir release_parts

# 2) 拼接 + 校验 SHA-256 + 校验 2,220,249 行
python tools/restore_fulltext.py --parts-dir release_parts --out articles_full.parquet
```

其他资产（如需要数据库转储）：

```bash
gh release download v1.0-fulltext --repo daniu-star/mainstream-media-systemic-reform \
  --pattern 'media_crawl_2026-11-22.dump.part*' --dir release_parts
python tools/restore_fulltext.py --asset media_crawl_2026-11-22.dump \
  --parts-dir release_parts --out media_crawl_2026-11-22.dump
```

`restore_fulltext.py` 只依赖 Python 标准库；还原后自动核对字节数、SHA-256 与行数（需 `pyarrow` 才校验行数）。

## 文件说明

- `articles_full.parquet`：2,220,249 行 × 28 列，含 `body_text`、`content_sha256`、`publish_date`、`title`、`canonical_url` 等；字段见 [`docs/DATA_DICTIONARY.md`](../../docs/DATA_DICTIONARY.md) §3.1。
- `raw_index.jsonl.gz`：2,103,982 条精简索引（id、media、日期、标题、url），为交付时的历史导出批次，供对照。
- `media_crawl_research_2026-11-22.dump`：研究库（`publication`、`media`、`topic_label` 等）的 `pg_dump -Fc` 备份。
- `media_crawl_2026-11-22.dump`：采集系统库（含 `crawl_task` 等 25 张表）的 `pg_dump -Fc` 备份。
- 两个 dump 用 `pg_restore -d <db> <file>` 还原；如需逐表复现清洗与统计流程可使用它们，日常分析直接读 parquet 即可。

## 完整性

还原后请与 `metadata/verification.json: release_artifacts` 及上表 SHA-256 比对。若任一校验失败，请重新下载对应分卷；分卷大小见 Release 页资产列表。
