# P1 事件账本语义适当性审计报告（Validation / task-10 / R10）

- 审计对象：`正式研究/outputs/extract/events_shard{1,2,3}.jsonl` 全部 **51 条**主场事件（32 篇文档）
- 审计对象版本：`EXTRACTION_SPEC_v1.md`（95 行，冻结口径）；`summary_shard{1,2,3}.json`；`review_shard*_by_shard*.jsonl`（5 条复核事件）
- 审计人：teammate `validation`；审计时间 2026-11-24
- 产出：`qa_sample.csv`（20 条判定，UTF-8 无 BOM）、`qa_sample_select.py` / `qa_sample_select.json`（抽样可复算）、`qa_build_context.py` / `qa_ctx/*.md`（脱敏上下文包）、`qa_verdicts_independent.json`（先判后看 notes 的原始判定）、`qa_stats.json`（计数/比率/Wilson CI/外推）
- **一句话结论**：机械质量（引证、枚举、event_id 唯一）无瑕，但**语义适当性不达标**——20 条抽检中假阳性 2 条（10.0%）、类型判错 4 条（20.0%，门槛 ≤10%）、主体/方向错 2 条（10.0%）、日期错 1 条（5.0%）；更关键的是 **51 条事件中可落入"项目×接收机构"pair 口径的仅 5 条，且全部停在 signed 阶梯，deployed/operating 的 main_outcome 事件为 0 条**。建议 **G1 判"需先修规范并重抽，不得直接进 P2 全量"**。

---

## 0. 判定口径与抽样（可复算）

### 0.1 判定五分类（本报告自定，先于任何 Agent notes）

判定前只看"被审计的声明字段 + 原文上下文"，**刻意不看 `notes`/`confidence`**（`qa_build_context.py` 不写这两列，避免锚定）。五类定义：

| 判定 | 定义 | 是否计入"类型错" | 是否计入"假阳性" |
| --- | --- | --- | --- |
| `accept` | 事件真实、类型正确、主体/方向/日期与原文相符（可附使用注意） | 否 | 否 |
| `false_positive` | 该事实按规范不应被抽出（泛泛提及/无类型可归/非事件） | 否 | **是** |
| `type_wrong` | 事件真实，但 `event_type` 与 §2 定义/§3 硬规则冲突，且存在更合适的类型 | **是** | 否 |
| `subject_wrong` | 类型可接受，但 receiver/provider/方向编码错误或该填不填 | 否 | 否 |
| `date_wrong` | 事件真实，但 `event_date` 取错（快照月/转载日/时序倒置） | 否 | 否 |
| `unsure` | 证据不足以判定（**计入分母**，本样本为 0） | 否 | 否 |

判定证据：每条引原文 `evidence_quote`（≤200 字，`qa_sample.csv` 第 7 列）；上下文取 `[quote_char_start-1500, quote_char_end+1500]`（`qa_ctx/E*.md`）。机械校验：**20/20 满足 `body_text[start:end]==evidence_quote`**（无 `quote_wrong`）。

### 0.2 抽样规则（写死在 `qa_sample_select.py`）

1. **抽样框**：3 个 shard 的 51 条主场事件全量（不抽文档、抽事件）。
2. **分层**：按 `event_type` 分层；配额 `publicity 5 / deployed 5 / operating 2 / onward_supply 2 / signed 2 / learning 2 / original_innovation 1 / 其余 1 = 20`。
3. **回填规则（脚注）**：帐本中 `intent / self_configured / independent_redevelopment / ended` 四类**实测为 0 条**，"其余"层不可抽；按"最大层优先"把该 1 个名额回填给 `publicity`（→ 6 条），**总数仍为 20**。该回填使 publicity 层抽样率 6/21=28.6%，略高于其他层，报告 §2 的分层错误率已按层各自的分母报告，不做跨层合并加权。
4. **层内等距**：按 `(publication_id, event_id)` 升序，取 `idx_i = floor((i+0.5)*n/k)`（i=0..k-1），**无随机数**，任何人重跑结果一致（`qa_sample_select.json.selection_log` 记录每层 `n_pool/k/indices`）。
5. **覆盖**：20 条覆盖 13 篇文档；6 个项目全部覆盖（P02/P26/P35/P36/P58 + P18 本身 0 事件）。

### 0.3 一个必须先说清的口径问题

