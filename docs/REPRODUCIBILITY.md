# 复现指南（REPRODUCIBILITY）

本仓库提供从原始索引到论文结论的全部数据与校验方式。复现分三层：核验（校验现有数据）、分析（从研究表复算论文数字）、重建（从原始正文重跑抽取）。

## 1. 环境

- Python 3.12（已在 3.12.11 上验证）
- 依赖：`pandas`, `pyarrow`, `duckdb`, `polars`, `numpy`, `scipy`, `statsmodels`, `lifelines`, `networkx`, `rapidfuzz`, `matplotlib`
- 无需数据库；`articles_full.parquet` 与各 CSV 可直接读取

```bash
python -m venv .venv && . .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install pandas pyarrow duckdb polars numpy scipy statsmodels lifelines networkx rapidfuzz matplotlib
```

## 2. 数据放置

| 仓库内路径 | 来源 | 说明 |
|---|---|---|
| `data/raw/全库索引.csv.xz` / `.parquet` | 交付原件 | 全库 2,220,249 条索引 |
| `data/filtered/筛选数据.csv` / `.parquet` | 交付原件 | 主题筛选 6,716 篇（含正文） |
| `data/research/*` | 研究派生 | 事件、知识项、面板、F2—F5、账本 |
| `data/paper/研究样本表.csv` 等 | 论文配套 | 表 1 数据与图表设计 |
| Release `articles_full.parquet` | Release `v1.0-fulltext` | 全库正文（还原见 `data/fulltext/README.md`） |

## 3. 复算步骤

| 步骤 | 复算什么 | 输入 | 做法 |
|---|---|---|---|
| 1 | 全库基线（2,220,249 / 6,716 / 5,792 / 144） | 索引 + 筛选 CSV | 计数与去重 |
| 2 | 索引与正文一致性 | 索引 + `articles_full` | 两向 ID 集合差 |
| 3 | 正文哈希一致性 | 筛选 CSV + `articles_full` | 重算 SHA-256(body) 与 `content_sha256` 比对 |
| 4 | 事件与事实账本 | `events.parquet` | 计数 162 / 134；引证偏移复算 |
| 5 | 知识项与项目差 | `f1_items_agg.parquet` | 230 条、96/134、密度与配对差（bootstrap） |
| 6 | 覆盖曲线 | `panel/coverage_curve.parquet` | 98 → 56 → 138 |
| 7 | F2 事件构成 | `f2/events_v2_summary.json` + `events.parquet` | 98 publicity（60.5%）、具名外部采用 0 |
| 8 | F3 路径 | `f3/paths.json` | 12 / 3 / 13 / 2 |
| 9 | F4 边与精度 | `f4/*` | 6 边、三套规则 0.100/0.148/0.857 |
| 10 | 论文数字对账 | `claim_ledger.csv` + `论文全文_v3.md` | 逐句比对（`g3_reconcile_v4`：336 条，mismatch 0） |

常用查询（DuckDB）：

```sql
-- 全库与筛选基线
SELECT COUNT(*) FROM 'data/raw/全库索引.parquet';                      -- 2220249
SELECT COUNT(*), COUNT(DISTINCT media_id), COUNT(DISTINCT content_sha256_full)
FROM 'data/filtered/筛选数据.parquet';                                 -- 6716, 144, 5792

-- 事件构成
SELECT event_type, COUNT(*) FROM 'data/research/staged/events.parquet' GROUP BY 1 ORDER BY 2 DESC;

-- 项目可观测性分层
SELECT doc_tier, COUNT(*) FROM 'data/research/staged/projects.parquet' GROUP BY 1;
```

## 4. 测试与校验

- `python tools/verify_repo.py`：按 `metadata/manifest.json` 校验 363 个文件的字节数与 SHA-256，并抽查 parquet 行数。
- `python tools/restore_fulltext.py --verify-only articles_full.parquet`：校验全库正文的分卷拼接结果。
- 仓库内 `data/research/validate/*` 为校验输出，可直接对照。

## 5. 重建（可选）

重建语义抽取需要 614 篇抽取池的全文与 `EXTRACTION_SPEC_v1.1/v1.2` 规范：

1. 从 `articles_full.parquet` 与 `data/research/extract/p2_pool.parquet` 取出 614 篇全文；
2. 按 `events_shard1—6.jsonl` 的判读规则复跑（14 类事件、17 条硬规则）；
3. 用 `data/research/validate/contract_report.md` 的 C1—C8 契约校验输出。

人工编码知识项（F1）属语义判断，无法机械复现；`f1_items_agg.parquet` 与 `evidence_quote` 提供了判读的逐字依据。

## 6. 无法复现的部分

- 论文的语体与论证结构属写作品质，不可由脚本复现。
- 项目队列的奖项确认依赖外部公开信息（2024-09-02 名单），语料外的信息不在本仓库内。
