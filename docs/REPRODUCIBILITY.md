# 复现说明

本文件说明如何从仓库数据复现论文中的核心数字。所有数字均可回溯到 `data/research/validate/claim_ledger.csv`（63 条 claim）与 `data/research/validate/g3_reconcile_v4.json`（全文 336 条数据表述的对账结果）。

## 1. 环境

- Python 3.12（建议用 `uv` 或 `venv` 建虚拟环境）
- 依赖：`duckdb`、`pyarrow`、`pandas`、`numpy`、`scipy`、`statsmodels`、`networkx`、`rapidfuzz`、`pytest`（版本见原项目 `requirements` 记录；核心为 duckdb 2.x、pyarrow 26.x）
- 可选：`python-docx`、`lxml`（docx 校验）；`matplotlib`（出图）

```bash
python -m venv .venv
. .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install duckdb pyarrow pandas numpy scipy statsmodels networkx rapidfuzz pytest python-docx lxml
python tools/verify_repo.py     # 先确认数据完整
```

## 2. 数据放置约定

研究代码沿用原项目目录结构，默认数据根为 `正式研究/`。若直接在本仓库运行，可将 `data/` 映射/复制为 `正式研究/` 下的相应目录，或按各脚本顶部的 `ROOT` 变量调整路径：

| 代码期望路径 | 本仓库对应 |
|---|---|
| `正式研究/outputs/staged/` | `data/research/staged/` |
| `正式研究/outputs/extract/` | `data/research/extract/` |
| `正式研究/outputs/f1/`、`f2/`—`f5/` | `data/research/f1/`、`f2/`—`f5/` |
| `正式研究/outputs/audit/`、`validate/` | `data/research/audit/`、`validate/` |
| `正式研究/config/` | `data/research/config/` |
| `正式研究/outputs/paper_v3/` | `data/paper/` |

## 3. 从原始数据到论文数字的流程

| 步骤 | 输入 | 脚本（`code/research/`） | 输出 | 核验 |
|---|---|---|---|---|
| 1 接入与解包 | 原始交付包（索引 xz、筛选 CSV、全库 parquet） | `ingest.py` | `staged/index_stage.parquet`、`staged/filtered.parquet`、`audit/ingest_report.json` | 2,220,249 / 6,716 / 5,792 / 144 四基线 |
| 2 项目登记 | 锚点名单 1951603 | `registry.py` | `staged/projects.parquet`、`aliases.parquet`、`peer_cases.parquet` | 60 项、179 别名、98 同期条目 |
| 3 检索与能力核验 | `staged/` + 项目/别名 | `retrieve.py` | `retrieval_log_v2.parquet`、`capability_check_v2.md` | 主口径 3,203 行 / 614 篇 / 42 项目；别名精确率 0.44→R2 0.909 |
| 4 时间模块 | `staged/` | `longitudinal/*.py` | `staged/panel/` 10 表 | 34 月 / 11 完整季 / D0 窗口 181-365-546-730 天 / 面板 2,124 格 |
| 5 抽取池分片 | 主口径 + R2 | `build_p2_shards.py` | `extract/p2_pool.parquet`、`p2_shard1—6.parquet` | 614 篇 / 1,770,375 字 / truncated 37 |
| 6 语义抽取 | `p2_shard*.parquet` | 编码 Agent + `validate_events.py` | `extract/events_shard*.jsonl`、`doc_level_shard*.jsonl` | 162 事件 / 614 文档级 / 引证 162/162 |
| 7 账本与契约 | 事件 + 接收方映射 | `build_ledger.py`、`validate_facts.py`、`resolve_receivers.py` | `staged/events.parquet` 等、`validate/contract_report.*` | C1—C8 全过；134 事实；映射 24/49 |
| 8 五项发现 | 账本 + 面板 | `f1/*`、`f2/track_events_v2.py`、`f3/build_paths.py`、`f4/*`、`f5/*` | `f1/`—`f5/` 各表与 `findings.md` | 见下表 |
| 9 数字对账 | 论文全文 + `claim_ledger.csv` | `validate/build_g3_reconcile_v4.py` | `validate/g3_reconcile_v4.*` | entries 336，mismatch 0 |
| 10 论文与图表 | 分稿 + 图表数据 | `build_paper_v3.py`、`figures/make_figs.py` | `paper/论文全文_v3.md` 等 | 风格自检 0 命中；四图数据可复算 |

