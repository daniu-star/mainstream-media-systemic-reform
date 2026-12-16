# F2 最小分析：认可后扩散的结构性盘点（limited / descriptive）

**样本 n / 分母 / 不可观测比例 / 可否支持主判据**：样本 = 6 个项目、51 条事件（拆 pair 后 60 行）、109 家风险集机构；分母 = **4,652 个 12m 可观测 pair-month**（6m 为 2,438；可算上限 8,450）；不可观测比例 = **12m 44.95%**（该月机构无稿的天数不计为 0，单列）；**可否支持主判据 = 否**——风险集内“具名外部机构首次 deployed/operating”事件为 **0 条**（`supports_main_criterion=false`）。

## 1. 口径（Lead 2026-11-24 紧急调整后）

- 依据：`config/analysis_plan.yaml` findings.F2（v1）+ Lead 口径通报 + `outputs/validate/qa_report.md` §4.1—§4.3、§2。
- 不再拟合累计扩散曲线 / 阶段效应 / hazard：P1 池内 `main_outcome` 分子为 0，拟合会把“测不到”写成“没发生”。
- 接收方性质按**整条 `receiver_org_name`** 判定后继承到拆分名（防止把“江西、广西、福建、西藏、重庆、贵州等省域机构”拆成 5 个具名外部机构）：
  - `self` = 申报方自身（含同集团子公司/产品：传播大脑、潮新闻、天目蓝云）；
  - `collective` = 不可枚举群体（近百家/区县/各级媒体/海外媒体/省域/余家/媒体单位等）；
  - `named_external` = 具名且 ≠ 申报方；
  - `unknown` = 接收方留空。
- 风险集（`O_main`）：`media_map.is_eligible_2024h1=True` 的 **109 家**；逐项目扣除申报单位 media_id（P02/P18 未映射，只能名字比对，标 `declarant_unknown`）。
- 分母：pair-month = 项目 × 风险集机构 × 月；该月 `has_doc=True` 才可观测且未发生主事件；禁止把无稿月/199 家/60×199 记 0。

## 2. 结构性发现（全量盘点，非抽样）

- 51 条事件中，接收方事件级构成：**self 40 / collective 6 / named_external 1 / unknown 4**（pair 行级：40 / 11 / 5 / 4 = 60 行）。
- 唯一具名外部事件 = `P58-1981492-E3`（signed，2025-01-18），接收方 5 家：江西日报社、西藏日报社、宁波日报报业集团、盐阜大众报报业集团、阜阳市融媒体中心；5 个 pair 全部停在 **signed**。
- **deployed/operating 事件 16 条，无一指向具名外部机构**；16 条中 12 条 deployed + 4 条 operating 全部为 self（含同集团）。
- ⇒ **F2 主结局（首次部署/运行于具名外部机构）在 P1 池内 = 0 条**。这是**测量能力边界**，不是“认可后无人采用”的证据；检测覆盖仅 63/293 = 21.5%。
- 事件类型（事件级）：publicity 21、deployed 12、onward_supply 6、operating 4、signed 4、learning 3、original_innovation 1。
- 独立事实：本脚本按 `project×event_type×日期` 去重得 31；validation 按 `fact_key` 得 ~28（口径差异已注明，仅作量级参考）。
- 与 qa_report §4.1 的差异（self 32/collective 13/named 5/空 1 vs 本脚本事件级 40/6/1/4）：来自多接收方是否拆名、同集团主体记 self 还是独立机构、省域列举是否计 collective；**两种口径下“具名外部仅出现在 signed”“main_outcome=0”结论一致**。

## 3. 分母与不可观测

| horizon | 可观测 pair-month | 可算 pair-month | 不可观测比例 |
|---|---|---|---|
| 6m | 2,438 | 4,576 | 约 46.6%（均值） |
| 12m | 4,652 | 8,450 | 44.95%（均值） |

- 逐项目 12m：P02/P18 784（109 家），P26/P35/P36/P58 771（108 家）；不可观测比例 0.4467—0.4509。
- `π(6)/π(12)`、hazard、OR 全为 **null**，并在 json `estimates.reason_null` 写明原因。

## 4. 判定

- `status = limited_descriptive`；可进正文的只有：事件计数与类型构成、时间分布、接收方性质构成、5 个 signed pair 的阶梯、分母与不可观测比例。
- `DG-F2-1` 触发（traceable 9<10）→ 描述性事件史 + 分母披露。
- `DG-F2-2` 触发（具名外部 main_outcome 0<30）→ 不报 hazard ratio，只报计数与时间分布。
- `DG-F2-3` 未触发（109≥30、4,652≥100）。
- 与 validation（task-10）一致：G1 判 **limited**，但 validation 另判 `FAIL_TYPE_ERROR`（类型错 20%>10%），两项须并列写入 G1 决议。

## 5. 产物与复算

- 脚本：`正式研究/code/f2/track_events.py`；结果：`正式研究/outputs/F2/minimal.json`（含 `rows`、`script_sha256`、`replication_command`）。
- 复算：`PYTHONUTF8=1 ./.venv/Scripts/python.exe 正式研究/code/f2/track_events.py`。
- 未改动 `config/analysis_plan.yaml`、`outputs/extract/*`、`outputs/staged/*`。
