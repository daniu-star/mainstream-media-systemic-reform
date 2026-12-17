# 主流媒体系统性变革（2024–2026）：新闻语料、研究数据与论文

本仓库公开一项计算传播研究的数据基础设施与全部可核验材料。研究以 **199 家媒体池、2,220,249 条刊发记录**为底座，考察 2024 年 1 月至 2026 年 10 月主流媒体系统性变革中改革经验如何传播、行业认可如何转化为跨组织采用、扩散是否改变接收机构的生产能力，以及技术使用差距与自主创新能力差距的演化。

- 论文题名：《知其成，何以得其法？主流媒体系统性变革中的知识迁移与能力分化》（工作稿 v3，见 [`data/paper/`](data/paper/)）
- 语料窗口：2024-01-01 至 2026-10-31（34 个月）
- 全库规模：2,220,249 条刊发记录，177 家有稿媒体（媒体池 199 家）
- 主题筛选正文：6,716 篇，144 家媒体，5,792 组精确同文
- 语义抽取池：614 篇；事件账本 162 条；知识项 230 条
- 研究产出：事件表、知识项表、机构季度面板、供给边表、57 条数字账本（claim ledger）、5 组图设计规格、论文全文与分稿

> **关于 1 GB 约束**：本仓库工作树约 **261 MiB**（含全库索引 2,220,249 条、筛选正文 6,716 篇全文、全部研究派生表、代码、文档与论文），克隆后连同 `.git` 历史亦小于 1 GB。**全库 2,220,249 篇新闻正文**（`articles_full.parquet`，2.4 GiB）无法在无损前提下压进 1 GB（实测 xz -9e 最佳约 1.6 GB），因此作为本仓库 **Release `v1.0-fulltext`** 的分卷资产提供，附 SHA-256 与一键还原脚本。详见 [`docs/DATA_AVAILABILITY.md`](docs/DATA_AVAILABILITY.md)。

---

## 一、获取方式

```bash
# 1) 克隆仓库（工作树约 261 MiB）
git clone https://github.com/daniu-star/mainstream-media-systemic-reform.git
cd mainstream-media-systemic-reform

# 2) 校验全部文件（大小 + SHA-256 + parquet 行数）
python tools/verify_repo.py

# 3) 如需全库 222 万篇正文：下载 Release 分卷并还原（约 2.4 GiB）
gh release download v1.0-fulltext \
  --repo daniu-star/mainstream-media-systemic-reform --dir release_parts
python tools/restore_fulltext.py --parts-dir release_parts --out articles_full.parquet
```

`tools/verify_repo.py` 只依赖 Python 标准库（parquet 行数校验需 `pyarrow`）；`tools/restore_fulltext.py` 同样零第三方依赖，还原后核对 SHA-256 与 2,220,249 行。

## 二、数据一览

| 层级 | 内容 | 位置 | 规模 |
|---|---|---|---|
| 原始索引 | 全库 2,220,249 条刊发记录的标识、日期、媒体、标题、路径、形态（不含正文） | `data/raw/全库索引.csv.xz`（40.3 MiB）与 `全库索引.parquet`（74.5 MiB） | 2,220,249 行 × 6/7 列 |
| 原始统计 | 199 家媒体逐家统计、34 个月逐月统计、采集任务状态、全库总量统计 | `data/raw/` | 见数据字典 |
| 原始规则 | 主题词库（yaml）、主题规则 v6、分层样本 A/B/C/W | `data/raw/主题规则_v6.*`、`lexicon/`、`samples/` | — |
| 原始全库正文 | `articles_full.parquet`：2,220,249 条 × 28 列，含 `body_text` | **Release `v1.0-fulltext`**（11 个分卷，每卷 250 MB） | 2.4 GiB |
| 精简索引 | `raw_index.jsonl.gz`：2,103,982 条历史导出（含 URL） | **Release `v1.0-fulltext`** | 91 MiB |
| 清洗后正文 | 主题筛选 6,716 篇 × 25 列（含全文）、精简版、精确同文组 | `data/filtered/` | 129.8 MiB |
| 研究派生表 | 事件、文档级相关度、知识项、项目登记、别名、检索日志、机构季度面板、供给边、F1—F5 输出、审计与校验 | `data/research/` | 242 文件，13.8 MiB |
| 论文材料 | 论文全文（md/docx）、分稿、图表、图表设计方案、研究样本表 | `data/paper/` | 26 文件，1.2 MiB |
| 代码 | 研究代码与测试（脱敏后的本地路径） | `code/` | 68 文件，0.8 MiB |
| 文档 | 数据字典、编码手册、可得性、伦理与权利、复现、已知缺陷、核验报告 | `docs/` | — |
| 清单元数据 | 文件清单、逐文件 SHA-256、核验结果 | `metadata/` | — |

