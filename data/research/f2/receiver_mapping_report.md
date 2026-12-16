# 接收方机构 → media_map 映射报告（F2 分母修复，task-22 追加项 ④）

生成脚本：`正式研究/code/resolve_receivers.py`；汇总数据：`正式研究/outputs/validate/receiver_map_summary.json`；
映射表：`正式研究/outputs/staged/receiver_org_map.parquet`；F2 可报项：`正式研究/outputs/F2/events_v2_summary.json`。
数据口径：shard 1—4 已落盘的 **108 行 / 86 事实 / 409 篇 doc_level**（shard 5—6 未到，故本报告为**部分口径**，数字随 shard 到齐复跑更新）。

## 1. 问题

事件账本 `events.parquet` 的 `receiver_media_id` 由抽取 Agent 直接填写，但抽取端没有机构名→媒体 ID 映射表，**108/108 行全为 null**。F2 的 pair-month 分母依赖该字段：

- `n_pairs = 0` → `n_pair_months = 0` → `observable_share = null`；
- 无法把「具名外部接收机构」与 199 家可观测媒体对齐，因而无法判断某次采用是否落在可观测面板内。

根因**不在抽取 Agent**（他们无权访问 `panel/media_map.parquet`），属于账本层缺失的派生映射。

## 2. 方法（可复算，不猜）

1. 从账本取**去重后的接收方名称清单**：41 个非空名称 + 11 行无名称（collective / unknown / 自述稿）。
2. `rapidfuzz.token_set_ratio` 对 `media_map.official_name`（199 家）打分，仅作为**证据与初筛**：
   - ≥90 自动通过（本次 0 条）；
   - 70—90 进人工复核清单（本次 3 条：`盐阜大众报报业集团` 71.4、`江西日报社` 88.9、`西藏日报社` 88.9）；
   - <70 一律人工判读，判不了即 `unmapped` 并写原因。
3. **最终 decision 由 `CURATED` 常量逐条人工判定**，脚本对清单做全覆盖断言：出现清单外的新名称会直接报错退出，不会静默漏判（shard 5—6 到齐后重跑可强制复核新增机构）。
4. 区分「同一媒体」与「同集团 / 同城市」：后者一律带 `approximation` 级别与 `needs_review` 标记，F2 可做敏感性剔除。
5. 重复 `official_name`（`北京日报` 在 media_map 有两行，其中一行 `out_of_library`）：优先取 `in_library=True` 且 `n_docs_total` 大者，并记入 `duplicate_official_names_in_media_map`。

## 3. 结果

| 指标 | 值 |
|---|---|
| 接收方名称（非空） | 41 |
| 映射成功 | **21 / 41 = 51.2%** |
| unmapped | 21（含无名称行共 42 行） |
| `publisher_group_to_outlet`（报社/报业集团→主报） | 17 |
| `subsidiary_of_group`（集团子公司→集团主报） | 3（全部 needs_review） |
| `city_media_center_to_outlet`（市级融媒体中心→同城主报） | 1（needs_review） |
| needs_review 合计 | 8 |

账本行级配对分类（互斥口径，108 行）：

| pair_class | 行数 | 处置 |
|---|---:|---|
| `self`（接收方=申报方自身/同一申报主体） | 73 | 不进 F2 风险集（CE-F2-4） |
| `same_group`（同集团但不同主体，如 P41 都市热报 vs 重庆日报） | 3 | 不进风险集（CE-F2-4） |
| `external`（具名外部媒体，已解析） | **7** | 建 pair |
| `unresolved`（`named` 但 media_map 无对应媒体，或 collective/unknown） | 25 | **单列，不填 0** |
| 无接收方名称 | 11 | 不建 pair（R12） |

## 4. 逐条判例（关键的 6 个外部媒体 + 排除项）

**外部接收方（F2 风险集内，P58 战略合作签约 1 批次）**

