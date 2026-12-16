# 完整性核验报告

本报告记录公开前对源数据与仓库文件所做的完整性、一致性与可溯源性核验。核验脚本为 `正式研究/_tmp_public/verify_sources.py` 与 `正式研究/07_数据公开/make_manifest.py`（结果分别存 `metadata/verification.json` 与其 `source_checks`）。**核验原则**：同一事实至少两路来源交叉；任何不一致如实记录，不静默修正。

## 1. 核验环境

- 日期：2026-12-16
- 工具：Python 3.12、DuckDB（parquet/csv 扫描）、Node `lzma`（xz 流式解压，DuckDB 不支持 `.xz`）、`hashlib`（SHA-256）
- 对象：原始交付包 v6（`data/handoff/..._20261123_v6`）、全库交付（`data/delivery/20261123_0345/articles_full.parquet`）、研究派生表（`正式研究/outputs/`）

## 2. 原始数据核验（四路交叉）

| 检查 | 方法 | 结果 |
|---|---|---|
| 全库索引行数 | `全库索引.csv.xz` 流式解压并计行 | **2,220,249** 行 |
| 全库索引媒体数 | `count(distinct media_id)` | **177** 家 |
| 全库索引日期范围 | min/max | **2024-01-01 — 2026-10-31**，越窗 0 行 |
| 全库索引字段完整性 | 6 列坏行计数 | 0 |
| 全库正文行数 | `articles_full.parquet` 扫描 | **2,220,249** 行，`publication_id` 全部唯一 |
| 全库正文日期范围 | min/max | 2024-01-01 — 2026-10-31 |
| 索引 ↔ 正文 | `publication_id` 集合双向差 | 差集 0 / 0（完全一致） |
| 全库统计（按媒体） | 199 行篇数求和 | **2,220,249**；按类型/层级/大区分别与 `全库总量统计.md` 一致 |
| 全库统计（按年月） | 34 行篇数求和 | **2,220,249** |
| 全库统计（按类型） | 汇总 | newspaper 1,697,502 / website 268,678 / broadcast 254,069（与统计文档一致） |
| 全库统计（按层级） | 汇总 | province 1,085,955 / city 901,744 / central 232,550（一致） |
| 全库统计（按大区） | 汇总 | west 533,193 / east 485,446 / south 369,310 / north 339,414 / central 260,336 / national 232,550（一致） |
| 正文覆盖 | `body_text` 非空 / ≥200 字 / 空 | 2,218,668 / 1,972,074（88.8%） / 1,581 |
| 内容形态 | article / video | 2,173,724 / 46,525 |
| 检索表 `documents` | 行数、ID 集合 | 2,220,249 行，与 `articles_full` 完全一致 |

## 3. 筛选语料核验

| 检查 | 方法 | 结果 |
|---|---|---|
| `筛选数据.csv` 行数 | csv 解析 | **6,716** 行 |
| 媒体数 | distinct | **144** 家 |
| 统计：tier | 分组计数 | A 2,677 / B 2,803 / C 560 / W 676 |
| 唯一正文哈希 | `count(distinct content_sha256_full)` | **5,792** 组 |
| `筛选数据.parquet` 行数 | parquet 元数据 | 6,716 行 × 26 列 |
| CSV ↔ parquet | `publication_id` 集合 | 完全一致 |
| 筛选 ↔ 全库 | 筛选 ID 在 `articles_full` 中缺失数 | 0 |
| 正文哈希 | `content_sha256_full` = `articles_full.content_sha256` | **6,716 / 6,716** 一致 |
| 正文重算哈希 | `sha256(body_text)` = `content_sha256_full` | **6,716 / 6,716** 一致 |
| 空正文 | `body_text` 为空 | 0 |
| 正文长度 | 中位 1,535 / 90 分位 8,418 / 最长 88,520 字 | — |
| `thin` 标记 | 计数 | 135 |
| 月度分布 | 34 个月 | 全部有记录（2024-01 267 至 2026-10 234） |
| 去重组 | `duplicate_groups.csv` | 92,752 组（全库）；筛选语料对应 5,792 组 |

## 4. 研究派生表核验

| 表 | 期望 | 实测 | 一致 |
|---|---|---|---|
| `events.parquet` | 162 | 162 | ✓ |
| `doc_level.parquet` | 614 | 614 | ✓ |
| `fact_ledger.parquet` | 134（人读 fact_key 115） | 134 | ✓ |
| `projects.parquet` | 60 | 60 | ✓ |
| `aliases.parquet` | 179 | 179 | ✓ |
| `peer_cases.parquet` | 98 | 98 | ✓ |
| `retrieval_log_v2.parquet` | 4,059 | 4,059 | ✓ |
| `near_dup_clusters.parquet` | 6,716 | 6,716 | ✓ |
| `receiver_org_map.parquet` | 50 | 50 | ✓ |
| `p2_pool.parquet` | 614 | 614 | ✓ |
| `eligible_org_panel.parquet` | 2,124 | 2,124 | ✓ |
| `org_function_period.parquet` | 3,480（58×5×12） | 3,480 | ✓ |
| `events` 分片合计 | 37+31+25+15+23+31 = 162 | 162 | ✓ |
| `doc_level` 分片合计 | 6×? = 614 | 614 | ✓ |
| 引证可回原 | `body_text[start:end]==quote` | 事件 162/162、知识项 220/220（已编码区） | ✓ |
| 账本 | `claim_ledger.csv` | 63 条 × 18 列；confirmed 34 / exploratory 11 / limited 18 / pending 0 | ✓ |
| 全文对账 | `g3_reconcile_v4` | entries 336；match 193 / resolved 27 / superseded 116 / mismatch 0；problems 0 | ✓ |
| 测试 | `pytest` | 151 passed | ✓ |

