# 论文图表（fig1—fig4）

本目录为论文正文/附录用图的唯一来源。四个图由同一脚本一次生成，数字全部从落盘产物读取，**不含任何手填数字**。

## 复算

```bash
cd 正式研究
python code/figures/make_figs.py
```

- 运行环境：仓库根 `.venv`（matplotlib 3.11、duckdb、PyYAML、Pillow）。
- 退出码 0，一次生成 8 个文件：每图 `*_data.csv` + `.pdf`（矢量，字体内嵌）+ `.png`（300 dpi）。
- **字节级可复算（幂等）**：PDF 出图时去掉 `/CreationDate` 时间戳（`metadata={"CreationDate": None}`），同一产物上连续两次运行，8 个图文件 + 4 个 csv 的 sha256 完全一致；PNG 与 csv 在任何时候都字节一致。
- 脚本内所有相对路径通过 duckdb `file_search_path` 绑定到 `正式研究/`，因此从仓库根或从 `正式研究/` 调用结果一致。
- 字体：中文宋体 SimSun，西文/数字 Times New Roman；PDF 内嵌 `SimSun` + `TimesNewRomanPSMT`（`pdffonts` 可验）。字号最小 8 pt，无渐变与多色配色（灰阶 + 单一强调色 `#a33a2e`）。

## 图1 `fig1_event_composition`

- **口径**：`outputs/staged/events.parquet` 中 `in_ledger = true` 的 162 条事件行，按 `event_type` 计数；`publicity` 高亮并标注占比。
- **数据**：`fig1_data.csv`（10 行 = 10 类事件），列 `event_type, label_cn, n, share, highlighted`。
- **要点数字**：n = 162；publicity 98（60.5%）、deployed 13、signed 13、onward_supply 9、operating 8、product_launch 7、original_innovation 7、institutional_establishment 4、learning 2、intent 1。
- **注意**：跨篇重复报道按事件行分别计数（不去重）；行内含 `excluded_reason` 为空，162 行全部入账本。

## 图2 `fig2_coverage_drift`

- **口径**：`outputs/staged/panel/coverage_curve.parquet` 的 34 个月（2024-01—2026-10）`n_media_with_doc`（当月有稿媒体数）；`is_coverage_trough = true` 的月份（2024-04—2024-08）加阴影。
- **数据**：`fig2_data.csv`（34 行），列 `month_id, n_media_with_doc, n_media_in_library, is_coverage_trough`。
- **要点数字**：2024-01 = 98 家，谷底 2024-06 = 56 家，2026-10 = 138 家；媒体库规模 177 家（虚线为库规模均值）。
- **标题已注明"采集覆盖漂移，非研究现象"**：该曲线是采集覆盖变化，不得解读为媒体活跃度或行业趋势。
- **与任务书差异**：任务书写"2024-04 = 58 → 谷值 58"，源数据谷值为 **2024-06 的 56 家**（2024-04/07 = 58、2024-05/08 = 57），图中按源数据取 56，阴影覆盖 2024-04—08 整段 5 个月。

## 图3 `fig3_f4_funnel`

- **口径**：F4 机构—供方边从候选文档到可验证边的逐层剩余量（对数刻度横轴），数字取自下列产物的**实测值**。
- **R1 共现跨度 = 同段落 ±300 字**：图中第 2 阶段标签的跨度数值由脚本从 `outputs/F4/network_summary.json` 的 `raw.rule`（`"R1 动词+别名 ±300 字"`）正则解析得到，不手填；与正文 4.4.1、`edge_precision_report.md`、`f4_verdict.md`、`analysis_plan.yaml` 的口径一致。**注**：`outputs/F4/f4_observability.md` 第 11 行仍写"同句 ±120 字"，属该文档陈旧表述（与上述 4 处产物及正文冲突），本次未改动（不在写域），以 ±300 字为准。
- **去噪构成**：图注"排除噪声 2,060 行（汽车 389、学院 345、大学 322、学校 204 等）"中，总数取 `provider_edges_stats.json → noise_excluded`，括号内为 `noise_by_reason` 行数前 4 类（脚本按值排序取前 4，不手填）；与正文 4.4.1 的 2,060 / 389 / 345 / 322 / 204 一致。
- **数据**：`fig3_data.csv`（11 行）：前 8 行为漏斗各层（`stage_id` 1—8），后 3 行为三套规则精度（`stage_id` P1/P2/P3，值为比例，`note` 给出分子/分母）。
- **来源**：
  | 层 | 值 | 文件 |
  |---|---|---|
  | 候选文档 | 18,398 篇 | `outputs/F4/provider_edges_r2_stats.json` → `candidate_docs` |
  | R1 规则层边 | 7,476 行（5,394 篇） | `outputs/F4/provider_edges_stats.json` → `n_rows` / `n_docs` |
  | R1 方向已知 | 404 行（5.4%） | 同上 → `n_direction_known_rows` / `n_rows` |
  | R1 去噪后 | 326 行（排除噪声 2,060 行） | 同上 → `n_clean_rows` / `noise_excluded` |
  | 去重（供方×接收机构） | 148 对（65 家接收机构） | 同上 → `n_distinct_pairs_clean` / `n_receiver_orgs_clean` |
  | R2 收紧 | 61 对（具名媒体 24 对） | `provider_edges_r2_stats.json` → `r2_pairs` / `with_named_media_pairs` |
  | R3 结构主语 | 7 对 | `provider_edges_r3_stats.json` → `r3_pairs` |
  | 可验证边 | 6 条 | `outputs/F4/edges_clean.parquet` 行数 |
  | R1/R2/R3 精度 | 0.100 / 0.148 / 0.857 | `edge_precision_stats.json`（10/100）、`edge_precision_r2_judge.csv`（9/61）、`edge_precision_r3_judge.csv`（6/7） |