`event_id` 前缀是**项目**，不是文档；同一事实在不同文档中会各自成条（§3.6 明许）。因此本报告区分两个层次：
- **条级**（ledger row）：51 条，用于 §1 的判定计数；
- **事实级**（fact）：归并同文/同事实后仅 **约 28 个独立事实**（§4.2 给出 10 个重复簇），用于判断"事件数是否够 F2/F5 用"。

---

## 1. 判定汇总计数与比例（n=20）

| 判定 | 条数 | 占抽检 | Wilson 95% CI |
| --- | --- | --- | --- |
| `accept` | 11 | 55.0% | [0.342, 0.742] |
| `false_positive` | 2 | **10.0%** | [0.0279, 0.3010] |
| `type_wrong` | 4 | **20.0%** | [0.0807, 0.4160] |
| `subject_wrong` | 2 | 10.0% | [0.0279, 0.3010] |
| `date_wrong` | 1 | 5.0% | [0.0090, 0.2361] |
| `unsure` | 0 | 0% | — |
| **合计缺陷（任一类）** | **9** | **45.0%** | [0.2582, 0.6579] |

- **假阳性率 = 2/20 = 10.0%**（门槛 ≤20% → **点估计达标**，但上界 30.1% 不能排除超门槛，20 条样本不足以"证明"达标）
- **类型错率 = 4/20 = 20.0%**（门槛 ≤10% → **不达标**，且上界 41.6%，即使按最乐观口径也无法认定 ≤10%）
- 敏感性：若把 `E11`（揭牌成立，见 §3.3）改判为 `type_wrong`（因 11 类无对应类型），则 FP=1/20=5.0%、类型错=5/20=25.0%——**结论方向不变**。
- 按层容量外推到 51 条帐本（层内比例 × 层容量）：假阳性 ≈ **5.4 条**、类型错 ≈ **6.4 条**、任一类缺陷 ≈ **17.8 条**（≈ 35%）。该外推只作量级参考，CI 极宽。

---

## 2. 按 event_type 的错误率（分层）

| event_type | 帐本条数 | 抽检 | accept | 假阳性 | 类型错 | 主体错 | 日期错 | 类型错率 | 任一类缺陷率 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| publicity | 21 | 6 | 6 | 0 | 0 | 0 | 0 | 0/6 = **0%** | **0%** |
| deployed | 12 | 5 | 2 | 1 | 1 | 0 | 0 | 1/5 = **20%** | 2/5 = **40%** |
| operating | 4 | 2 | 0 | 0 | 0 | 1 | 1 | 0/2 = 0% | 2/2 = **100%** |
| onward_supply | 6 | 2 | 1 | 1 | 0 | 0 | 0 | 0/2 = 0% | 1/2 = **50%** |
| signed | 4 | 2 | 1 | 0 | 0 | 1 | 0 | 0/2 = 0% | 1/2 = **50%** |
| learning | 3 | 2 | 0 | 0 | 2 | 0 | 0 | 2/2 = **100%** | 2/2 = **100%** |
| original_innovation | 1 | 1 | 0 | 0 | 1 | 0 | 0 | 1/1 = **100%** | 1/1 = **100%** |

**读法（三条硬结论）**：

1. **`publicity` 层零缺陷（0/6）**——21 条 publicity 是全帐本最干净的部分，可原样保留供 F1 源端识别使用（F1 的 unit 是"源报道"，publicity 只作源端事实，不要求接收方，故 self 不构成缺陷）。
2. **`learning` 与 `original_innovation` 两层全错（3/3、1/1 外推）**——两个"语义最强、最容易造假"的类型恰好最不可靠；F5 的 `I_it`（实质创新事件数）若直接吃 `original_innovation`，测度效度为 0。
3. **`deployed`/`operating` 层 40%–100% 有缺陷**——这两类正是 F2/F3 的分子来源，缺陷直接进入事件史。

---

## 3. 五个疑难专项（逐条给"保留 / 降级 / 删除"）

### 疑点 1：传播大模型"国内首个专注媒体场景"记 `original_innovation`（原文无"自主研发"）

