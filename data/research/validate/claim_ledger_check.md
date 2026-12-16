# claim_ledger 自检报告（T3.4）

> 生成脚本：`outputs/validate/check_claim_ledger.py`；账本：`outputs/validate/claim_ledger.csv`（18 列）。
> 判定规则：账本的 `sample_n` / `denominator` / `estimate` 三列中必须出现来源文件里同一字段的可比值；
> 出现即记为「一致」，并写明来源文件与字段路径；`pending_source` 行不参与数值核对（本来就无值）。


## 1. 与来源文件逐条对账

- 账本行数：**63**；本次可自动比对 **62** 行；不一致 **0** 行。

| claim_id | finding | 来源文件 | 来源字段 | 来源值 | 账本值（三列拼接） | 判定 |
| --- | --- | --- | --- | --- | --- | --- |
| `C-DATA-01` | DATA | `outputs/staged/documents.parquet` | count(*) | 2220249 | 2220249//2,220,249 | 一致 |
| `C-DATA-02` | DATA | `outputs/staged/filtered.parquet` | count(*) | 6716 | 6716/2220249/6,716 | 一致 |
| `C-DATA-03` | DATA | `outputs/staged/filtered.parquet` | count(distinct content_sha256_full) | 5792 | 5792/6716/5,792 | 一致 |
| `C-DATA-04` | DATA | `outputs/staged/filtered.parquet` | count(distinct media_id) | 144 | 144//144 | 一致 |
| `C-DATA-05` | DATA | `outputs/staged/panel/media_map.parquet` | count(*) | 199 | 199//199 | 一致 |
| `C-DATA-06` | DATA | `outputs/staged/panel/publisher_month.parquet` | count(*) | 6766 | 6766//6,766 | 一致 |
| `C-DATA-07` | DATA | `outputs/extract/p2_pool.parquet` | count(*) | 614 | 614//614 | 一致 |
| `C-DATA-08` | DATA | `outputs/staged/events.parquet` | count(*) | 162 | 162//162 | 一致 |
| `C-DATA-09` | DATA | `outputs/staged/fact_ledger.parquet` | count(*) | 134 | 134//134（fact_key 口径 115） | 一致 |
| `C-DATA-10` | DATA | `outputs/validate/contract_report.json` | C1.metric | 1.000 | 162/162/1.000 | 一致 |
| `C-DATA-11` | DATA | `outputs/staged/doc_level.parquet` | group by doc_relevance | 123/39/59/393 | 614//123/39/59/393 | 一致 |
| `C-DATA-12` | DATA | `outputs/validate/receiver_map_summary.json` | n_mapped/n_nonempty | 24/49 | 49/49/24/49 | 一致 |
| `C-DATA-13` | DATA | `outputs/validate/contract_report.json` | summary | 8/8 | 8/8/8/8 | 一致 |
| `C-DATA-23` | DATA | `outputs/staged/panel/coverage_curve.parquet` | n_media_with_doc 2024-01 | 98 | 34/34/2024-01 98；2024-04—08 58/57/56/58/57；谷 | 一致 |
| `C-DATA-24` | DATA | `outputs/validate/pilot_agreement.json` | agreement.n_double_coded_docs | 12 | 12/12/12 篇；一致率 1.000；正例 4；Jaccard 1.000 | 一致 |
| `C-DATA-25` | DATA | `outputs/staged/doc_level.parquet` | count(*) | 614 | 614/614/614 | 一致 |
| `C-DATA-26` | DATA | `outputs/extract/p1_project_tiers.json` | tiers.traceable | 9 | 60/60/21/16/13/10；严格 4；别名 9 | 一致 |
| `C-DATA-27` | DATA | `outputs/staged/documents.parquet` | body_len where publication_id=1951603 | 2,740 | 1/1/2,740 字 | 一致 |
| `C-DATA-28` | DATA | `outputs/staged/panel/media_map.parquet` | level counts | 7/64/128/0 | 199/199/层级 7/64/128/0；形态 114/57/28；区域 56/46/ | 一致 |
| `C-DATA-29` | DATA | `outputs/staged/filtered.parquet` | level counts | 810/3,491/2,415 | 6716/6716/层级 810/3,491/2,415；形态 5,113/839/76 | 一致 |
| `C-DATA-30` | DATA | `outputs/audit/manifest_staged.json` | caliber.main_caliber_rows | 3,203 | 60/60/类别 21/17/12/7/3；可观测性 5/15/40；别名 179；命中 | 一致 |
| `C-DATA-31` | DATA | `outputs/extract/p2_pool.parquet` | media_type counts (join media_map) | 296/187/131 | 614/614/层级 64/383/167；形态 296/187/131；年 115/1 | 一致 |
| `C-DATA-32` | DATA | `outputs/staged/events.parquet` | event_date years | 16/68/21/15 | 162/162/层级 21/120/21；形态 131/24/7；发布年 84/54/2 | 一致 |
| `C-DATA-33` | DATA | `outputs/staged/panel/eligible_org_panel.parquet` | count(*) | 2124 | 2124/2124/2124 格 / 可观测 1158 / 主分析 1947；6 对 × | 一致 |
| `C-F2-01` | F2 | `outputs/F2/events_v2_summary.json` | inputs.n_event_rows_in_ledger | 162 | 162/162/publicity 98 / deployed 13 / signed  | 一致 |
| `C-F2-02` | F2 | `outputs/F2/events_v2_summary.json` | inputs.n_facts | 134 | 134/134/publicity 84 / deployed 11 / onward_ | 一致 |
| `C-F2-03` | F2 | `outputs/F2/events_v2_summary.json` | denominator.n_pairs_event_derived_all | 6 | 6//6（signed_only 6） | 一致 |
| `C-F2-04` | F2 | `outputs/F2/events_v2_summary.json` | denominator.n_pair_months | 156 | 156/6/156 | 一致 |
| `C-F2-05` | F2 | `outputs/F2/events_v2_summary.json` | denominator.observable_share | 0.8333 | 130/156/0.8333 | 一致 |
| `C-F2-06` | F2 | `outputs/F2/events_v2_summary.json` | conclusion.n_facts_named_external_adoption | 0 | 0/134/0 | 一致 |
| `C-F2-07` | F2 | `outputs/F2/events_v2_summary.json` | denominator.n_pair_months_if_risk_starts_at_first_event | 135 | 135/156/135 | 一致 |
| `C-F2-08` | F2 | `outputs/F2/events_v2_summary.json` | monthly.n_facts_undated | 32 | 32/134/32 | 一致 |
| `C-F2-09` | F2 | `outputs/F2/events_v2_summary.json` | composition.rows_by_reception_class (sum) | 162 | 162/162/self 135 / named 16 / collective 10  | 一致 |
| `C-F2-10` | F2 | `outputs/F2/events_v2_summary.json` | project_level.n_traceable_projects | 16 | 16/31/16/31 | 一致 |
| `C-F2-11` | F2 | （无自动比对规则） | — | — | 162|156|not_reported | 人工 |
| `C-F4-01` | F4 | `outputs/F4/provider_edges_r2_stats.json` | candidate_docs | 18398 | 18398//18398 | 一致 |
| `C-F4-02` | F4 | `outputs/F4/network_summary.json` | raw.rows | 7476 | 7476/18398/7476/5394/404/326/148 | 一致 |
| `C-F4-03` | F4 | `outputs/F4/network_summary.json` | raw.precision | 0.1 | 100/100/0.100（10/100；精确 0.1） | 一致 |
| `C-F4-04` | F4 | `outputs/F4/network_summary.json` | r2.precision | 0.1475 | 61/61/0.148（9/61；精确 0.1475） | 一致 |
| `C-F4-05` | F4 | `outputs/F4/network_summary.json` | r3.precision | 0.8571 | 7/7/0.857（6/7；精确 0.8571） | 一致 |
| `C-F4-06` | F4 | `outputs/F4/network_summary.json` | validated_edges.rows | 6 | 6//6 | 一致 |
| `C-F4-07` | F4 | `outputs/F4/network_summary.json` | concentration_indices.computed | false | 6/120/computed=false（不估计） | 一致 |
| `C-F4-08` | F4 | `outputs/F4/edge_precision_stats.json` | sample_size | 100 | 90/100/47/33/7/3 | 一致 |
| `C-F5-01` | F5 | `outputs/F5/panel_v2_summary.json` | panel_shape.rows | 10620 | 10620//10620 | 一致 |
| `C-F5-02` | F5 | `outputs/F5/rule_layer_summary.json` | universe.observed_share | 0.5452 | 1158/2124/0.5452 | 一致 |
| `C-F5-03` | F5 | `outputs/F5/rule_layer_summary.json` | rule_layer.cells_with_any_deploy_evidence | 915 | 915/1158/915（0.7902） | 一致 |
| `C-F5-04` | F5 | `outputs/F5/rule_precision_report.md` | 合计 2/100 | 0.020 | 100/100/0.020 | 一致 |
| `C-F5-05` | F5 | `outputs/F5/rule_precision_report.md` | 分功能 n=20/功能 | 20 | 20/20/0/5/0/0/5% | 一致 |
| `C-F5-06` | F5 | `outputs/F5/panel_v2_summary.json` | panel_shape.orgs | 177 | 177/177/70/22/145/51/160 | 一致 |
| `C-F5-07` | F5 | `outputs/F5/rule_precision_report.md` | 每种设计 n=50 | 50 | 50/50/1/50 + 1/50 | 一致 |
| `C-F5-08` | F5 | `04_运行日志/gate_G2.md` | DEC-10 定级 | feasibility_only | 100/100/feasibility_only；U/I/G 系列 not_report | 一致 |
| `C-F1-01` | F1 | `outputs/F1/f1_pool_meta.json` | n_docs | 162 | 162/162/162（123+39） | 一致 |
| `C-F1-02` | F1 | `outputs/F1/f1_effects.json` | sample.n_items | 230 | 230/162/outcome 96 / implementation 134（合计 2 | 一致 |
| `C-F1-03` | F1 | `outputs/F1/f1_effects.json` | comparison.density_per_10k_chars.outcome | 2.1322 | 230/45.02 万字（全文 450249 字）/密度 成果 2.1322 / 实施  | 一致 |
| `C-F1-04` | F1 | `outputs/F1/f1_effects.json` | project_paired.n_paired_projects | 25 | 25/26/密度差 -3.0453（n=25）；spec 差 0.3925（n=16）； | 一致 |
| `C-F1-05` | F1 | `outputs/F1/f1_effects.json` | comparison.doc_shares.docs_with_howto | 0.463 | 162/162/含成果 0.4012 / 含实施 0.4753 / 含 howto 0. | 一致 |
| `C-F1-06` | F1 | `outputs/F1/effects.md` | §5 不得写 R_t/D_t（无版本配对） | not_estimable | 0/162/not_estimable（main_metric=null） | 一致 |
| `C-F1-07` | F1 | `outputs/F1/f1_effects.json` | integrity.quote_checks | 220/220 | 220/220/220/220（1.000）；区外 10 条 | 一致 |
| `C-F3-01` | F3 | `outputs/F3/paths.json` | sample.n_events | 30 | 30/30/独立 12 / 持续 13 / 联合 3 / 不可归类 2 | 一致 |
| `C-F3-02` | F3 | `outputs/F3/paths.json` | sample.n_fact_groups | 27 | 27/27/独立 10 / 持续 12 / 联合 3 / 不可归类 2 | 一致 |
| `C-F3-03` | F3 | `outputs/F3/paths.json` | sample.events_without_event_date | 16 | 30/30/无日期 16/30；集体接收方 12/30；反例 A 0 例；反例 B 4/ | 一致 |
| `C-F3-04` | F3 | `outputs/F3/paths.json` | counterexamples.B.n_independent_projects | 5 | 5/30/5 个项目；无后续创新 4 个 | 一致 |
| `C-F3-05` | F3 | `outputs/staged/events.parquet` | count(*) evidence_quote like 91家 | 3 | 3/3/91 家 / 86.7%（3 条事件） | 一致 |

