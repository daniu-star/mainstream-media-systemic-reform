# 五项最小分析跑通报告（T1.2 / G1 输入，2026-11-24 口径调整版）

- 执行：research-design（task-9）
- 实现依据：`正式研究/config/analysis_plan.yaml`（v1，sha256 `9af556e939b6624809a6273bf259aa147430adec588f0f81d1c8906207b39de6`，本轮未改动）
- 输入（全部只读，未改）：`outputs/extract/events_shard1..3.jsonl`（51 条）、`outputs/extract/pilot_shards.parquet`（63 篇）、`outputs/staged/{projects,aliases}.parquet`、`outputs/staged/panel/*`、`outputs/validate/{pilot_agreement.json,pilot_eval.md,qa_report.md,qa_stats.json}`
- 环境：`PYTHONUTF8=1 ./.venv/Scripts/python.exe`（Python 3.12.11）
- 本轮按 Lead 2026-11-24 紧急口径调整两处：**F2 不再拟合扩散曲线/hazard，改报“主结局事件为 0”的全量结构性发现**；**F5 改做可行性判定 + 口径设计，不出 U/I/ΔG 数字**。F1/F3/F4 按原计划，但 F3 按“案例对照 + 不可观测说明”。

## 一句话结论

五项都能跑出数字，但**没有一项达到 plan 的 min_acceptance**：F1 缺成果/实施二分，只能报 mention 保留率（exploratory，不进摘要）；F2 风险集内具名外部 deployed/operating = **0 条**（DG-F2-1 + DG-F2-2，limited/描述性），且“0”是测量覆盖 21.5% 的边界而非“无人采用”；F3 起点 16<20（DG-F3-1，exploratory 案例对照）；F4 可辨边 7<100（DG-F4-1，只描述、不置换）；F5 证据层未抽取（DG-F5-1 + DG-F5-3，只做可行性与口径设计）。可支撑 **P1 降级决议**，不能支撑任何主结论。

## 五项总表

| 发现 | 状态 | 样本 n | 分母 | 不可观测比例 | 可支持主判据 |
|---|---|---|---|---|---|
| F1 | exploratory | 4 项目 / 16 条源端披露（21 去重） | 每 bin known_disclosed 合计 16 | 知识项层 100% 不可观测（无 item_id） | 否（D_t=null，4 bin 全触发 DG-F1-1） |
| F2 | limited_descriptive | 6 项目 / 51 事件（pair 行 60）/ 109 家风险集 | 12m 可观测 pair-month **4,652**（6m 2,438；上限 8,450） | 12m **44.95%** 月份不可观测 | 否（具名外部 main_outcome = 0；DG-F2-2） |
| F3 | exploratory | 起点 16（deployed 12 + operating 4） | n_paths = **10** | 37.5%（6 条 unknown） | 否（16<20，DG-F3-1） |
| F4 | descriptive | 7 边 / 6 节点（窗口内 3 条） | 各快照当期运行边 0—3（无一 ≥20） | 方向不明 35 对 + 群体名 6 对 + 窗口前 4 条 | 否（7<100，DG-F4-1） |
| F5 | feasibility_only | 58 主体 × 5 功能 × 11 季（3,480 行 / 主分析 3,190 格） | U 分母 5（core 3）；I 用机构—月 offset | U 分子 100% 不可得（证据层 null） | 否（DG-F5-1 + DG-F5-3） |

## 逐项要点

### F1（exploratory，不进摘要）
- 源端 publicity 21 条按 `retrieval_log dup_cluster` 去重为 16 条（4 项目），T0 = 披露文档 `publish_date`；目标端主口径 alias/project_name 命中，按 4 个等长 bin 计数。
- 指标名刻意**不叫 R_t**：`R_mention_t`（提及持久率），因为 plan 的 `R_type` 需要 item 级成果/实施标签，本轮未做。
- 结果：0-30d 0.5208、31-90d 0.7917、91-180d 0.5000、181-365d 0.7500、0-365d 1.0（项目等权，500 次 bootstrap；plan 冻结 2000）。
- 四个 bin 全部触发 DG-F1-1（N=16<30 且项目 4<5），`D_t = null`；`can_enter_text=false`。
- 详见 `outputs/F1/findings.md`；复算 `PYTHONUTF8=1 ./.venv/Scripts/python.exe 正式研究/code/f1/build_pairs.py`。

