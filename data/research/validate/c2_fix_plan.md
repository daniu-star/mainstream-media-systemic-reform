# C2 / C3 契约违规定位与处置计划

生成时间：2026-11-24 19:15（Asia/Shanghai）
责任 Agent：validation（task-22）
输入：`outputs/extract/events_shard{1,2,3,4}.jsonl`（108 行，shard 5/6 未到）、`doc_level_shard{1,2,3,4}.jsonl`（409 行）、`p2_pool.parquet`、`documents.parquet`
输出：`outputs/staged/{events,doc_level,fact_ledger}.parquet`、`outputs/validate/{contract_report.json,recite_failures.csv}`、`outputs/F2/events_v2_summary.json`

> 本文件回答 lead 的两个问题：**C2 的 89 条 violation 到底是什么**、以及**哪些要回抽取 Agent 修、哪些是校验器自己错**。
> 结论先行：**C2 的 89 条全部是校验器缺陷（已修，重跑后归零）**；重跑后浮现 **9 条真实产出违规（adoption_mode 空值）** 与 **6 条 fact_key 冲突**，这两类是数据缺陷，需要回抽取端。

---

## 1. 定位：C2 那 89 条是什么

### 1.1 复现（修前）

`ledger_schema.normalize_event()` 用下面这行判断"核心字段缺失"：

```python
if rec.get(f) in (None, "", [], {}):   # 旧写法
    missing.append(f)
```

Python 的 `in` 对 tuple 做的是**相等比较**，而 `[] == []` 为真 → **只要某行 `adoption_mode` 是空列表 `[]`，就会被判成"核心字段缺失"**。

修前 93 行里 `adoption_mode == []` 的行恰好是 89 行，于是产生 89 条 `missing_core_field`，每条 missing 数为 1。

三条样例（`event_id` → 被判缺失的字段）：

| event_id | 缺失字段 | 实际值 |
| --- | --- | --- |
| `P28-1416027-E1` | `adoption_mode` | `[]`（publicity，无采用含义） |
| `P35-466529-E1` | `adoption_mode` | `[]`（publicity） |
| `P35-466529-E2` | `adoption_mode` | `[]`（deployed 之外的 publicity） |

### 1.2 排除 lead 的三个假设（逐个实证）

| 字段 | 实测 | 结论 |
| --- | --- | --- |
| `direction` | null = **0 / 93**，取值 `unclear` 48、`joint` 24、`provider_to_receiver` 21 | **不是它**，v1.1 的方向字段填得完整 |
| `event_subtype` | null = 83 / 93，仅采用类 10 行有值（system_launch 5、platform_access 4、function_online 1） | **符合规范**（§1.1 约定仅 deployed/operating 填），不是缺失 |
| `date_range` | null = 91 / 93，仅 2 行有值 | **符合规范**（R15：仅区间事件填），不是缺失 |
| `adoption_mode` | `[]` 89 行、`module` 2、`content_cooperation` 2 | **就是它** |

### 1.3 为什么报告里同时出现 `has_all_24_fields: true` 与 89 条 `missing_core_field`

两者说的不是同一层：`has_all_24_fields` 检查的是**列是否存在**（parquet 有 24 列 → true），`missing_core_field` 检查的是**逐行取值是否为空**。修前"逐行为空"的判定被上面的相等比较污染，于是列齐但每行都被判空，两句看起来自相矛盾。修后 `missing_core_field` = 0。

---

## 2. 校验规则修正说明（可追溯）

