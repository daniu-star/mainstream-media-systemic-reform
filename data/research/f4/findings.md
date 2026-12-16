# F4 最小分析：可辨供受结构（descriptive）

**样本 n / 分母 / 不可观测比例 / 可否支持主判据**：样本 = 7 条可入主图的供受边、6 个节点（3 个供给方 × 3 个接收方）；分母 = 每个快照的当期运行边（11 个完整季，各季边数 0—3，**无任何快照 ≥20 边**）；不可观测比例 = **方向不明 35 对 + 接收方为群体名 6 对 + 窗口前边 4 条**（均不入主图，单列）；**可否支持主判据 = 否**（总边 7<100，DG-F4-1 触发；C-F4-1 不成立）。

## 1. 口径

- 依据：`config/analysis_plan.yaml` findings.F4（v1）：边须同时有 provider、receiver、function、时间、证据；方向不明不建边（记 `unknown_direction`）；同集团供给记 `own_path`、不计独立供给；计划/签约不进“新增边”。
- 实现：`networkx.MultiDiGraph`（确定性，无随机种子依赖）；11 个完整季 2024Q1—2026Q3（2026Q4 partial 不入）。
- 主图边 = `receiver` 可落到单一机构（非群体名）且日期可解析；`in_window` = 2024-01-01—2026-10-31。
- 功能归属：引句 + notes + event_type 关键词，按 plan priority `F_EDIT > F_ASSET > F_OPS > F_CONTENT > F_TRAINING` 唯一取首个命中；无法判定记 `F_UNKNOWN`。

## 2. 结构与结果

- 主图：**7 边 / 6 节点**；供给方 3 个（传播大脑科技（浙江）股份有限公司、百度、百度公司——后两者为同一主体未规范化，P2 前须合并），接收方 3 个（广州日报报业集团、潮新闻（浙江日报报业集团）、signed 一行 5 家报业集团）。
- 窗口内 3 条：2 条同集团 `own_path`（传播大脑→潮新闻，operating/deployed，2025-02-19）、1 条为 **signed**（传播大脑→江西/西藏/宁波/盐阜/阜阳 5 家，2025-01-18）——签约不是采用，不计新增运行边。
- 窗口前 4 条：百度→广州日报（2023-03-01，同一事实 3 篇转载 + 1 条补充），属 D0 前基线。
- 不可观测/不可建边：`unknown_direction` 35 对（provider 或 receiver 留空）、接收方为群体名 6 对（浙江省内近百家/81 区县/90 余家/省域机构/国内各级媒体和海外媒体）。
- 功能分布（主图边，首次命中）：F_EDIT 5、F_OPS 2，其余 0；`F_UNKNOWN` 0。
- 快照指标：`HHI_2026Q3 = 1.0`、`effective_suppliers_2026Q3 = 1.0`（仅 1 个供给方、3 条边，无数理意义）；`C_trend = null`（无快照达 n≥20 边且 ≥3 供给方）；`permutation_test = null`（**未执行**，不是“执行后不显著”）。

## 3. 判定

- `status = descriptive`；`can_enter_text = partial`：只可进“可辨供受结构描述（谁供给谁、几条边、同集团/群体不可辨分类）”与案例，**不得报 HHI/effective 趋势或任何“网络收缩/供给集中”结论**。
- **DG-F4-1 触发**（证据完整边 7<100）→ 网络指标只作描述不做显著性；**DG-F4-1b 触发**（无快照 ≥20 边）→ 不报趋势斜率、不做置换。
- 缺口：①控制集团不可辨（Q4：177 个 key 与 media_id 一一对应，但集团层级/supervisor/former_names 全空），`k_i` 只能按字面名称计数；②小试 63 篇覆盖面太窄，跨机构边几乎不可见；③供应商名称未规范化（百度/百度公司）。

## 4. 产物与复算

- 脚本：`正式研究/code/f4/network.py`；结果：`正式研究/outputs/F4/minimal.json`（含 `edges`、`snapshots`、`script_sha256`、`replication_command`）。
- 复算：`PYTHONUTF8=1 ./.venv/Scripts/python.exe 正式研究/code/f4/network.py`。
- 未改动 `config/analysis_plan.yaml`、`outputs/extract/*`、`outputs/staged/*`。