## 2. 禁写量清单核对（v3 withdrawn / gate_G2 硬约束 21—23）

| 发现 | 禁止入文的量 | 是否出现在账本 `estimate`/`sample_n`/`denominator` | 是否出现在 `claim_text` | 说明 |
| --- | --- | --- | --- | --- |
| F4 | HHI | 无 | 无 | — |
| F4 | 赫芬达尔 | 无 | 无 | — |
| F4 | 集中度指数 | 无 | 无 | — |
| F4 | CR4 | 无 | 无 | — |
| F4 | CR8 | 无 | 无 | — |
| F4 | 有效供方数 | 无 | 无 | — |
| F4 | 收缩率 | 无 | 无 | — |
| F4 | 份额 | 无 | 无 | — |
| F4 | 市场集中 | 无 | 无 | — |
| F5 | U_it | 无 | 无 | — |
| F5 | I_it | 无 | 无 | — |
| F5 | G_U | 无 | 无 | — |
| F5 | G_I | 无 | 无 | — |
| F5 | ΔG | 无 | C-F5-08 | 仅出现在“不报/不估计”纪律陈述中（非数值） |
| F5 | Gini | 无 | C-F5-08 | 仅出现在“不报/不估计”纪律陈述中（非数值） |
| F5 | 基尼 | 无 | 无 | — |
| F5 | Theil | 无 | C-F5-08 | 仅出现在“不报/不估计”纪律陈述中（非数值） |
| F5 | 泰尔 | 无 | 无 | — |
| F5 | 能力差距指数 | 无 | 无 | — |
| ALL | hazard | 无 | C-F2-11 | — |
| ALL | hazard ratio | 无 | 无 | — |
| ALL | 扩散率 | 无 | C-F2-11 | — |
| ALL | 采用率 | 无 | 无 | — |
| ALL | conversion rate | 无 | 无 | — |
| ALL | survival | 无 | 无 | — |


