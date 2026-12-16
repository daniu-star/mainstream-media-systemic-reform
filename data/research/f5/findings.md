# F5 最小分析：可行性判定 + 口径设计（feasibility_only）

**样本 n / 分母 / 不可观测比例 / 可否支持主判据**：样本 = 58 个 F5 主体 × 5 固定功能 × 11 完整季（`org_function_period` 3,480 行，主分析 3,190 格）、事件账本 51 条；分母 = U 的功能分母 5（DG-F5-1 后 core set 3）、I 用机构—月 offset；不可观测比例 = **U 分子 100% 不可得**（`has_evidence`/`evidence_count`/`U_component` 全 null，`evidence_layer_status = not_yet_extracted(T0.9+)`），`org_observed_quarter` 仅 760/3,480 为 True；**可否支持主判据 = 否**（`status = feasibility_only`，不出 U/I/G/ΔG 任何数字）。

## 1. 为什么不做 U/I 双差距（Lead 2026-11-24 口径）

- 现有 51 条小试账本中，可作为“实质创新事件（I）”的只有 1 条 `original_innovation`，且多无“本机构自己研发”的完整主体证据；远低于 plan 的 `I ≥ 50`。
- `org_function_period` 的证据层尚未抽取，U 的分子（有部署/运行证据的功能数）不可得；**不得用事件账本代理冒充 U**。
- 仅有 6 个 pilot 主体，无法形成 lead≥10 / follow≥20 的事前分组 → DG-F5-3 触发，G_U/G_I 不可估。
- 因此本轮只回答“能不能做、缺什么、重建要多少钱”，不产出任何 U_it / I_it / G_U / G_I / ΔG 估计值（全部 null 并写原因）。

## 2. 功能集可观测性判定（照 `analysis_plan` function_set）

| 功能 | 2024H1 可辨机构 | 2025H1 对照 | 判定 |
|---|---|---|---|
| 智能采编 F_EDIT | 4 | 12 | <30 → sensitivity_only |
| 媒资管理 F_ASSET | 19 | 15 | <30 → sensitivity_only |
| 技术运维 F_OPS | 33 | 30 | core set |
| 内容供给 F_CONTENT | 32 | 16 | core set |
| 培训 F_TRAINING | 74 | 37 | core set |

- **DG-F5-1 触发**：2 个功能可辨机构 <30 → core set 收缩为 `{技术运维, 内容供给, 培训}`（3 个），功能定义不增不减，另 2 个转 `sensitivity_only`。
- 口径说明：可辨机构数 = T0.8 逐篇判读（主体=机构、对象=该功能系统/模块、行为=部署或运行），**不是关键词命中数**，也不是功能采用率（分母是判读底座 1,277 篇，不能外推总体）。2025H1 反向下降（内容供给 32→16）本身提示判读底座覆盖漂移，须在 P2 复核。

## 3. 规则可行性：51 条事件按 function_set 能否归到唯一功能

| 归属 | 全部事件 | capability 事件（17 条） |
|---|---|---|
| F_CONTENT | 12 | 3 |
| F_OPS | 11 | 8 |
| F_EDIT | 2 | 2 |
| ambiguous（多关键词命中） | 2 | 2 |
| unknown（无任何关键词） | 24 | 2 |
| **unknown 比例** | **47.06%** | 11.8% |

- 结论：部署/运行类（capability）事件 88% 可归入功能，但**全事件有近一半无法按关键词归属**（多为 publicity/learning/signed）。说明：①功能归属必须靠语义抽取（plan 的三级判定与三 Agent 复核），不能只用关键词；②`unknown` 不计分子，避免把“判不出”当“没有”。
- 事件账本里的 `is_innovation_event` 仅 1 条，且 quarter 落在 2023Q1（窗口前）——**I 不能在 P1 层估计**。

## 4. 面板骨架与重建成本

- 骨架：3,480 行 = 58 × 5 × 12 季（2026Q4 partial 不入 11 季主分析，主分析 3,190 格）；`applicable` 全 True、`not_applicable`/`unknown_applicability` 全 False（未经证据核准，不能当“都适用”）；`media_id` 缺 2,340 行；固定面板（2024H1 有稿）109 家。
- 重建成本（公式：`agent_minutes = docs × 7,085.7 字 / 10,000 × 0.515`，单位成本来自 T1.3 实测 0.515 分钟/万字）：

| 候选底座（有重叠） | 篇数 | 预估 agent 小时（单副本） |
|---|---|---|
| 融媒体中心 | 15,343 | 93.3 |
| 技术平台 | 3,447 | 21.0 |
| 中央厨房/融媒体平台/智能采编 | 2,381 | 14.5 |
| 统一/共建/共享平台 | 7,078 | 43.1 |
| 系统性变革 | 3,102 | 18.9 |
| 上线（高噪声） | 87,624 | 532.9 |
| 接入 | 22,879 | 139.2 |

- 成本口径警告：T1.3 另报“293 篇全量外推约 41 分钟单 Agent”，与单位成本公式外推不一致（批次并行/预热开销差异）；**P2 前须用 T0.8 实测校准**，本表只作量级参照。关键词底座重叠严重（`上线` 8.7 万篇、`部署` 25.5 万篇为噪声，禁止直接计数），去重后才是抽取分母。

## 5. 判定与前置条件

- `status = feasibility_only`；可进正文的只有：功能集可观测性判定、DG-F5-1 core set 决议、口径设计与重建成本量级。
- 不得进正文：U_it / I_it / G_U / G_I / ΔG 及任何区间；"功能覆盖追赶/趋同/分化"任何结论；把可辨机构数当功能采用率。
- `min_acceptance`：lead≥10 且 follow≥20（否）、面板 ≥30 主体（否）、I≥50（否）、base/late 各 ≥2 可观测季（否）、功能分母 ≥3（是）→ `met = false`。
- P2 前置：①T0.9+ 抽取 corpus-wide 部署/运行证据写入 `has_evidence/evidence_count`；②按 `capability_measures` 重建 I 事件（自研/独立开发/软著 + 主体证据 + 90 天去重）；③lead/follow 事前分组在 G1 前冻结切点，不得用期末结果定义。

## 6. 产物与复算

- 脚本：`正式研究/code/f5/panel.py`；结果：`正式研究/outputs/F5/minimal.json`（含 `function_set`、`rule_feasibility`、`rebuild_cost`、`feasibility`、`script_sha256`）。
- 复算：`PYTHONUTF8=1 ./.venv/Scripts/python.exe 正式研究/code/f5/panel.py`。
- 未改动 `config/analysis_plan.yaml`、`outputs/extract/*`、`outputs/staged/*`。