| 位置 | 修正 | 理由 |
| --- | --- | --- |
| `code/ledger_schema.py::normalize_event` | 缺失判定改为 `v is None or (isinstance(v, str) and not v.strip())`，**空列表不再算缺失** | `adoption_mode=[]` 对非采用类事件（publicity/signed/learning…）是合法值；`[] in (…, [], {})` 是相等比较，会把每一行都判缺失 |
| `code/validate_facts.py::C2` | 新增产出侧真违规 `adoption_mode_empty_on_adoption_type`：**deployed/operating 的 adoption_mode 为空列表才违规**；非采用类的空列表只记为信息量 `n_adoption_mode_empty` | §1.1 的 6 个值里含 `none`；采用类事件的形态是 F3 `path_type` 的输入，留空等于让下游猜 |
| `code/validate_facts.py::C2` | detail 增加 `by_issue` 全量分布 | 旧报告只给前 20 条明细，89 条 violation 只能看到 `missing_core_field`，无法判断构成 |
| `code/validate_facts.py::C7` | 由"出现 claim_only 即 fail"改为"**计数口径**检查"：claim_only 行**允许存在**（R8 明确允许 original_innovation + claim_only），但必须在 `notes` 写明是宣称、且从 `I_it` 计数中排除；只有"claim_only 无 notes"或"同一事实混用 claim_only 与逐字证据"才 fail | 旧实现把规范允许的标注方式判成违规，属过度严格；R8 禁的是把宣称计入创新计数，不是禁止标注 |
| `code/validate_facts.py::C3` | 新增 `fact_key_conflict_same_quote`：同一段逐字引证（前 60 字归一化后相同）出现在不同 `fact_key` 下即违规 | R14 要求同一事实共用 `fact_key`；命名不统一会让 F2/F5 的去重失效（同一事实被当两条独立采用） |

**账本口径未变**：没有为过门往事件里填任何假值；`adoption_mode=[]` 原样保留，只是不再被误判为"缺失"。修正前后的 `contract_report.json`、`ledger_build_report.json` 都在 git 工作区可 diff。

---

## 3. 需要回抽取端修的真实缺陷（shard 1—4，共 21 行）

### 3.1 C2：采用类事件的 `adoption_mode` 为空（9 行）

规则：§1.1 `adoption_mode` 六值（full_system / module / content_cooperation / training / consulting / none）；deployed、operating 必须给出具体形态，无法判定时写 `none` 并说明依据。

| # | event_id | event_type | 所在 shard | 处置 |
| --- | --- | --- | --- | --- |
| 1 | `P58-2175599-E1` | deployed | shard1 | 补 `adoption_mode`（原文"上线/接入"对应 full_system 或 platform_access） |
| 2 | `P35-372929-E2` | deployed | shard1 | 同上 |
| 3 | `P05-1952576-E1` | deployed | shard1 | 同上 |
| 4 | `P58-1482217-E2` | deployed | shard3 | 同上 |
| 5 | `P58-1482217-E3` | operating | shard3 | 补 operating 的形态（持续服务→full_system/module） |
| 6 | `P58-2002136-E3` | operating | shard3 | 同上 |
| 7 | `P12-634177-E2` | operating | shard2 | 同上 |
| 8 | `P26-312266-E1` | operating | shard3 | 同上 |
| 9 | `P02-377675-E1` | deployed | shard1 | 同上 |

### 3.2 C3：同一事实被不同 shard 起了不同 `fact_key`（6 组，15 行）

这是**跨 shard 命名不统一**（每个抽取 Agent 自造了前缀），不是同一 shard 内的重复。后果：F2 的"同项目同机构取首次"、F5 的 `I_it` 计数都会把同一事实算两次。