- 涉及事件：`P58-2002136-E3`（抽检 E20）；同一事实的产品发布另见 `P58-1981492-E2`（E10）、`P58-1981566-E1`。
- 原文：`2023年9月，传播大脑正式发布国内首个专注于媒体场景的大模型——"传播大模型"，并于2024年2月通过上线备案`。
- Agent 自陈（`summary_shard3.difficulties`）：*"P58 传播大模型原文未用'自主研发'，但有'国内首个媒体场景大模型'主体证据，记 original_innovation 并降置信度"*——即**编码者明知 §3.4 要求逐字证据而主动放宽**。
- 判定：**`type_wrong`（应记 `deployed`）**。理由：§3.4 的证据白名单是"自主研发/自主设计/独立开发"等本机构自己完成的措辞；"国内首个"是**首创性宣称**（claim），不是**主体归属证据**（evidence）。原文另有"于 2024 年 2 月通过上线备案"——上线备案可支撑 `deployed`。
- **处置：降级（不是删除）**。降为 `deployed`；若 P2 确需保留"自主创新"语义，则必须新增 `evidence_tier ∈ {self_rnd_verbatim, joint_rnd, claim_only}`，`claim_only` **不得进入 F5 的 I_it**。
- 连带影响：P1 帐本仅此 1 条 `original_innovation`；降级后 **F5 的 I_it 在 P1 池内为 0**，F5 在本轮不可估（与 `analysis_plan` F5 min_acceptance「I 总事件 ≥50」相差两个数量级，须在 G1 明确写"F5 不在 P1 评估"）。

### 疑点 2：中国新闻奖目录"4 篇 × 多次转载"是否应合并计 1

- 涉及事件（同一事实"《现代化 中国'画'》获第 34 届中国新闻奖三等奖"）：`P35-352921-E1`、`P35-353042-E1`、`P35-528045-E1`、`P35-352985-E1`、`P35-528075-E1` —— **5 条 / 5 篇**。
- 程序化核验（`body_text` sha256 前 12 位）：`352921 = 352985 = 353042 = acd0dd2a7956`（28,387 字，`truncated=True`），`528045 = 528075 = e552049c6294`（28,387 字）→ **5 条坍缩为 2 个独立正文组**。
- 判定：**`accept`（事件层不合并），但下游必须去重**。§3.6 明许"多篇报道各自抽"，且 F1 的 `CE-F1-4` 已规定"同 `content_sha256_full` 转载记 `verbatim_copy`、独立性敏感性剔除"——事件层删条会破坏 F1 的源端配对（源报道必须逐篇存在）。
- **处置：保留 5 条，新增 `fact_key` + `dup_group_id` 两个字段**：`fact_key = (project_id, fact_type, 关键对象, 届次/年份)`，`dup_group_id = min(hash)` 或 `verbatim_copy` 组号。F2/F5 的计数**按 `fact_key` 去重**，F1 按 `content_sha256_full` 加权。**不做任何删除**。
- 附带发现：这 5 条的 `event_date` 全取 `publish_date=2024-11-08`（`date_source=publish_date`），而 2024-11-08 只是**转载日**；目录类长文本（28,387 字、truncated）的事件日应显式标 `date_source=publish_date_fallback` 并在 F1 之外的时间分析中标"日精度不可信"。

### 疑点 3：传播大脑四起"战略合作"留空 provider/receiver 是否漏方向

| 事件 | 原文句式 | 现编码 | 判定 |
| --- | --- | --- | --- |
| `P58-750230-E1`（E40，未入样本） | 西藏日报社和浙江日报报业集团**正式签约共同组建**科技公司 | 双 null | **留空正确**——共同组建 = 对等合资，无单向供受（§3.3） |
| `P58-1981492-E3`（E16） | 传播大脑与江西日报社…**达成战略合作**…将自身技术研发和省级平台整合经验系统性**对全国合作伙伴输出** | provider=传播大脑，receiver=5 家 | **方向正确**；但 5 家塞 1 行 = 结构缺陷（§3.9 待补） |
| `P58-1981492-E4`（E46，未入样本） | 传播大脑与新华移动、趣看科技…**达成融媒产业战略合作** | 双 null | **留空正确**——产业生态合作，无单向供给 |
| `P58-2002136-E4`（E17） | 传播大脑还**与**阿里、华为、百度等头部"大厂"**签订战略合作协议**，搭建技术生态联盟，**强化自身技术支撑** | 双 null | **错误（subject_wrong）**——原文既具名对手方、又给出"强化自身技术支撑"的方向信息，方向可定为"大厂→传播大脑"，不属"方向不清" |