### F1 三方对账（shard 级 summary 合计 vs effects.json vs 账本）

| 来源 | 文档 | 知识项 | outcome / implementation | 含 howto 文档 | 引证命中率 |
| --- | --- | --- | --- | --- | --- |
| shard1 | 54 | 91 | 39 / 52 | 20 | 1.0 |
| shard2 | 54 | 59 | 27 / 32 | 26 | 1.0 |
| shard3 | 54 | 80 | 30 / 50 | 29 | 1.0 |
| **shard 合计** | 162 | 230 | 96 / 134 | 75 | — |
| **effects.json** | 162 | 230 | 96 / 134 | 75 | — |
| **claim_ledger C-F1-02** | 162 | 230 | outcome 96 / implementation 134（合计 230） | — | — |

**判定：三方一致**。差异规则：若 shard summary 与 effects.json 不一致，以 effects.json 为准（它是逐条 kitems 的聚合结果，shard summary 是各 Agent 自报）；账本以 effects.json 为准。本次 一致：230 = 96+134，含 howto 文档 75/162。


## 3. 覆盖与缺口

| finding | claim 数 | status 分布 | 备注 |
| --- | --- | --- | --- |
| DATA | 24 | confirmed 24 | 数据底座与测量，全部 confirmed |
| F1 | 7 | confirmed 2, exploratory 4, limited 1 | 池口径 confirmed；知识项构成/配对差/保留率 = pending_source（等 effects.md） |
| F2 | 11 | confirmed 8, exploratory 1, limited 2 | descriptive；main_outcome=null、具名外部采用 0 为 limited（不得写成“未发现扩散”） |
| F3 | 5 | exploratory 4, limited 1 | exploratory；30 条采用类事件，禁占比推断 |
| F4 | 8 | limited 8 | limited；6 边禁作比例/份额/集中度/趋势 |
| F5 | 8 | exploratory 2, limited 6 | limited/feasibility_only；只报面板结构与精确率 |