| # | 引证开头（前 40 字） | 冲突的 fact_key | 涉及 event_id | 处置 |
| --- | --- | --- | --- | --- |
| 1 | 2023年3月，整合升级"媒立方""天目云""中国蓝云"等既有平台优势构建的技术 | `cb_tianmulan_launch_2023` / `cbdd_tianmu_2023` | `P58-1482217-E2`、`P58-2175599-E1` | 统一为 `cbdd_tianmu_2023` |
| 2 | 《理响青年》、"蔷薇"全时传播审读监测服务体系、厢遇全媒… | `p26_case4_2024` / `p40_case4_2024` / `p41_case4_2024` | `P26-378967-E1`、`P40-378967-E1`、`P41-378967-E1` | **同一文档同一引证被拆给 3 个项目**：引证应各自截取本项目段落，不能共用一条整段 |
| 3 | 其中，重庆日报报业集团"重庆日报理论视频栏目《理响青年》… | 同上 | `P26-311836-E1`、`P40-311836-E1`、`P41-311836-E1` | 同上 |
| 4 | 奖次：三等奖 项目：重大主题报道 作品标题：现代化中国"画"… | `modernchina_award_2024` / `xdh_cnja_2024` | `P35-352921-E1`、`P35-353019-E1` | 统一目录型 fact_key（建议 `cnja34_award_2024`） |
| 5 | 截至2025年6月，这张纵横贯通的"智慧网"已成功吸纳91家主流媒体加入… | `cb_net_91media_2025` / `cbdd_net91_2025` | `P58-1482217-E3`、`P58-2175599-E3` | 统一为 `cbdd_net91_2025` |
| 6 | 重报集团对"'蔷薇'全时传播审读监测服务体系""厢遇全媒体服务平台"… | `qiangwei_iterate_2026` / `xiangyu_iterate_2026` | `P40-514457-E1`、`P41-514457-E1` | 一条引证覆盖多个项目 → 拆引证或明确主项目 |

> 第 2/3/6 组是"**一条引证覆盖多项目**"（引证合法但过粗），第 1/4/5 组是"**同一事实两个名字**"。两类都建议在 v1.2 规范里落一条：`fact_key` 采用 `<项目简称>_<事件主题>_<年份>` 且**由 shard 协调人统一分配**，或增加 `fact_group_key = 归一化引证哈希` 作为去重兜底键。

---

## 4. 当前账本口径与"可信条数"

- 事件原始行 **108**（shard 1—4；shard 5/6 未到）
- 引证回原文核验：**108/108 命中（命中率 1.000）**，`recite_failures.csv` 为空
- `doc_level` 409 行（101+102+103+103），`n_events` 与事件文件逐篇对齐，0 处不一致
- 事实账本（按 `fact_key` 聚合）**86 个事实**
- 被契约点名的行 **21 行**（C2 9 + C3 15，去重后 21）→ **当前可视为"契约洁净"的行 87 / 108（80.6%）**
- 接收方性质：self 83 / named 16 / collective 8 / unknown 1；**具名外部接收的采用事实仅 1 条**，故 F2 `main_outcome = null`（与 P1 结论一致）

> 注意：以上是 **shard 1—4 的部分口径**。shard 5/6 到位后必须重跑 `build_ledger.py → validate_facts.py → f2/track_events_v2.py`（三条命令幂等），不得用当前数字下 G2 结论。

## 5. F2 v2 复算是否已开始

**已开始并已产出**（第 3 项交付物完成）：

- `outputs/F2/events_v2_summary.json`：`f2_status = descriptive_only`，`forbidden_outputs`（hazard/hazard_ratio/diffusion/diffusion_rate/conversion_rate/survival/adoption_rate）全部标注 `not_reported`，`main_outcome = null`
- 事件阶梯（事实口径）：publicity 49 / learning 2 / intent 1 / signed 4 / deployed 7 / operating 4 / onward_supply 7 / product_launch 6 / institutional_establishment 2；其中"deployed 或 operating"事实 11 个，`signed_only` 4 个
- pair-month 分母：`n_pairs = 0`、`n_pair_months = 0`、`observable_share = null`，原因写明 **receiver_media_id 全为 null（108/108）+ 9 个接收方名未能映射到 `media_map.official_name`**；日历表 199 媒体 × 34 月（6,766 行）已接入，`out_of_library` 748 个 pair-month 单列不可观测、未填 0
- 无日期事实 25 个单列 `n_facts_undated`（R15：不按 0 或发布月回填）
- `outputs/F2/events_by_month.csv`：按月事实数 + 各阶梯计数

## 6. 给 lead 的处置建议