- 判定：**4 起中 3 起留空合规，1 起（E17）违规**；`subject_wrong` 计入 §1。
- **处置：保留 4 条的 `signed` 类型，加 `direction=joint`（新增字段）** 用于对等合作；E17 补 `provider=阿里/华为/百度`、`receiver=传播大脑`（或统一置 `direction=inbound_tech`）。
- 附：4 起均**不得升格 `deployed`**（§3.1"签约只记 signed"），现编码合规。

### 疑点 4："天目蓝云/一张网支撑近百家媒体"（receiver 不具名、conf 0.75）是否该抽

- 涉及事件（同一事实族"天目蓝云/全省一张网覆盖全省 N 家市县媒体"）：`P58-1952528-E1`（近百家，conf 0.75）、`P58-1981566-E2`（81 区县+8 市+2 省级）、`P58-1447872-E2`（90 多家市县融媒）、`P58-2002136-E2`（90 余家媒体单位，**记成 `deployed`**）——**4 条 / 4 篇，类型不一致（3 条 onward_supply + 1 条 deployed）**。
- 原文（1952528）：`…形成全新的"天目蓝云"平台，为构建省市县一体化传播体系，打造融媒"一张网"，提供了强有力的技术支撑，支撑近百家媒体的日常新媒体内容生产、发布和传播工作`。
- 判定：**保留，但必须降级为 project-level 供给事实**。语义上这是真实的技术输出（不是泛泛提及，故非 FP）；但 receiver 是**不可枚举群体**，无法构造"项目×接收机构"pair。
- **处置：新增 `receiver_granularity ∈ {named, collective, unknown}`；`collective` 时 `receiver_org_name=null`**。F2 的 pair 分母**排除 collective**（与 `analysis_plan` F2 forbidden"不得以 199 家媒体为分母"同源），F3/F5 的 `U_it` 可用其作"功能已部署"的结构性证据。
- 附带：`P58-2002136-E2` 与另 3 条是同一事实却记成 `deployed`（其余 3 条 `onward_supply`）——**类型不一致属规范缺陷，不是编码者失误**（§2 未定义"群体 receiver 时 deployed 与 onward_supply 的优先序"）。

### 疑点 5：广西入选案例 `event_date` 取 2024-09-06（`inferred_from_context`）是否可接受

- 涉及事件：`P36-1952576-E1`（E03）、`P36-1952632-E1`（E30）——**两篇 sha256 完全相同**（`5c0207aa4f3a`，3,421 字）。
- 原文：`9月6日，第三届中国报业创新发展大会系列活动顺利结束…大会期间，60个中国报业深度融合发展创新案例发布…发布案例中，广西有2个入选`。
- 判定：**`accept`（区间推断可接受），但日期取法应改**。理由：`大会期间` = 2024-09-02—2024-09-06 的**区间**，取**闭幕日** 9-06 是区间上界，系统性高估最多 4 天；且 9-06 在原文中修饰的是"大会结束"，不是"案例发布"。另需注意：同一项目的"入选公布"另有 `P36-1941727-E1`（E05，`date_source=body`，2024-07-01 国家新闻出版署公布名单）——两条是**不同事实**（7 月公布名单 / 9 月大会发布），不违反 §3.6。
- **处置：保留，新增 `date_range=[2024-09-02, 2024-09-06]` 并把 `event_date` 统一改取区间首日 2024-09-02**（与疑点 2 的"转载日不当事发日"同一原则：**推断取保守端**）。对 F2 的 6 月/12 月窗口影响 <5 天，不改变任何 bin 归属；但对 F1 无影响（F1 的 T0 用 `publish_date`）。

---

## 4. 结构性发现（比逐条错误更重要）

### 4.1 51 条事件在 F2 的 pair 口径下几乎不可用

按 `analysis_plan` F2 的 `event_ladder`（`learning/intent/signed/deployed/operating`，`main_outcome=首次 deployed 或 operating`）逐条核对 receiver：

| receiver 性质 | 条数 | 明细 |
| --- | --- | --- |
| = 申报方自身（self） | 32 | 6 个项目的申报单位/其旗下产品（中国军号、广州日报新花城、理响青年、传播大脑、潮新闻…） |
| 不可枚举群体（collective） | 13 | "近百家媒体""81 个区县""90 多家市县融媒""各级媒体和海外媒体"… |
| 具名外部机构（≠申报方） | **5** | 仅 `P58-1981492-E3` 一行（江西日报社/西藏日报社/宁波日报报业集团/盐阜大众报报业集团/阜阳市融媒体中心），**全部停在 `signed`** |
| 留空（方向不清/未填） | 1 | `P58-2002136-E4`（阿里/华为/百度，见疑点 3） |

