# F1 成功的空壳 · 知识项构成（P3/T3.1）

**样本 n = 162 篇文档 / 26 个项目 / 230 条知识项（全文口径 450,249 字，实际读入 290,007 字）；分母 = 全文口径字数（450,249）与 162 篇文档 / 26 项目（不是全库、不是 199 家媒体）；不可观测比例 = “成果/实施×版本配对”100% 未编码（本轮无 R_t/D_t 所需配对），9/162 篇文档仅编码前 9,000 字；可否支持主判据：否（exploratory，主判据 C-F1-1 已撤回，本文件只报编码构成）。**

## 1. 结果（只报编码构成）

- 条目：outcome 96 / implementation 134（占全部 0.4174 / 0.5826）。
- 每万字密度：outcome 2.1322 / implementation 2.9761（主口径分母 450,249 字；读入口径敏感性 outcome 3.3103 / impl 4.6206）。
- 均值：specificity outcome 2.7292 / impl 2.5597；transferability outcome 1.2188 / impl 2.2836。
- 文档级：含成果 65/162；含实施 77/162；含 howto 75/162。
- 项目配对（成果−实施，项目等权，bootstrap 1,000）：密度差 -3.0453（n=25）；specificity 差 0.3925；transferability 差 -0.965。

## 2. 证据与复算

- 条目级：`outputs/F1/f1_items_agg.parquet`（每行含 item_id/publication_id/project_id/item_class/item_subtype/specificity/transferability/evidence_quote 等）。
- 项目级：`outputs/F1/f1_by_project.csv`；全部数值与 CI：`outputs/F1/f1_effects.json`；叙述：`outputs/F1/effects.md`。
- 复算：`PYTHONUTF8=1 ./.venv/Scripts/python.exe 正式研究/outputs/F1/build_items_agg.py`（只读 `outputs/f1/kitems_shard(1, 2, 3).jsonl`、`doc_summary_shard(1, 2, 3).jsonl`、`f1_shard(1, 2, 3).parquet`、`f1_pool_meta.json`）。
- 完整性：item_id 唯一、枚举合法、字段齐全、doc_summary 计数与条目一致、162 篇文档全覆盖；逐字引证在已编码区内可核验 220 条、命中 220 条（1.0），超出已编码区（截断文档/全文字符偏移）10 条无法核验；statement>60 字 0 条、quote>120 字 0 条、notes>80 字 0 条。

## 3. 不能进正文

- 任何 R_t / D_t / 保留率 / 披露率表述；任何“成果类被保留得更少”的推断。
- 任何跨项目“谁更成功”的排序（抽样非等概率）。
- 把“实施类条目多/少”解释为“易落地/不落地”，把“howto 少”解释为“无实施”。

## 4. 缺口（P3 之后）

- 主判据需知识项级“成果 vs 实施”版本配对与 disclosure 状态（本轮只完成共时编码）；需 P4 配对抽取。
- 9 篇 >9,000 字截断：若截断段含实施细节，当前密度偏低；需回 documents.parquet 取全文复核（本轮未做）。
- 三条 shard 的候选漏编未做抽检（引证命中率仅自报 1.0）。
