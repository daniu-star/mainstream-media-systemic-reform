# 数据许可与权利声明

本仓库包含三类权利对象，分别适用不同许可：

## 1. 元数据、统计、研究派生表、图表与论文（CC BY 4.0）

以下内容由本项目作者创作，依据 **Creative Commons Attribution 4.0 International (CC BY 4.0)** 许可公开：

- `data/raw/` 中的统计表、规则文件、样本、媒体池元数据（`media_199.csv` 等）；
- `data/filtered/` 中的结构化字段（`tier`、`score`、`terms`、`families`、`matched_fields`、`dup_sha`、`media_id`、`official_name`、`media_type`、`level`、`region`、`province`、`publish_date`、`content_sha256_full` 等）与去重组；
- `data/research/` 全部研究派生表（事件、事实、知识项、项目、别名、检索日志、面板、F1—F5 输出、审计与校验）；
- `data/paper/` 论文、图表、图表设计方案、研究样本表；
- `docs/` 与 `metadata/` 全部文档与清单。

引用时请注明作者、数据版本（v1.0）、仓库地址与许可，并按 `CITATION.cff` 引用。

## 2. 新闻正文与标题（权利归原出版单位）

`body_text`（新闻正文）与标题、URL 等原始内容，**著作权属于原出版单位或原作者**，本项目不主张任何权利。这些内容仅出于学术研究、可复现验证与教学目的随数据公开，使用时须遵守：

- 仅限非商业性的学术研究与教学用途；
- 不得将正文用于训练商业模型、再分发数据库产品或构建商业内容服务；
- 引用或转载单条新闻内容时，须保留原出版单位、标题与发布日期，并遵守原媒体的版权声明；
- 如原出版单位提出异议，按 `docs/ETHICS_AND_RIGHTS.md` 第 5 节处理：核实后从仓库与 Release 中移除对应记录。

## 3. 研究代码（MIT）

`code/` 下全部脚本适用 **MIT License**（见 `LICENSE`）。

## 4. 数据库转储（Release）

`media_crawl_*.dump` 为采集系统数据库备份，其内容由上述第 1、2 类对象构成，分别适用对应条款；其中不含账户、Cookie 或访问凭据。

## 5. 无担保声明

本数据集按"现状"提供，不附带任何明示或默示担保。使用本数据产生的任何分析结论由使用者自行负责；如需引用具体指标，请以 `data/research/validate/claim_ledger.csv` 与论文对应章节为准。