| 原始名称 | 映射 | method / approximation | 依据 |
|---|---|---|---|
| 江西日报社 | 江西日报 `m9r9_jiangxi-daily` | `manual_publisher_rule` / `publisher_group_to_outlet` | 「日报社」即该报出版主体，score 88.9 |
| 西藏日报社 | 西藏日报 `m18a217821e09` | 同上，score 88.9 | 同上 |
| 宁波日报报业集团 | 宁波日报 `m9r9_ningbo_ribao` | 同上 | 集团主报=宁波日报 |
| 盐阜大众报报业集团 | 盐阜大众报 `m9r9_yanfu_dazhongbao` | 同上，score 71.4 | 集团以主报命名 |
| 阜阳市融媒体中心 | 阜阳日报 `m5e3b05a1869d` | `manual_media_center_rule` / `city_media_center_to_outlet`，**needs_review** | 市级融媒体中心整合阜阳日报社等，同城同源但非同一法人 |
| 安徽日报报业集团 | 安徽日报 `m6ec70b8ed6a8` | `manual_publisher_rule` | 集团主报=安徽日报 |

**同集团 / 自身（不进 F2 风险集）**

- `P41` 的 3 行：申报方是「都市热报社」（重庆日报报业集团旗下），事件主体写成集团。`APPLICANT_FAMILY_MEDIA` 把 P41 的集团主报定为重庆日报，这 3 行判 `same_group`（否则会错误产生 P41×重庆日报的假 pair）。
- `P35-466529-E2` 接收方填「广州日报报业集团」，解析为 `广州日报 m5349a811107c`，**恰等于 P35 的 `applicant_media_id`** → `self`。这条在 v1 账本里被算作「具名外部采用」（`n_facts_named_external_adoption=1`），实际是**申报方上线自有客户端活动**，并非跨机构采用；映射后已更正为 0。
- `都市热报社`、`江苏扬子晚报有限公司`、`江苏新华报业传媒集团有限公司` 等按申报方名称直接判 self。

**unmapped（绝不造代理）**

- `not_in_panel`（12）：`都市热报社`、`江苏扬子晚报有限公司`、`新疆日报社（新疆报业传媒集团）`、`解放军新闻传播中心`（媒体池「解放日报」是上海市委机关报，不同机构）、`中央纪委国家监委新闻传播中心`、`中国矿业报社`、`贵阳日报传媒集团`、`湖州市新闻传媒中心`、`南京报业传媒集团`、`哈尔滨日报社`（池内仅有同集团网站「哈尔滨新闻网」，不是同一媒体）、`昆明都市时报传媒有限责任公司`、`崇阳县融媒体中心`（县级）。
- `not_media`（7）：`传播大脑科技（浙江）股份有限公司`、`顶端传媒科技（河南）有限公司`、`新华移动`、`趣看科技`、`杭州凡闻科技`、`飞猪`、`支付宝`——技术公司/平台，不属媒体本体，不进 F2 媒介面板。
- `bad_receiver`（1，**抽取缺陷，需回抽取端修**）：`P43-1582211-E1` 接收方被填成到访的省委书记个人「中共吉林省委（景俊海）」而非机构，违反 R5「receiver 必须是机构」。本报告只记录不改源文件。

## 5. 对 F2 可报项的影响

| 指标 | 修复前 | 修复后 |
|---|---|---|
| `n_pairs` | 0 | **6**（全部 P58×具名外部媒体） |
| `n_pairs_with_adoption_event` | 0 | **0**（6 个 pair 全部只有 signed，无 deployed/operating） |
| `n_pair_months`（D0→2026-10，26 个月） | 0 | **156** |
| `n_pair_months_observable_with_doc` / `no_doc` | — | 54 / 76 |
| `n_pair_months_unobservable_out_of_library` | — | **26**（阜阳市融媒体中心→阜阳日报，该媒体 `coverage_flag=out_of_library`，整段不可观测） |
| `observable_share` | null | **0.8333**（130/156） |
| `n_facts_named_external_adoption` | 1（误算） | **0** |
| `main_outcome` | null | **null（不变）** |

**结论：`main_outcome` 仍为 null，F2 仍只能报 descriptive。** 修复解决的是"分母不存在"的技术问题，**不能凭空创造采用事件**：6 个外部 pair 全部停留在 signed，没有任何一个解析到「外部媒体上线/运行传播大脑」的事实。这与 P1 审计（`qa_report.md` §4.1：deployed+operating 16 条无一具名外部接收机构）以及 gate_G1 C4（F2 定级 descriptive）一致，应当写进 G2 决议而不是被这张表"修好"。

