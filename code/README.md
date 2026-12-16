# code/ 目录说明

- `research/`：研究代码（原项目 `正式研究/code/` 的公开副本，已去除本机凭据）。
  - 接入与检索：`ingest.py`、`registry.py`、`retrieve.py`、`manifest.py`、`build_p2_shards.py`、`build_pilot_pool.py`、`build_pilot_shards.py`
  - 时间模块：`longitudinal/`（calendar、coverage、event_time、cohort_windows、org_panel、network_periods）
  - 账本与契约：`build_ledger.py`、`ledger_schema.py`、`validate_facts.py`、`resolve_receivers.py`、`validate_events.py`
  - 五项发现：`f1/`、`f2/`、`f3/`、`f4/`、`f5/`
  - 校验：`style_check_v2.py`、`check_citations.py`、`judge_semantic.py`、`validate_events.py`
  - 论文与图表：`build_paper_v3.py`（及 v1/v2 生成器）、`figures/`、`docx/`
  - 语言层：`llm_write.py`（本地代理 DeepSeek v4 Pro 调用封装，凭据走环境变量）
- `tests/`：151 项 pytest 契约测试（原项目 `正式研究/tests/`）。

**环境变量**（公开版不含任何默认凭据）：

| 变量 | 用途 |
|---|---|
| `MEDIA_CRAWL_DSN` | 原始采集库 PostgreSQL 连接串（仅 `ingest.py`/`registry.py`/`retrieve.py` 需要） |
| `ANTHROPIC_BASE_URL` | 语言层改写所用的本地/兼容模型端点（默认空） |
| `ANTHROPIC_API_KEY` | 上述端点的密钥（默认空） |

代码默认路径以 `正式研究/` 为根（原项目结构）；在本仓库直接运行时请按 `docs/REPRODUCIBILITY.md` §2 映射数据路径，或在调用前设置相应 `ROOT`。