### 待回填（pending_source）

### 必须随数字一起出现的限定语（写作时逐条对照）
- 事实数 134 与 fact_key 口径 115 必须同时出现并说明差异（gate_G2 硬约束 20）。
- `main_outcome=null` 只能写“本语料不具备估计条件”，不得写“未发现扩散/扩散失败”（21）。
- F4 漏斗与 6 条边只能作“可辨性”证据，不得推比例/份额/趋势（22）。
- F5 只允许面板结构（10,620 / 1,158 / 54.52%）与精确率（2.0% [0.6%,7.0%]），U/I/G 系列禁入正文（23）。
- 接收方 unmapped 26 个桶只能写“无法映射”，禁写“未采用”、禁计入分母为 0（24）。
- 时间趋势须附月度活跃媒体数并标注 2024-04—08 低谷（25）。
- 引文必须来自 `staged/events.parquet`、≤120 字、不得改写；claim_only 须写“自称/宣称”（26）。

## 4. 来源文件哈希（对账锚点）
| 文件 | sha256(前16) | 字节 |
| --- | --- | --- |
| `outputs/staged/events.parquet` | `1a1af6243d2629a8` | 68,998 |
| `outputs/staged/fact_ledger.parquet` | `e38017f0846ea1f5` | 35,829 |
| `outputs/staged/doc_level.parquet` | `6732a1cf6aabf4cd` | 39,026 |
| `outputs/staged/receiver_org_map.parquet` | `e8261d25b4eba362` | 15,266 |
| `outputs/F2/events_v2_summary.json` | `c362394a27ee3b38` | 19,378 |
| `outputs/F4/network_summary.json` | `f9c461abd65db760` | 1,385 |
| `outputs/F4/edge_precision_stats.json` | `c621a17e934d7471` | 2,742 |
| `outputs/F5/panel_v2_summary.json` | `90a0535d5b07a201` | 5,391 |
| `outputs/F5/rule_layer_summary.json` | `3f31c8d3368e57d5` | 14,855 |
| `outputs/validate/contract_report.json` | `e2d766ce39d642d9` | 10,773 |
| `outputs/validate/receiver_map_summary.json` | `af9ca272e4e5cbef` | 2,033 |
| `outputs/F1/f1_pool_meta.json` | `44d23014c8f6c13b` | 771 |
| `outputs/F3/paths.json` | `56b4e3dabc5f25d2` | 36,431 |
| `outputs/validate/claim_ledger.csv` | `00966b8dab1f47c7` | 28,581 |