- **读法**：最大损失在"句内无法解析采用方"一层（方向已知仅占规则层 5.4%）；三套规则是"松—紧"边界而非同一总体的三条无偏估计，图中只作口径标注，不外推校正。

## 图4 `fig4_evidence_tiers`

- **口径**：五项发现的证据等级与"可报告/禁报"矩阵。**定级**全部取自冻结的 `config/analysis_plan.yaml`（v3）`final_status_summary`；**F2—F5 的可报告/禁报文本**由 `cannot_enter_main_text` 按 `F<N>：<禁报>；只可写<可报告>` 解析；**F1 行按 P3 落地的新口径重生成**（见下）。
- **F1 行口径（本轮修订）**：plan v3 冻结时 F1 仍写"知识项成果/实施二分未做、只可写 R_mention 探路值"，现已有 230 条编码，故 F1 行改由 `outputs/F1/f1_effects.json` 生成：报告量 = 知识项构成 230 条（成果 96／实施 134）、分母 162 篇、已编码区引证 220/220 通过；禁报 = 任何 R_t／D_t／保留率／披露率数值与跨项目排序、把知识项多少读作"落地／不落地"（后者取自 `outputs/F1/findings.md` §3）。脚本会校验 `f1_effects.json.status` 与 plan 的 F1 定级一致（均为 exploratory），不一致即报错退出。
- **数据**：`fig4_data.csv`（5 行），列 `finding, title, tier, tier_cn, reportable, forbidden`；`title` 取 `findings.<F>.title`。
- **要点**：F1 exploratory、F2 descriptive、F3 exploratory、F4 limited、F5 feasibility_only；左侧色块深浅即证据等级。
- **约束**：图内文字要么为 plan 原文（F2—F5），要么为 F1 新口径的可复算拼接（数字全部来自 `f1_effects.json`），未做主观改写；若 plan 升级（v4），本图应重跑而不得手改。

## 质检

生成后另跑结构质检（不入交付）：字形缺失告警 0（SimSun/TimesNewRoman 均命中，无豆腐块）、图内两两文字重叠 0（交叠面积 >30% 判重）、PNG DPI = 299.999 ≈ 300、四图 PDF 均内嵌 `SimSun` + `TimesNewRomanPSMT`、PDF/PNG/csv 内无脚本名与日志字样、连续两次运行 sha256 全等。质检脚本在临时目录执行，交付目录只保留上述 12 个文件。

## 本轮修订（task-33，G3 对账后）

1. 图3 第 2 阶段标签由"同句 ±120 字"改为"同段落 ±300 字"，跨度数值改由 `outputs/F4/network_summary.json` 解析；去噪行补上前 4 类噪声构成（2060 / 389 / 345 / 322 / 204），与正文一致。
2. 图4 F1 行按 `outputs/F1/f1_effects.json` 新口径重生成（230 条 = 96/134；分母 162；引证 220/220；exploratory），其余四行仍取 plan v3。
3. 图1 图注中的事件行数改为脚本变量（此前为字面量）；图2 增加 `coverage_curve.parquet` 与 `publisher_month.parquet` 逐月有稿媒体数的交叉核对（不一致即报错退出），核对通过：98/99/99/58/57/56/58/57 … 138。
4. PDF 去掉创建时间戳，实现字节级幂等。