完整文件清单见 [`metadata/file_inventory.tsv`](metadata/file_inventory.tsv)，机器可读清单见 [`metadata/manifest.json`](metadata/manifest.json)，哈希清单见 [`metadata/SHA256SUMS`](metadata/SHA256SUMS)。

## 三、目录结构

```
.
├── README.md
├── LICENSE                     # 代码：MIT
├── DATA_LICENSE.md             # 数据：CC BY 4.0（元数据与衍生表）+ 新闻正文权利声明
├── CITATION.cff
├── CHANGELOG.md
├── data/
│   ├── raw/                    # 全库索引、统计、规则、样本、媒体池（199 家）
│   ├── filtered/               # 主题筛选 6,716 篇正文（csv + parquet）、去重组
│   ├── fulltext/               # 全库正文 Release 说明与还原方法
│   ├── research/               # 研究派生表：staged/ extract/ f1/ f2–f5/ audit/ validate/ config/
│   └── paper/                  # 论文全文、分稿、图表、图表设计方案
├── code/
│   ├── research/               # 研究代码（ingest → registry → retrieve → extract → validate → F1–F5 → paper）
│   └── tests/                  # 151 项契约测试（pytest）
├── docs/                       # 数据字典、编码手册、伦理与权利、复现、已知缺陷、核验报告
├── metadata/                   # manifest.json、file_inventory.tsv、SHA256SUMS、verification.json
├── tools/                      # restore_fulltext.py、verify_repo.py
└── release_parts/              # （下载后）Release 分卷，不入库
```

## 四、口径要点

- **研究窗口**：2024-01-01 至 2026-10-31；各年统一取 1–10 月，2026 年第四季度截尾于 10 月 31 日。全库无越窗记录。
- **媒体池**：199 家，在库有稿 177 家、无稿 22 家。层级为中央 7、省级 64、市级 128、县级 0（县级融媒体中心未进入媒体池，仅在报道中出现）；层级中 197 家由媒体名录推定、2 家经原始页面核实。形态为报纸 114、网站 57、广播电视 28。区域为东部 56、西部 46、北部 34、中部 30、南部 26、全国 7。
- **主题筛选**：词表 v6（`rules_hash=97ea45dff59acf7e`），6,716 篇；按匹配精度分四层：A 2,677、B 2,803、C 560、W 676（W 为印记词稿，语义最弱，分析中单列或作敏感性）。重复稿按正文 SHA-256 归并为 5,792 组，**保留全部刊发记录**。
- **项目队列**：2024-09-02《广西日报》刊出的第四届中国报业深度融合发展创新案例名单 60 项（内容供给 21、传播建设 17、运营服务 12、数字技术 7、体制机制 3），作为固定队列，不随结果增删。
- **正文抽取**：614 篇（75 家媒体）→ 事件 162 条（13 类事件类型）、文档级相关度 614 行、知识项 230 条（成果类 96、实施类 134）。每条事件与知识项都附逐字引文与字符偏移，可回原 `body_text` 校验（引证命中 162/162、230/230 条在已编码区 220/220）。
- **未知不填零**：未观测记为 null / not_observable，不记为 0；未获奖记 unknown，不推定为未获奖；无日期事件单列（42 条）。
- **降级与证据等级**：五项发现按数据可得性分级——F1 知识项构成 exploratory、F2 认可—采用 descriptive、F3 采用路径 exploratory、F4 供给边 limited、F5 能力面板 feasibility_only。正文中每个数字可追溯至 `data/research/validate/claim_ledger.csv` 的 57 条 claim。

逐项定义见 [`docs/CODEBOOK.md`](docs/CODEBOOK.md)，字段清单见 [`docs/DATA_DICTIONARY.md`](docs/DATA_DICTIONARY.md)。

## 五、五项发现（摘要）

1. **成功的空壳**：230 条知识项中，成果类具体而可迁移性低（均值 1.22，2–3 分占 21/96），实施类可迁移但集中（均值 2.28，2–3 分占 131/134），75 篇含操作细节，62 篇（38.3%）零知识项。不对称在流通侧。
2. **卓越的距离**：162 条事件中自我宣示（publicity）98 条（60.5%）；21 条部署/运行事件中 16 条接收方为申报方自身，具名外部采用为 0；106 项可追踪项目中仅 4 项达到可追踪门槛。
3. **创新的贫困**：30 条采用类事件归为独立实施 12、联合研发 3、持续服务接入 13、不可归类 2；持续服务接入的接收方 13 家中有 10 家为集体（不可枚举）；7 条原创创新全部集中在 1 个项目。
4. **联结的稀薄**：机构—供方候选 18,398 篇 → 规则层 7,476 行 → 方向可辨 404 条 → 去噪 326 行 → 收紧 61 对 → 结构主语规则 7 对 → 可验证供给边 6 条（5 家媒体 × 3 家供方 × 3 个控制集团）。三套规则精确率 0.100 / 0.148 / 0.857。
5. **追赶的悖论**：机构—季度面板 1,158 个可观测单元（177 家 × 11 完整季 = 1,947 格），规则层精确率 2.0%（95% CI 0.6%–7.0%），不足以支撑 U/I 与差距演化的估计，仅作可行性边界报告。