→ **`deployed` + `operating` 共 16 条，无一指向具名外部接收机构**；F2 的 `main_outcome` 事件在 63 篇池内 = **0 条**。这不是"抽样没抽到"，是**全量盘点结论**。

**G1 含义**：F2 在 P1 池内不是 "limited"，而是 **main outcome 不可估**（只能报"至 signed 阶梯"的描述性转化，5 个 pair）。要么扩容（60 项→全 293 篇/更多报道），要么承认 F2 只能做"项目自身演进"而非"跨机构扩散"。这一点必须在 G1 门禁里写死，否则 P2 会拿一个空分子去跑 hazard 模型。

### 4.2 10 个重复事实簇（供 F2/F5 去重）

| 簇 | 事实 | 条数 | 独立正文组 | 类型是否一致 |
| --- | --- | --- | --- | --- |
| A | 《现代化 中国"画"》获第 34 届中国新闻奖三等奖 | 5 | 2（`acd0dd2a7956`×3 / `e552049c6294`×2） | 一致（publicity） |
| B | 中国军号 2024-03-01 正式上线 | 3 | 3 | 一致（deployed） |
| C | 中国军号"截至 2024 年 2 月"运行规模 | 2 | 2 | 一致（operating） |
| D | "大湾区 我来画"全民 AI 作画 2023-03 上线 | 4 | 4 | 一致（deployed） |
| E | 天目蓝云/全省一张网覆盖全省 N 家媒体 | 4 | 4 | **不一致**（3×onward_supply + 1×deployed） |
| F | 传播大脑两周年发布三款产品 | 2 | 2 | 一致（deployed） |
| G | 《理响青年》入选第四届报业深融创新案例 | 3 | 3 | 一致（publicity） |
| H | 广西 2 案例入选（大会期间发布，9-06） | 2 | 1（`5c0207aa4f3a`×2） | 一致（publicity） |
| I | 传播大脑 2023-01-18 揭牌成立 | 2 | 2 | **不一致**（1×deployed + 1×publicity，conf 0.85/0.6） |
| J | 传播大脑战略合作签约 | 4 | 3 | 一致（signed） |

簇 E/I 的类型不一致**不能靠编码者自觉消除**——§2 没有"同一事实在不同文档中类型必须一致"的约束。建议 §3.6 增加一句："同一 `fact_key` 的 `event_type` 必须一致；不一致时以证据最强的一条为准并在 `notes` 记 `type_conflict`。"

### 4.3 其它结构缺陷

1. **一行多接收方**：`P58-1981492-E3` 把 5 家塞进 `receiver_org_name`（逗号分隔字符串），F2 无法直接拆 pair。应一行一接收方（5 行，共享 `fact_key`）。
2. **receiver 填产品名**：`P58-1461514-E1` 的 receiver = "潮新闻（浙江日报报业集团）"，应是机构（浙报集团）+ 产品名入新字段 `receiver_product`。产品名会导致 media 映射失败。
3. **`date_source` 语义混用**：`publish_date` 被用于"目录转载日"，`inferred_from_context` 被用于"大会闭幕日"，两者都不是事件日。建议拆出 `date_basis ∈ {explicit, range_first, range_last, snapshot, publish_fallback, none}`。
4. **`P02-359631` 单篇内 operating(2024-02) 早于 deployed(2024-03-01)**：同项目事件史时序倒置，F2 的"首次事件"会被 operating 抢先（`reported_occurring` + 早于上线日）。必须加断言：`min(operating.date) >= deployed.date`。

---

## 5. 对 `EXTRACTION_SPEC_v1.md` 的条款级修订建议（v1.1 草案）

> 按"改哪一条、改成什么、为什么"写，可直接粘贴进规范。

**§2 类型定义**