### F2（limited，G1 定级的直接输入；按 Lead 口径重写）
- 风险集：`media_map.is_eligible_2024h1=True`（109 家）逐项目扣申报单位（P26/P35/P36/P58 有 media_id；P02/P18 未映射，标 `declarant_unknown`）。
- **全量结构盘点**（非抽样）：51 条事件事件级 receiver 性质 = self 40 / collective 6 / named_external 1 / unknown 4；pair 行级 40/11/5/4。
- 唯一具名外部事件 = `P58-1981492-E3`（signed，2025-01-18，5 家报业集团）；**deployed/operating 16 条无一指向具名外部机构 → main_outcome = 0 条**。
- 与 validation（`qa_report.md` §4.1）口径差异（其报 self 32 / collective 13 / named 5 / 空 1）来自多接收方拆名、同集团主体归属、省域列举是否计 collective；两种口径下“具名外部仅出现在 signed”“main_outcome=0”一致。重复事实簇与成本口径见 §4.2、§4.3。
- 分母：12m 4,652 / 8,450 可算（不可观测 44.95%），6m 2,438；**不把无稿月当 0**；π(6)/π(12)、hazard 全 null 并写原因。
- **DG-F2-1 触发**（traceable 9<10）、**DG-F2-2 触发**（0<30）；DG-F2-3 未触发。
- 详见 `outputs/F2/findings.md`；复算 `PYTHONUTF8=1 ./.venv/Scripts/python.exe 正式研究/code/f2/track_events.py`。

### F3（exploratory，案例对照）
- 起点 16 条按 R1—R7 判定：独立实施 6、联合研发 3、持续服务接入 1、unknown 6（37.5%）；按 `project×receiver×path×date` 去重后可分类 5 组（P35 3 篇、P02 3 篇、P58 2 篇为重复转载）。
- 案例对照 5 组：P02 平台自建型、P35 技术合作型（百度）、P58 技术供给型（含同集团）、P58 群体供给型、P26 栏目运营型。
- DG-F3-1 触发（16<20）；DG-F3-DATE 触发（4 条无 event_date 退回 publish_date）。
- 只可进案例表；三类占比与“以独立实施为主”不得进正文。
- 详见 `outputs/F3/findings.md`；复算 `正式研究/code/f3/paths.py`。

### F4（descriptive，networkx 确定性）
- 主图 7 边 / 6 节点；窗口内 3 条 = 2 条同集团 own_path（传播大脑→潮新闻）+ 1 条 signed（传播大脑→5 家）；窗口前 4 条为百度→广州日报 2023-03 基线。
- `unknown_direction` 35 对、群体名接收方 6 对不入主图；`HHI_2026Q3=1.0`、`effective=1.0` 仅描述；`permutation_test=null`（**未执行**，非“无显著”）；`C_trend=null`。
- DG-F4-1 / DG-F4-1b 触发；不得报 HHI 趋势或“网络收缩/供给集中”。
- 详见 `outputs/F4/findings.md`；复算 `正式研究/code/f4/network.py`。