> 说明：步骤 1—2 的 `ingest.py`、`registry.py` 在原始项目中需要 PostgreSQL 连接（`MEDIA_CRAWL_DSN`）；若只需复现分析，可直接从本仓库的 `data/research/staged/` 开始（步骤 4 之后全部只用 parquet/CSV）。

## 4. 关键数字的复算入口

所有数字均可用 DuckDB 在 `data/` 上直接复算。示例：

```sql
-- 全库索引行数与媒体数
SELECT count(*) AS rows, count(DISTINCT media_id) AS media FROM read_parquet('data/raw/全库索引.parquet');
-- 筛选正文
SELECT count(*) AS rows, count(DISTINCT media_id) AS media, count(DISTINCT content_sha256_full) AS sha
FROM read_parquet('data/filtered/筛选数据.parquet');
-- 事件构成
SELECT event_type, count(*) AS n FROM read_parquet('data/research/staged/events.parquet')
GROUP BY 1 ORDER BY 2 DESC;
-- 事实级与接收方
SELECT receiver_pair_class, count(*) FROM read_parquet('data/research/staged/events.parquet') GROUP BY 1;
-- 机构季度面板
SELECT count(*) AS cells, sum(CASE WHEN in_main_analysis THEN 1 ELSE 0 END) AS main_cells
FROM read_parquet('data/research/staged/panel/eligible_org_panel.parquet');
```

逐条 claim 的复算 SQL/口径在 `data/research/validate/claim_ledger.csv` 的 `coverage_rule`、`table_path`、`source_scope` 列，以及 `data/research/validate/g3_reconcile_v4.json` 的 `verify` 字段（`const` / `calc` / `sql` / `text` 四类校验）。

## 5. 测试

`code/tests/` 含 151 项 pytest 契约测试（引证偏移、别名、去重、时间窗、未知不填零、账本契约等）。在数据目录布局一致时运行：

```bash
pytest code/tests -q          # 预期 151 passed
```

其中部分测试硬编码了当前产物的数值（如 2,220,249、6,716、162、134 等），用于防止口径漂移；若更换数据版本，请先更新契约值。

## 6. 图表复算

`data/paper/图表/` 含每组图的 `figN_data.csv` 与 `README.md`；`data/paper/图表设计方案.md` 给出五组图的十二字段设计规格；`figures/make_figs.py` 为出图脚本（P1 阶段四图；v3 五组图的设计规格与数据映射见设计方案与 `figN_data.csv`）。

## 7. 语言与数字校验（论文层）

- 数字：`build_g3_reconcile_v4.py` → `entries 336 / match 193 / resolved 27 / superseded 116 / mismatch 0`
- 风格：`style_check_v2.py` → `total_hits 0`
- 引文：`check_citations.py` → `problems 0`（50 处引用均可回溯 `literature_matrix.csv`）
- 修订等价性：`tools` 外，原项目 `_tmp/verify_docx_v31.py` 校验"接受全部修订后与干净版逐段一致"

## 8. 已知不可复现项

- 采集系统（爬虫、代理池、调度）未随本仓库发布，原始抓取过程不可端到端重放；采集结果以 `articles_full.parquet` 与数据库转储为准。
- 语义编码由 Agent 与人工完成，模型调用记录、提示词与中间缓存未公开（含本机路径）；最终编码结果、引文与复核报告已全部公开，可逐条核验。
- F5 的 300 篇判读包（`f5_reading_pack.parquet`，226 篇）已公开，但人工判读未执行，因此 F5 仅作 `feasibility_only`。