1. `deployed` 增加主体限定：**"主体（receiver）必须是接收机构且 `subject_role=adopter`；申报方自身部署、产品发布、机构揭牌均不算 deployed"**。理由：E07/E08/E12 等 15 条 self 事件使 F2 空转（§4.1）。
2. `operating` 增加**时序与证据双约束**：**"必须给出 ≥2 个时点的引句（或明示运行 ≥3 个月）；`event_date` 不得取'截至/截止 YYYY 年 M 月'的累计快照；`operating.date ≥ deployed.date`"**。理由：E12。
3. `learning` 增加主体限定：**"主体必须是接收机构；申报方自身在会议/论坛'交流发言/分享经验'记 `publicity`"**。理由：E18/E19（learning 层 2/2 错）。
4. `original_innovation` 证据白名单**改为逐字封闭集**：**"'自主研发/自主设计/独立开发/自研'等本机构自己完成的措辞；'国内首个/首家/填补空白'属首创性宣称，不得单独作为主体证据"**；联合研发另立 `joint_innovation` 或 `evidence_tier=joint_rnd`。理由：E20 + 疑点 1。
5. 新增 `institutional_establishment`（机构设立/揭牌/注资/成立）**或明确"不抽"**：现 11 类无对应类型，导致同一"成立"事实被记成 `deployed`（`P58-2002136-E1`）与 `publicity`（`P58-1451249-E1`）两种。理由：E11 + 簇 I。
6. 新增 `product_launch`（产品发布）**或**在 `deployed` 下加 `launch` 子类型且要求"发布 + 上线/备案"双证据。理由：E10（"发布了三款产品"记 deployed，与 E20 同动词不同类型）。
7. `publicity` 增加**日期默认值**：**"无明确事件日时 `event_date=publish_date` 且 `date_source=publish_date_fallback`"**。理由：E04/簇 A。

**§3 硬规则**

8. **§3.3 增补方向判定表**：`与…签订/达成战略合作/共同组建` 三种句式分别对应 `direction=joint / inbound_tech / outbound_supply`；**只有三种句式都无指向时才允许双 null**；对等合作新增 `direction=joint` 字段（避免 F2 误判单向供给）。理由：疑点 3（4 起中 1 起违规）。
9. **§3.5 增补"集体泛指"操作化**：**"receiver 为'各级媒体/海外媒体/近百家/90 余家'等不可枚举群体时，置 `receiver_granularity=collective` 且 `receiver_org_name=null`，不得把群体名填入机构字段"**。理由：E14 + 疑点 4（13 条 collective 全部污染 pair 字段）。
10. **§3.6 增补 `fact_key` / `dup_group_id` / `type_conflict`**：同一 `fact_key` 的 `event_type` 必须一致；F2/F5 计数按 `fact_key` 去重，F1 按 `content_sha256_full` 加权；**事件层不删条**。理由：疑点 2 + 簇 E/I。
11. **新增 §3.8 时间规则**：`event_date` 优先取正文明确日期；"截至/截止"→ `as_of_date`；区间推断（"大会期间/两会期间/近日"）→ 记 `date_range` 且 `event_date` **取区间首日**；同一项目 `operating.date ≥ deployed.date` 断言。理由：疑点 5 + 4.3。
12. **新增 §3.9 一行一接收方**：具名接收方 ≥2 家必须拆行（共享 `fact_key`）。理由：E16。
13. **§3.7 增补 self 处置**：**"主体=申报方自身（self）时仍可抽，但必须置 `subject_role=applicant_self`；F2 分母排除，F5 视功能口径决定是否计入"**。理由：self 事件占 32/51，但现编码无字段可辨，只能靠人读。

**§4 质量指标**

14. 现"引证命中率 ≥0.98"只证明机械一致（P1 = 1.0），**建议增加"语义适当性抽检"：P2 全量抽 ≥200 条、每 shard 至少 1 次双盲，假阳性率 ≤20% 且类型错 ≤10% 方可入库**。理由：本报告即该指标的首测。

**§6 禁止修改**

15. `pilot_projects.csv` 在 P1 期间只有 4 行（shard2/shard3 均因缺 P02/P18/P26/P58 元数据而改读 `p1_project_ranking.csv`）——**该文件需在 P1 末修好**，否则 P2 抽取 Agent 会重复踩坑。

---

## 6. G1 门禁判定与建议

| 门槛 | 实测 | 判定 |
| --- | --- | --- |
| 假阳性率 ≤ 20% | 10.0%（CI 上界 30.1%） | **通过（点估计）**，但样本量不足，需扩样复核 |
| 类型错率 ≤ 10% | **20.0%**（CI 上界 41.6%；最乐观口径 25.0%） | **不通过** |

**总判定：`FAIL_TYPE_ERROR` —— 帐本不得直接进 P2 全量。**

推荐处置（按优先级）：