敏感性口径：
- pair 自 D0 起算为**主口径**（156 pair-month）；若改按「首个事件月份起算」为 **135** pair-month。两者都只作描述，不做 hazard。
- 6 个 pair 中 2 个带 `needs_review`（西藏传媒集团代理、阜阳市融媒体中心代理）；剔除后为 **5 pair / 130 pair-month**（其中 26 个不可观测 → 可观测 104）。

## 6. 纪律声明

- `unmapped` 一律单列计数，**绝不当 0**，也不为对不上 media_map 的机构编造代理 ID；
- 只新增派生列（`receiver_media_id_resolved`、`receiver_match_*`、`receiver_pair_class`、`receiver_self_basis`），**未修改任何 `outputs/extract/*.jsonl`**；
- 新增字段同时回填 `fact_ledger.parquet`（`receiver_media_ids` / `receiver_media_ids_self` / `n_receiver_resolved_external` / `n_receiver_unresolved`）；
- 复跑命令：`PYTHONUTF8=1 ../.venv/Scripts/python.exe code/resolve_receivers.py && PYTHONUTF8=1 ../.venv/Scripts/python.exe code/f2/track_events_v2.py`。

## 7. 遗留与需裁决

1. `P43-1582211-E1` 的 `bad_receiver` 需抽取端改（receiver 应为「吉林日报社」或记 third_party），本账本不硬修。
2. shard 5—6 到齐后，若出现清单外的新接收方名称，脚本会**报错阻止复跑**，需补 `CURATED` 后再跑（这是刻意设计，防止新 shard 静默漏判）。
3. `same_group` 判定目前依赖 `APPLICANT_FAMILY_MEDIA`（仅 P41 一条人工规则）。P2 全量跑完后，申报方为集团下属单位的情形会更多，建议把「申报方法人 → 集团主报」做成配置表（`config/` 属 Lead/研究设计域，需 Lead 拍板）。

---

## 8. 全 6 shard 口径（G2 最终账本，shard 1—6 到齐）

> 本节替代 §3 的 shard1—4 部分口径数字；§3—§5 保留为过程记录。

- **账本**：162 事件 / 614 doc_level / 134 事实；接收方名称去重 **50 个桶**（49 个非空 + 1 个空值桶）。
- **映射**：`n_mapped = 24 / 49 = 48.98%`；`n_unmapped = 26`；`n_needs_review = 8`（近似映射：集团→主报、子公司→母报、市级媒体中心→日报）。
- **unmapped 理由分布**：`unmapped_not_in_panel` 14（地市级报社/融媒体中心不在 199 家面板）、`unmapped_not_media` 7（技术公司/平台/报社内设部门）、`unmapped_not_single_outlet` 3（上海报业集团、深圳报业集团、羊城晚报报业集团——多主报或池内仅同集团网站）、`unmapped_party_gov_body` 1（中共吉林省委）。
- **行级 pair 分类**：`self` 123 / `external` 7 / `same_group` 3 / `unresolved` 29 / 无名称 15。
- **外部 pair**：6 个不同外部媒体、**6 个 project×媒体 pair，全部为 P58 战略合作 signed**（江西日报、西藏日报、宁波日报、盐阜大众报、阜阳日报、安徽日报）；`n_pairs_with_adoption_event = 0`。
- **事实级**：`n_facts_with_external_resolved_receiver = 3`、`n_facts_with_unresolved_receiver = 51`、`n_facts_named_external_adoption = 0`。
- **对 F2 的影响**：pair-month 分母 156（6×26）；可观测 54 有稿 + 76 无稿、不可观测 26（阜阳日报整段 out_of_library）；`observable_share = 0.8333`；`main_outcome = null`。
- **纪律**：unmapped / 无名 / collective 全部单列，不填入分母、不当 0、不造代理；`receiver_media_id_resolved` 是派生列，抽取源文件未改。
- **新增清单外名称**（shard5/6 带来，已逐条判并写入 `CURATED` 全集断言）：中共吉林省委（party_gov_body）、海南日报报业集团（海南日报有限责任公司）、重庆日报报业集团重庆传媒审读监测中心、重庆日报报业集团（都市热报社）、顶端传媒科技（河南）有限公司、中国矿业报社、中央纪委国家监委新闻传播中心、崇阳县融媒体中心、湖州市新闻传媒中心、昆明都市时报传媒有限责任公司、都市热报社、新疆日报社（新疆报业传媒集团）、支付宝、飞猪、新华移动、趣看科技、杭州凡闻科技。
