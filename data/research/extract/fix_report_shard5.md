# fix_report_shard5 —— P2 补正记录（shard5 / `events_shard5.jsonl`）

> 说明：shard5 首版即按 v1.1 产出（23 事件），v1.2 §6 声明"shard5/6 产出即按 v1.2 执行、无需回溯"，但采用类事件仍有 7 行 `adoption_mode` 为空，由 Lead 2026-11-24 19:45 统一派单补齐。本文件自"第二轮补正（R-060）"起建立。

## 第二轮补正（R-060，2026-11-24）

**依据**：`outputs/extract/EXTRACTION_SPEC_v1.2.md` §3（采用类事件 `adoption_mode` 必填，不得留空列表）、§5（补正协议）；Lead 2026-11-24 19:45 派单（shard5 7 行）。

**改动范围**：仅 7 行；每行只改 `adoption_mode` 与 `notes`。其余 16 行逐字节不变。

**文件校验**：

| 项 | 值 |
|---|---|
| 行数 | 23（补正前后不变） |
| diff 行数 | 7（点名 7 行，键级差异仅 adoption_mode/notes） |
| sha256 前 | `9e056e56dae50b04f47d357f2550e1b6223121e63210ec477eff65b4b91fadea` |
| sha256 后 | `f3e26a7524dea3eb49996143710fa3c086f5ffbfc9cf9c0c03fe8c6b7e273eeb` |
| 备份 | `events_shard5.jsonl.v12r2bak` |
| 引证 | 23/23 = 1.0（重读 `documents.parquet` 全文复算，偏移与引文零改动） |
| event_id | 唯一；24 键顺序不变；枚举合法；`doc_level_shard5.jsonl` 与 `summary_shard5.json` 计数未变（102 行 / 23 事件） |

### 前后值表

| event_id | event_type | adoption_mode 前 | adoption_mode 后 | 判断依据（原文） |
|---|---|---|---|---|
| P02-238851-E1 | deployed | `[]` | `["full_system"]` | "解放军新闻传播中心'中国军号'移动旗舰传播平台3月1日正式上线"——整平台上线（申报方自建自用，非外部采用） |
| P35-525501-E2 | deployed | `[]` | `["module"]` | "于2023年全国两会期间在'广州日报新花城'客户端上线'大湾区 我来画'全民AI作画活动…植入AIGC绘画技术"——客户端内嵌单活动/单功能模块，故记 module 而非 full_system |
| P12-812279-E2 | operating | `[]` | `["full_system"]` | "湖北日报新媒体用户量达1.68亿，客户端累计装机量超5570万，在线运营频道213个，日均发稿超4000条"——申报方自身平台整体存量运行 |
| P12-815518-E1 | operating | `[]` | `["full_system"]` | "湖北日报联动全省100余家县市区融媒体中心同步直播…湖北日报依托区域超级传播平台，全力发动县融"——百余家县融整平台接入 |
| P58-1447872-E2 | operating | `[]` | `["full_system"]` | "浙报集团通过打造'全省融媒一张网'技术支撑平台和'天目蓝云'协同服务平台…为全省90多家市县融媒体中心提供了跨区域、跨媒体的协同支持"——整平台协同服务 |
| P05-1952632-E1 | deployed | `[]` | `["full_system"]` | "北京日报超级客户端2023年10月上线试运行"——整客户端上线（试运行按上线记 deployed） |
| P55-1952632-E4 | operating | `[]` | `["full_system"]` | "上海报业集团'AI数字人融媒创作平台'打造的60个AI数字人IP矩阵…在全国两会期间率先'出击'开展热点播报"——整平台在用 |

### notes 变更（7 行，均 ≤120 字并含 `fixed_by_v12=R-060`）

| event_id | 新 notes |
|---|---|
| P02-238851-E1 | 自建移动旗舰传播平台整平台上线；fixed_by_v12=R-060 |
| P35-525501-E2 | 客户端内嵌AI作画活动模块，百度提供AIGC；fixed_by_v12=R-060 |
| P12-812279-E2 | 213个频道等整平台存量运行；fixed_by_v12=R-060 |
| P12-815518-E1 | 百余家县融接入平台同步直播；fixed_by_v12=R-060 |
| P58-1447872-E2 | 90多家市县融媒整平台接入协同服务；fixed_by_v12=R-060 |
| P05-1952632-E1 | 超级客户端整平台上线试运行；fixed_by_v12=R-060 |
| P55-1952632-E4 | AI数字人融媒创作平台整平台在用；fixed_by_v12=R-060 |

**未做**：未改 `fact_group_key`、未改其他行（按 Lead 指示，`dup_group_id` 由 validation 在账本层按 `(project_id, 归一化引文 sha1)` 派生）。