1. **先修规范**（§5 的 1–7 条类型定义 + 8–13 条硬规则），出 `EXTRACTION_SPEC_v1.1`；
2. **重抽三类**：`deployed`（12 条，40% 有缺陷）、`learning`（3 条，100%）、`original_innovation`（1 条，100%），合计 16 条 = 帐本的 31%；`publicity` 21 条（0/6 错）可保留，`signed`/`onward_supply` 只需补字段（direction / granularity）；
3. **重抽后重算** §1/§2 门槛；若类型错 ≤10% 再放 P2；
4. **F2 在 P2 前的硬约束**：63 篇池内 `main_outcome` 事件 = 0（§4.1），P2 要么扩容（60 项 → 全 293 篇/更多报道），要么把 F2 降级为"项目自身演进史"（不用"跨机构扩散"叙事）。**这一条必须在 G1 决议里写明，不能留给 P2 的模型阶段发现**；
5. **F5 在 P1 不可估**（`I_it` 有效事件 = 0），G1 决议应显式写"F5 留待 P2 证据层"。

---

## 7. 我判 vs Agent 判（分歧表）

> 先独立判定（`qa_verdicts_independent.json`），后读 `notes`。下表只列"我判 ≠ 声明"的 9 条；其余 11 条一致。

| 事件 | 声明 | 我判 | Agent 自陈（`notes`/`summary`） | 分歧性质 |
| --- | --- | --- | --- | --- |
| `P58-2002136-E3` | original_innovation | **type_wrong → deployed** | summary_shard3：*"原文未用'自主研发'，但有'国内首个媒体场景大模型'主体证据"* | 编码者**主动放宽** §3.4（明知故犯，非疏漏） |
| `P58-1981492-E2` | deployed | **type_wrong → none（§3.6 重复）** | notes：*"发布会发布三款自有产品"* | "发布"≠"上线"，且与同文档 E1 发布会重复 |
| `P58-2002136-E1` | deployed | **false_positive** | notes：*"公司揭牌成立，项目建设主体正式运行"* | 11 类无对应类型；"正式运行"是机构而非系统 |
| `P26-311836-E2` | learning | **type_wrong → publicity** | notes：*"大会分论坛经验发言（learning），非采用"* | 把"申报方自述"记成"接收方学习" |
| `P26-1952533-E1` | learning | **type_wrong → publicity** | notes：*"中国报业创新发展大会分组讨论上作经验分享"* | 同上；`adoption_mode=training` 无原文依据 |
| `P02-359631-E2` | operating | **date_wrong** | notes：*"平台运行规模数据…支撑 operating"* | 拿"截至 2024 年 2 月"快照当事件日，且早于 3-01 上线 |
| `P58-1461514-E1` | operating | **subject_wrong** | notes：*"潮新闻评论文章转述；技术底座持续支撑版本迭代"* | receiver 填产品名；`event_date=null` 进不了事件史 |
| `P58-2002136-E4` | signed | **subject_wrong** | summary_shard3：*"多起战略合作均未写单向供受，按'方向不清不猜'留空"* | 原文"与阿里/华为/百度签订 + 强化自身技术支撑"方向可定 |
| `P36-1941727-E2` | onward_supply | **false_positive** | notes：*"云上新闻中心向国内外媒体开放共享"* | "各级媒体/海外媒体"集体泛指，无具名接收方 |

**分歧的元观察**：9 条分歧中 **6 条**（E10/E18/E19/E20 与疑点 1/3）可在 `summary_*.difficulties` 里找到编码者的**自陈理由**——说明这不是"看不懂"，而是**规范给了模糊地带、编码者各自做了合理化**。这正是 §5 要改类型定义而非"批评编码者"的原因。另一佐证：12 篇双编码一致率 1.0，但 E18/E19 这类系统性类型错误在双编码中**依然全一致**（`review` 也记 learning）——**高一致率掩盖系统性偏差**，G1 不能拿一致率当质量证明。

---

## 8. 局限

1. **样本量**：n=20，95% CI 宽度约 ±15–20 个百分点；假阳性率 10% 的上界 30.1% 不能排除超门槛，需 P2 扩样（≥200 条）复核。
2. **单编码者**：本报告为单一审计者的语义判定，非双盲；§7 的分歧表可作二次复核的输入，但不构成一致率证据。
3. **上下文窗口**：取 ±1,500 字，超长文档（28,387 字目录类）可能仍有窗口外证据；此类文档已在 §2/疑点 2 单列。
4. **`fact_key` 归并是人工的**（依据 `evidence_quote` 语义 + `content_sha256`），未走自动聚类；簇边界若有人不同意，可重跑 §4.2 的 sha 核验。
5. **未审计 `status` 与 `adoption_mode`**（任务未要求），但 §4.3 指出 `adoption_mode=training` 无原文依据一例（E19），P2 若使用该字段需单独抽检。

