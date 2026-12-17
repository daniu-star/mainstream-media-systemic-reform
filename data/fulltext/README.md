# 全库正文（Release `v1.0-fulltext`）

本目录不存放正文文件；全库 **2,220,249 篇新闻正文**（`articles_full.parquet`，2.4 GiB）与精简索引 `raw_index.jsonl.gz` 以 GitHub Release 分卷资产的形式提供。

## 为什么放在 Release

- 任务约束要求公开仓库小于 1 GB。实测：`body_text` 在 ZSTD 压缩的 parquet 中约 2.4 GiB；对 10 万行正文样本做极限压缩，zstd -19 得 26%、xz -9e 得 23.4%（5 分钟），外推全库仍需约 1.6 GB，**无损压进 1 GB 不可行**。
- 仓库本体（约 260.9 MiB）完整包含：全库索引 2,220,249 条、主题筛选 6,716 篇全文、全部研究派生表、代码、论文与文档；只有"全库 222 万篇正文"与"精简索引"走 Release。

## Release 资产

Release 标签：**`v1.0-fulltext`**（https://github.com/daniu-star/mainstream-media-systemic-reform/releases/tag/v1.0-fulltext）

| 资产 | 原始大小 | 分卷 | SHA-256（还原后整文件） |
|---|---|---|---|
| `articles_full.parquet` | 2,543,965,417 B | 11 卷（10 × 250,000,000 B + 43,965,417 B） | `5e60c3a04ef03b9ed4956262556203bb7d67b8b26e880d0b518ecd2489d5ddea` |
| `raw_index.jsonl.gz` | 95,524,976 B | 1 个文件 | `7de0b61de0612d7001d4b0753b97d143ab3e6108593fc409c01e2edc5e9af29f` |

分卷规则：按整字节顺序切分（每卷 250,000,000 B），文件名后缀 `part0000`、`part0001`……`part0010`；还原即按序拼接，无需解压工具。逐卷哈希见 `metadata/release_manifest.json`。

## 下载与还原

```bash
# 1) 下载全库正文分卷（约 2.4 GiB）
gh release download v1.0-fulltext \
  --repo daniu-star/mainstream-media-systemic-reform \
  --pattern 'articles_full.parquet.part*' --dir release_parts

# 2) 拼接 + 校验 SHA-256 + 校验 2,220,249 行
python tools/restore_fulltext.py --parts-dir release_parts --out articles_full.parquet

# 3) 只校验、不写文件
python tools/restore_fulltext.py --verify-only articles_full.parquet

# 4) 精简索引（单文件）
gh release download v1.0-fulltext --repo daniu-star/mainstream-media-systemic-reform \
  --pattern 'raw_index.jsonl.gz' --dir release_parts
python tools/restore_fulltext.py --asset raw_index.jsonl.gz --parts-dir release_parts
```

## 文件说明

- `articles_full.parquet`：2,220,249 行 × 28 列，字段见 `docs/DATA_DICTIONARY.md` 第 3.1 节；`publication_id` 唯一，日期范围 2024-01-01 至 2026-10-31，与仓库内 `data/raw/全库索引.csv.xz` 的 ID 集合完全一致（两向差 0，已核验）。
- `raw_index.jsonl.gz`：每行一条精简索引（`publication_id, media_id, media_name, date, title, url`），2,103,982 条历史导出。

## 未包含的资产

两份 PostgreSQL 数据库转储（`media_crawl_2026-11-22.dump` 3.3 GiB、`media_crawl_research_2026-11-22.dump` 2.9 GiB）属内部备份，含运维配置与逐条任务日志，未随公开包发布；研究所需的全部表已以 CSV/Parquet 公开。若确需转储，请联系作者。
