# F1 成功的空壳 · 知识项构成（P3/T3.1）

> 定级 **exploratory**。本文件只写“编码到的知识项构成”，**不出现 R_t / D_t / 保留率 / 披露率**。
> 样本：162 篇文档 / 26 个项目 / 全文口径 450,249 字（实际读入 290,007 字，9 篇截断至 9,000 字）；共 230 条知识项。
> 生成：`build_items_agg.py`（2026-11-24T21:01:41+08:00，seed 20261124，bootstrap 1000 次，项目等权）。复算命令见文末。

## 1. 编码构成（n=230 条）

| 类别 | 条数 | 占全部条目 | 每万字密度 | 平均 specificity | 平均 transferability |
|---|---|---|---|---|---|
| outcome（成果） | 96 | 0.4174 | 2.1322 | 2.7292 | 1.2188 |
| implementation（实施） | 134 | 0.5826 | 2.9761 | 2.5597 | 2.2836 |

- 子类型分布：implementation/failure_adjust 1, implementation/org_role 22, implementation/other_impl 34, implementation/resource 1, implementation/step 42, implementation/tech_requirement 34, outcome/award 36, outcome/evaluation 2, outcome/metric 42, outcome/other_outcome 7, outcome/recognition 9。
- 敏感性：以实际读入字符（290,007 字）为分母时，密度为 outcome 3.3103、implementation 4.6206；主表用全文口径 450,249 字。
- 文档级：含成果条目 40.1%（65/162）；含实施条目 47.5%（77/162）；含 howto（至少一条 specificity≥2 的实施条目）46.3%（75/162）。

## 2. 项目级配对（成果−实施，项目等权，bootstrap 1,000）

| 指标 | 配对项目数 | 点估计（均值） | 95% CI |
|---|---|---|---|
| 每万字密度差 | 25 | -3.0453，95% CI [-6.0326, -0.6656]（n=25 项目） |
| specificity 均值差 | 16 | 0.3925，95% CI [0.1289, 0.6491]（n=16 项目） |
| transferability 均值差 | 16 | -0.9650，95% CI [-1.0775, -0.8320]（n=16 项目） |
| 文档级 howto 占比 − 成果文档占比 | 25 | 0.0950，95% CI [-0.0987, 0.2955]（n=25 项目） |

> 配对只覆盖同时编出两类的项目（25/26）；仅一类有编码的项目不构成配对。文档级第 4 行两侧不是对称量（howto 是实施侧判据），仅作描述，不作“成果 vs 实施”等价比较。

## 3. 方向核对（待检验假设，不是结论）

- 假设：成果类密度高、可迁移性低；实施类密度低、可迁移性高。
- 观测：密度 outcome<impl；transferability outcome<impl；specificity outcome>impl。
- 规则：数据反向即如实写反向，不改口径。结论以 CI 与项目配对为准，不以全局均值单独下判断。

## 4. 能进正文的限定表述（exploratory）

- 可以说：在 162 篇与 26 个项目、230 条编码知识项中，成果类 96 条、实施类 134 条；实施类每万字密度为 2.98，成果类为 2.13。
- 可以说：实施类条目的平均 specificity 为 2.56、transferability 为 2.28；成果类分别为 2.73、1.22（编码口径见 KNOWLEDGE_ITEM_SPEC_v1）。
- 可以说：75/162 篇文档含至少一条可操作（specificity≥2）的实施知识。

## 5. 不能进正文

- 任何“保留率/披露率/衰减”表述（R_t、D_t 需源—目标版本配对与披露状态，本轮未做）。
- 任何“成果类被保留得更少”的推断（无版本配对，只有共时编码构成）。
- 任何跨项目“谁更成功”的排序（文档池按项目相关性抽样，非等概率样本）。
- 把“实施类条目多”解释为“更易落地”，或把“howto 少”解释为“无实施”的推断。

## 6. 复算

```bash
PYTHONUTF8=1 ./.venv/Scripts/python.exe 正式研究/outputs/F1/build_items_agg.py
```

产物：`f1_items_agg.parquet`（230 行，条目级）、`f1_by_project.csv`（26 行，项目级）、`f1_effects.json`（全部数值与 CI）、本文件。输入 sha256 见 `f1_effects.json.inputs_sha256`。
