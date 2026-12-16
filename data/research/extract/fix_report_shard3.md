# fix_report_shard3 —— P2 补正记录（shard3 / `events_shard3.jsonl`）

> 说明：本文件为 shard3 的补正记录。shard3 的"第一轮"补正（R-037 之后的 v1.1→v1.2 fact_key 统一）在 Lead 派单时并未要求为 shard3 单独出报告；本文件自"第二轮补正（R-060）"起建立，故仅有第二轮小节。

## 第二轮补正（R-060，2026-11-24）

**依据**：`outputs/extract/EXTRACTION_SPEC_v1.2.md` §3（采用类事件 `adoption_mode` 必填）、§5（补正协议）；Lead 2026-11-24 19:45 派单（shard3 8 行 adoption_mode + 追加 1 行 receiver 修正，共 9 行）。

**改动范围**：仅 9 行；每行只改 `adoption_mode` 与 `notes`（`P43-1582211-E1` 只改 `receiver_org_name` 与 `notes`）。其余 16 行逐字节不变。

**文件校验**：

| 项 | 值 |
|---|---|
| 行数 | 25（补正前后不变） |
| diff 行数 | 9（点名 9 行，逐行键级差异仅 adoption_mode/notes 或 receiver_org_name/notes） |
| sha256 前 | `e689fc4c238899e6e6f4620532749cfae80c2aa91da2bf0f1b519fbbd37f8b2a` |
| sha256 后 | `23aae2ce34413f52469b689bb69b453165c33770375d0941158e24f23c8aae98` |
| 备份 | `events_shard3.jsonl.v12r2bak` |
| 引证 | 25/25 = 1.0（重读 `documents.parquet` 全文复算，偏移与引文零改动） |
| event_id | 唯一；24 键顺序不变；枚举合法 |
| summary | `summary_shard3.json` n_events=25 不变，by_event_type 计数不变（补正不涉及类型） |

### 前后值表（adoption_mode 8 行）

| event_id | event_type | adoption_mode 前 | adoption_mode 后 | 判断依据（原文） |
|---|---|---|---|---|
| P58-84238-E2 | onward_supply | `[]` | `["full_system"]` | "打造'数智人众创平台'、上线'潮新闻'AI频道、建设集团融媒众创空间等…相关产品服务对接拓展至21个省份"——多产品/服务整体输出 |
| P58-1482217-E2 | deployed | `[]` | `["full_system"]` | "技术底座'天目蓝云'正式启用，标志着以'传播大脑'为支撑的省级融媒体云平台全面投入运行"——整平台上线 |
| P58-1482217-E3 | operating | `[]` | `["full_system"]` | "这张纵横贯通的'智慧网'已成功吸纳91家主流媒体加入，覆盖率高达86.7%"——整网/整平台接入 |
| P58-1981566-E2 | onward_supply | `[]` | `["full_system"]` | "目前已有81个区县、8个市级媒体和两个省级媒体跑在这张网上"——整网接入 |
| P58-1981566-E3 | onward_supply | `[]` | `["full_system"]` | "承建了全国总工会项目、江西省域媒体一张网项目、重庆媒体大脑项目、福建智能媒体资源库升级平台项目"——整体系统承建 |
| P58-2002136-E3 | operating | `[]` | `["full_system"]` | "整合原有'天目云''新蓝云'，并推出全省统一融媒体云——'天目蓝云'…目前已为省内90余家媒体单位提供技术服务"——整平台服务 |
| P12-634177-E2 | operating | `[]` | `["full_system"]` | "3年来，湖北日报以区域超级传播平台为枢纽…'三年成生态'目标实现"——申报方自身平台整体建成运行 |
| P26-312266-E1 | operating | `[]` | `["content_cooperation"]` | "《理响青年》栏目持续拓展合作范围，与市内外50余所高校以及20余家企事业单位和科研院所形成合作关系"——内容合作，非系统部署 |

### receiver 修正（1 行）

| event_id | 字段 | 前 | 后 | 依据 |
|---|---|---|---|---|
| P43-1582211-E1 | `receiver_org_name` | `中共吉林省委（景俊海）` | `中共吉林省委` | validation 判 `bad_receiver`：人名不属机构名。原文为"省委书记景俊海到…吉林日报社调研"，事件为党政机构到访学习；`receiver_granularity` 保持 `named`，`event_type=learning`/`subject_role=third_party`/`provider=吉林日报社`/引文/偏移/event_date 一律不动。`notes` 追加 `receiver_is_party_gov_body=1; fixed_by_v12=R-060`，账本层归为 `not_media`/`unresolved` 单列，不污染 F2 分母 |

### notes 变更（9 行，均 ≤120 字并含 `fixed_by_v12=R-060`）

| event_id | 新 notes |
|---|---|
| P58-84238-E2 | 多产品与服务整体对接输出至21省份；fixed_by_v12=R-060 |
| P58-1482217-E2 | 天目蓝云整平台正式启用并全省投运；fixed_by_v12=R-060 |
| P58-1482217-E3 | 91家主流媒体整平台接入"智慧网"；fixed_by_v12=R-060 |
| P58-1981566-E2 | 81区县+8市+2省级整网接入一张网；fixed_by_v12=R-060 |
| P58-1981566-E3 | 跨省承建整域媒体网/媒体大脑等系统；fixed_by_v12=R-060 |
| P58-2002136-E3 | 90余家媒体单位整平台接入天目蓝云；fixed_by_v12=R-060 |
| P12-634177-E2 | 申报方自建区域超级传播平台整体建成运行；fixed_by_v12=R-060 |
| P26-312266-E1 | 栏目与50余所高校等形成内容合作关系；fixed_by_v12=R-060 |
| P43-1582211-E1 | 他方到访调研＝learning；receiver_is_party_gov_body=1; fixed_by_v12=R-060 |

**未做**：未改 `fact_group_key`、未改其他行（按 Lead 指示，`dup_group_id` 由 validation 在账本层按 `(project_id, 归一化引文 sha1)` 派生）。