五项发现不可相加：分析单位（知识项 / 项目队列 / 采用事件 / 供给边 / 机构—季度）、分母与证据等级不同。论文全文见 [`data/paper/论文全文_v3.md`](data/paper/论文全文_v3.md)。

## 六、完整性核验

源数据在归档前已逐项核验（详见 [`docs/VERIFICATION_REPORT.md`](docs/VERIFICATION_REPORT.md) 与 [`metadata/verification.json`](metadata/verification.json)）：

- 全库索引 2,220,249 行 = `articles_full.parquet` 2,220,249 行，两向 ID 差集均为 0；
- 全库统计按媒体 199 行合计 2,220,249；按年月 34 行合计 2,220,249；按轨道、层级、大区分别与 `全库总量统计.md` 完全一致；
- 筛选正文 CSV 与 parquet 均 6,716 行、6,716 个唯一 ID、144 家媒体、5,792 个唯一正文哈希，ID 集合完全一致；
- 6,716 条筛选记录的 `body_text` 重算 SHA-256 与 `content_sha256_full` 全部一致（6,716/6,716），且全部存在于 `articles_full.parquet`；
- `documents.parquet` 2,220,249 行，ID 集合与 `articles_full.parquet` 完全一致；
- 研究表行数与账本一致：events 162、doc_level 614、fact_ledger 134、projects 60、aliases 179、peer_cases 98、retrieval_log_v2 4,059、near_dup_clusters 6,716、receiver_org_map 50、p2_pool 614、机构季度面板 2,124 格；
- 仓库内 382 个文件的 SHA-256 记录在 `metadata/SHA256SUMS`，可用 `tools/verify_repo.py` 一键复核。

## 七、已知缺陷与使用限制

公开前发现并披露的源文件问题（详见 [`docs/KNOWN_LIMITATIONS.md`](docs/KNOWN_LIMITATIONS.md)）：

1. 原始交付包中的 `全库统计_按媒体.csv` 表头列序与数据列错位（「站点」列实际位于行末）；本仓库已发布**修正表头版**，原样文件保留于 `data/raw/_as_delivered/`。
2. `抓取任务状态.csv` 逐行合计为 3,500,317（done 2,943,721 / failed 556,579 / pending 17），与原始交付包 README 所记 3,502,433（完成 2,945,798 / 失败 556,615）存在 2,116 条差异；本仓库以 CSV 逐行明细为准，并保留原始表述供对照。
3. 观测覆盖存在时间漂移：月内有稿媒体数从 2024-01 的 98 家降至 2024-06 的 56 家，再升至 2026-10 的 138 家。跨期比较必须控制覆盖，仓库附 `coverage_curve.parquet`。
4. 约 89% 的筛选正文（6,716 篇中）正文完整，未清洗 HTML 残留极少数；`published_at` 缺失率高，时间字段一律以 `publish_date` 为准。
5. 新闻正文版权归原出版单位所有，本仓库仅出于学术研究与可复现目的公开；见 [`docs/ETHICS_AND_RIGHTS.md`](docs/ETHICS_AND_RIGHTS.md)。

## 八、许可与引用

- **代码**（`code/`）：MIT，见 [`LICENSE`](LICENSE)。
- **元数据、统计、派生表与论文**（`data/raw/` 统计与规则、`data/filtered/` 的结构化字段、`data/research/`、`data/paper/`、`docs/`）：CC BY 4.0，见 [`DATA_LICENSE.md`](DATA_LICENSE.md)。
- **新闻正文**（`body_text`）：权利归原出版单位，仅限学术研究使用，不得再分发用于商业目的；详见 `DATA_LICENSE.md` 与 `docs/ETHICS_AND_RIGHTS.md`。
- 引用格式见 [`CITATION.cff`](CITATION.cff)。

## 九、联系与撤回

数据问题、勘误或权利主张请通过 GitHub Issues 联系；如权利人对某条内容提出异议，我们将在核实后从仓库与 Release 中移除相应记录，并在 `CHANGELOG.md` 记录。

**版本**：v1.0（2026-12-16 发布，2026-12-17 完成 Release 上传与核验）。仓库文件 382 个、260.9 MiB，克隆含 `.git` 约 451 MiB；Release `v1.0-fulltext` 共 12 个资产（11 个正文分卷 + 精简索引），见 [Release 页](https://github.com/daniu-star/mainstream-media-systemic-reform/releases/tag/v1.0-fulltext)。