1. **C2 的 89 条不必派回**：那是我的校验器 bug，已修并重跑归零，修正说明见 §2。
2. **要派回的只有 21 行**：C2 的 9 行（补 `adoption_mode`）+ C3 的 15 行（统一 `fact_key` / 拆细引证），去重 21 行，按 shard 分布 shard1 8、shard2 3、shard3 8、shard4 2。
3. **shard 5/6 未到前，G2 只能出"部分账本 + 待补口径"**；`contract_report.json` 的 `overall` 在 21 行修完前应为 `fail`，不建议为了门禁把它改成 pass。
4. **F4 降级能力已预留**：`evidence_tier` 已进账本（self_rnd_verbatim / joint_rnd / claim_only / unknown），F4 若触发 DG-F4-2，只需按 `evidence_tier` 过滤边即可降级，无需重抽。

---

## 4.1 fact_key 冲突 6 组在 v1.2 下的期望结果（Lead m00576 ② 指定）

v1.2 去重规则：`fact_group_key`（归一化引证 sha1 前 12）= 同一事实的硬主键；`fact_key` 只是人读标签。**期望**：同一事实的多个标签合并到同一事实行（`fact_keys` 列表保留全部标签）；同一标签横跨多个引证组 → 记 `same_key_diff_quote`，报 QA 不合并。

| 原始冲突组（shard1—4 阶段） | v1.2 现状（shard1—6 全量） | 期望/处置 |
| --- | --- | --- |
| `cb_tianmulan_launch_2023` / `cbdd_tianmu_2023`（P58-1482217-E2、P58-2175599-E1） | **已合并为 1 个事实**（`fact_group_key=06babfe3c388`，2 条证据，`fact_keys` 保留两个标签） | 合并正确；命名统一后可只留 `cb_tianmulan_launch_2023` |
| `p26_case4_2024` / `p40_case4_2024` / `p41_case4_2024` | 仍为 **3 个 fact_key × 2—3 个引证组**（`same_key_diff_quote`），未合并 | 三条是不同申报单位的"第四届创新案例"，**不应合并**；但每组内同名跨引证应统一引证或统一 fact_key（待抽取端） |
| `modernchina_award_2024` / `xdh_cnja_2024` | **2 个引证组未合并**（`3f4e060ff832`、`33cc77e8c825`），且分属两个 fact_key | 同一获奖事实的多篇转载：v1.2 下按引证分组不合并是**符合规则**的；F1 用 content_sha256 剔除转载，F2/F5 事实计数需接受"同一事实多次上榜" |
| `cb_net_91media_2025` / `cbdd_net91_2025` | **已合并为 1 个事实**（`17e9bdc42be4`，2 条证据），但两行类型分别是 `onward_supply` 与 `operating` → `mixed_types` | 合并正确；**类型冲突需抽取端按 R6 择一**（本账本 `event_type_primary` 暂取 operating） |
| `qiangwei_iterate_2026` / `xiangyu_iterate_2026` | **已合并为 1 个事实**（`04d3497ed111`，2 条证据，publicity） | 合并正确；同一迭代事实两套项目缩写，统一命名即可 |
| `cb_model_release_2023`（3 引证组） | 事实 `9a6406e2eb58` 合并了 `cb_model_release_2023` + `cbdd_model_claim_2025`；另有 2 个独立引证组仍挂 `cb_model_release_2023` → `same_key_diff_quote` | 发布/上线/自主研发是不同事实，**不应硬合并**；建议抽取端把"发布"与"自研宣称"拆成两个 fact_key |

**汇总**：v1.2 后 C3 已 **0 fail**；剩余 `same_key_diff_quote` 19 个 fact_key / 40 个事实属 QA 项（见 `contract_report.md` C3 qa 段），`same_fact_diff_key` 7 个事实、`mixed_types` 1 个事实、`claim_only_on_innovation` 1 个事实。这些不阻塞 G2（账本主键一致、引证 100%），但 P2 前应由抽取端统一命名并把 `same_key_diff_quote` 降到 0。