### F5（可行性判定 + 口径设计，不出 U/I/G 数字）
- 功能集 5 个固定：智能采编/媒资管理/技术运维/内容供给/培训；2024H1 可辨机构 4/19/33/32/74，**DG-F5-1 触发** → core set = {技术运维, 内容供给, 培训}，另 2 个 sensitivity_only。
- 规则可行性：51 条事件中 24 条（47.06%）无法按关键词归功能，capability 事件 17 条中 15 条可归（unknown 2/ambiguous 2）；说明功能归属必须靠语义抽取 + 三 Agent 复核。
- 面板骨架 3,480 行可跑，但 `has_evidence/U_component` 全 null，`evidence_layer_status = not_yet_extracted(T0.9+)`；I 只有 1 条且落在窗口前 → 不可估。
- 6 主体 lead<10 / follow<20 → **DG-F5-3 触发**；G_U/G_I/ΔG 全 null，本轮不出 delta 数字。
- 重建成本：按 0.515 分钟/万字实测单位成本外推，融媒体中心底座（15,343 篇）约 93.3 agent 小时/单副本，技术平台 21.0 h，中央厨房系 14.5 h；上线/接入底座噪声过高（532.9 h / 139.2 h）不作首选；成本口径需 P2 校准。
- 详见 `outputs/F5/findings.md`；复算 `正式研究/code/f5/panel.py`。

## G1 判定输入（并列陈述，不合并）

| 来源 | 判定 | 依据 |
|---|---|---|
| task-9（本报告） | **limited** | traceable 项目 9<10、具名外部 main_outcome 0<30、起点 16<20、边 7<100 → 五项全部未达 min_acceptance |
| validation（task-10，`qa_report.md`） | **FAIL_TYPE_ERROR** | 类型错率 20%（4/20）> 10% 门槛；FP 10%（CI 上界 30%）；机械引证命中率 1.0 掩盖语义层缺陷 |

→ G1 决议应同时写明：F2/F3/F4/F5 按降级矩阵走描述性；抽取质量未过 G2 前置门槛，P2 前须修抽取规范并扩样复核（不得只报 limited 而不报类型错）。

## 现在**不能**进论文的结论（逐条）

1. F1 的任何“保留率/衰减”结论（含 `R_mention` 数值本身不得进摘要，只作方法可行性说明）。
2. F2 的“π=0 / 认可后无人采用 / 扩散失败”——未观测≠没发生；只能写“在可观测范围内，事件账本记录到 0 条具名外部部署事件，检测覆盖 21.5%”。
3. F2 的任何 hazard ratio / OR / 相对风险。
4. F3 的三类路径占比及“以独立实施为主”的推断。
5. F4 的 HHI/effective 趋势、比较、“网络收缩/供给集中”表述、置换 p 值（未执行）。
6. F5 的 U_it / I_it / G_U / G_I / ΔG 及“追赶/趋同/差距扩大”任何方向性表述。
7. 任何把 63 篇小试代表性外推到 293 篇/全库的断言（成本量级除外，且须标“待校准”）。

## 可进正文（受限）

- F1：仅“配对链可跑通”的方法说明（不引数值）。
- F2：事件计数与类型构成、时间分布、接收方性质构成、5 个 signed pair 阶梯、**分母与不可观测比例**、风险集与 pair-month 口径、“可观测范围内”措辞。
- F3：3—5 组案例对照表 + 路径判定规则与证据引句。
- F4：可辨供受结构（谁供给谁、几条边、同集团/群体不可辨分类）与不可辨占比。
- F5：功能集可辨性判定（core set 与 sensitivity_only）、面板骨架可算性、重建成本量级、口径设计。

## 复算与产物

| 发现 | 脚本 | 结果 JSON | findings.md |
|---|---|---|---|
| F1 | `正式研究/code/f1/build_pairs.py` | `outputs/F1/minimal.json` | `outputs/F1/findings.md` |
| F2 | `正式研究/code/f2/track_events.py` | `outputs/F2/minimal.json` | `outputs/F2/findings.md` |
| F3 | `正式研究/code/f3/paths.py` | `outputs/F3/minimal.json` | `outputs/F3/findings.md` |
| F4 | `正式研究/code/f4/network.py` | `outputs/F4/minimal.json` | `outputs/F4/findings.md` |
| F5 | `正式研究/code/f5/panel.py` | `outputs/F5/minimal.json` | `outputs/F5/findings.md` |

全部脚本只读输入、只写各自 `outputs/F*/`，可单独重跑；json 内带 `script_sha256` 与 `replication_command`。未改动 `config/analysis_plan.yaml`、`outputs/extract/*`、`outputs/staged/*`。