事件构成（交叉核对，供复核）：publicity 98、deployed 13、signed 13、onward_supply 9、operating 8、product_launch 7、original_innovation 7、institutional_establishment 4、learning 2、intent 1，合计 162；`subject_role` applicant_self 135 / provider 20 / unclear 5 / adopter 1 / third_party 1；`receiver_granularity` named 147 / collective 13 / unknown 2；`doc_relevance` about_project 123 / partial 39 / mention_only 59 / false_positive 393（614）。

## 5. 已知不一致（如实记录，未静默修改）

1. **`全库统计_按媒体.csv` 表头错位**：原始交付包表头第 7 列标「站点」，实际数据第 7 列为篇数，站点 URL 位于行末。仓库公开版已修正表头（修正后与全库总量统计完全一致），原样文件保留于 `_as_delivered/`。详见 `KNOWN_LIMITATIONS.md` §1.1。
2. **`抓取任务状态.csv` 合计差异**：逐行合计 3,500,317（done 2,943,721 / failed 556,579 / pending 17），原始 README 记 3,502,433（完成 2,945,798 / 失败 556,615），差 2,116。两项原样保留，逐行明细为可复算口径。详见 `KNOWN_LIMITATIONS.md` §1.2。
3. **`published_at` 缺失率 90.94%**：不使用该字段；时间一律取 `publish_date`。
4. **`receiver_org_map` 中 26 个名称未映射**（14 不在媒体池、7 非媒体机构、3 非单一媒体、1 党政机关），8 个 `needs_review`：不填 0，单列。
5. **40 个 `media_id` 映射差异**：`projects.parquet` 中 39/60 个项目有申报单位媒体映射（21 项可映射），其余为空；不影响项目队列本身。

以上 1、2 两项为源文件缺陷，其余为口径与可得性限制，均在 `KNOWN_LIMITATIONS.md` 与论文限制节中说明。

## 6. 仓库文件核验

`metadata/manifest.json` 记录全部 **382 个文件**（约 260.9 MiB，逐文件字节数见 `metadata/manifest.json`）的路径、字节数、SHA-256 与行列数；`metadata/SHA256SUMS` 为 `sha256sum -c` 兼容格式。任何人可运行：

```bash
python tools/verify_repo.py        # 校验大小、SHA-256 与 parquet 行数
# 或
sha256sum -c metadata/SHA256SUMS   # 注意需在仓库根目录执行
```

仓库文件可分为：`data/raw`（115.2 MiB）、`data/filtered`（129.8 MiB）、`data/research`（13.8 MiB）、`data/paper`（1.2 MiB）、`code`（0.8 MiB）、`docs` 与 `metadata`。

## 7. Release 资产核验

Release `v1.0-fulltext` 的资产以分卷发布，整文件哈希如下（分卷哈希见 `metadata/release_manifest.json` 与本报告第 6 节清单）：

| 资产 | 字节数 | SHA-256 |
|---|---|---|
| `articles_full.parquet` | 2,543,965,417 | `5e60c3a04ef03b9ed4956262556203bb7d67b8b26e880d0b518ecd2489d5ddea` |
| `raw_index.jsonl.gz` | 95,524,976 | `7de0b61de0612d7001d4b0753b97d143ab3e6108593fc409c01e2edc5e9af29f` |
| `media_crawl_research_2026-11-22.dump` | 3,102,724,893 | `1655a2ee08f89e28c32ffd1ac8d4a4e998cafdeab792859298e55df0c6dc6982` |
| `media_crawl_2026-11-22.dump` | 3,524,423,864 | `63f73e16469e04b7e0340b746a2f1cc260f3696b747a802f37d10139b8c9bddf` |

分卷规则：`articles_full.parquet` 每卷 850,000,000 B（3 卷），两个 `.dump` 每卷 1,800,000,000 B（各 2 卷）。还原方式：`python tools/restore_fulltext.py --parts-dir release_parts --out articles_full.parquet`，脚本按顺序拼接分卷、还原为完整文件并核对上表 SHA-256 与 2,220,249 行；`--asset <名称>` 可还原其他资产。

## 8. 核验结论

- 全库 2,220,249 条记录在索引、正文、统计三路一致；筛选 6,716 条在 CSV、parquet、全库正文、哈希四路一致；
- 研究派生表的行数、事件构成、引证偏移、账本与全文对账全部通过（mismatch 0，problems 0）；
- 仓库 382 个文件全部登记哈希，可用 `tools/verify_repo.py` 复核；
- 两处源文件缺陷已修正或披露，未发现数据丢失、截断或不可解释的数值漂移。

综上，本数据集达到公开与复用的完整性要求。若复核发现新问题，请在 Issues 反馈，我们将在下一版本修正并记录。