---

## 附录 A：20 条判定明细（与 `qa_sample.csv` 一一对应）

| # | event_id | 类型 | 判定 | 修正类型 | 一句话理由 |
| --- | --- | --- | --- | --- | --- |
| E01 | P26-311836-E1 | publicity | accept | — | 大会报道介绍申报方 3 案例入选 |
| E02 | P35-372929-E1 | publicity | accept | — | 3-30 获评网络正能量主题活动 |
| E03 | P35-493195-E1 | publicity | accept | — | 入选内容供给创新类并亮相案例展 |
| E04 | P35-536833-E1 | publicity | accept | — | 年度综述列举获奖，无日期→null 合规 |
| E05 | P36-1941727-E1 | publicity | accept | — | 7-01 国家新闻出版署公布名单 |
| E06 | P58-1981492-E1 | publicity | accept | — | 两周年发布会 1-18，自述成果展示 |
| E07 | P02-359631-E1 | deployed | accept | — | "正式上线"3-01 成立；self，F2 排除 |
| E08 | P02-377675-E1 | deployed | accept | — | 跨篇同事实，§3.6 明许 |
| E09 | P35-525501-E2 | deployed | accept | — | 上线动词+2023-03 有据；self + 4 篇重复 |
| E10 | P58-1981492-E2 | deployed | **type_wrong** | none（§3.6 重复） | "发布产品"≠上线/部署；与同文档 E1 重复 |
| E11 | P58-2002136-E1 | deployed | **false_positive** | — | 揭牌成立≠部署，11 类无对应类型 |
| E12 | P02-359631-E2 | operating | **date_wrong** | — | "截至 2024 年 2 月"快照≠事件日，时序倒置 |
| E13 | P58-1461514-E1 | operating | **subject_wrong** | — | receiver 填产品名"潮新闻"；无事件日 |
| E14 | P36-1941727-E2 | onward_supply | **false_positive** | — | "各级媒体/海外媒体"集体泛指 |
| E15 | P58-1981566-E3 | onward_supply | accept | — | 省外承建项目=明确对外供给；receiver 粒度粗 |
| E16 | P58-1981492-E3 | signed | accept | — | 5 家具名签约；需拆行 |
| E17 | P58-2002136-E4 | signed | **subject_wrong** | — | 方向可定（大厂→传播大脑）却双 null |
| E18 | P26-311836-E2 | learning | **type_wrong** | publicity | 申报方自述经验≠接收方学习 |
| E19 | P26-1952533-E1 | learning | **type_wrong** | publicity | 同上；`adoption_mode=training` 无据 |
| E20 | P58-2002136-E3 | original_innovation | **type_wrong** | deployed | 无"自主研发"逐字证据；"国内首个"是宣称 |

## 附录 B：复算指引

```bash
cd "正式研究/outputs/validate"
export PYTHONUTF8=1
../../../.venv/Scripts/python.exe qa_sample_select.py      # 抽样 → qa_sample_select.json
../../../.venv/Scripts/python.exe qa_build_context.py      # 脱敏上下文 → qa_ctx/E*.md
../../../.venv/Scripts/python.exe qa_make_deliverables.py  # 判定 → qa_sample.csv + qa_stats.json
```

- 判定来源：`qa_verdicts_independent.json`（先判后看 notes 的**原始**版本）；`qa_verdicts_final.json`（成稿版，E09 改判为 `accept`，脚本内 `PATCH` 常量记录了改动与理由，与附录 A 一一对应）。
- 运行日志：`正式研究/04_运行日志/run_log.md` 的 **R-031**（脚本 `qa_append_runlog.py`，幂等可重跑）。
- 机械校验：`qa_make_deliverables.py` 断言 20 行、UTF-8 无 BOM、`reason ≤300` 字、`evidence_excerpt ≤200` 字、`body_text[start:end]==evidence_quote` 20/20。
- 统计：`qa_stats.json` 含 Wilson 95% CI 与按层容量外推。
