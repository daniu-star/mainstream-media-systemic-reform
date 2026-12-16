# fix_report_shard6.md — v1.2 补正报告（extraction-c / task-23）

- 规范：`正式研究/outputs/extract/EXTRACTION_SPEC_v1.2.md`（§1 fact_group_key、§2bis canonical fact_key 分配表、§5 补正协议）
- 依据：`正式研究/outputs/validate/c2_fix_plan.md` §3.2（C3 第 4 组）+ v1.2 §2bis（Lead 统一 canonical 表）
- 输入/输出文件：`正式研究/outputs/extract/events_shard6.jsonl`
- sha256 改前：`0d670e5407f40d0135b4fab78a47c585ac1c136d16c6dba2834b8199b1d35ea9`
- sha256 改后：`65fcd703320d9c2b78e4a69d5d68762cf513de2fb63e6087a73c2b5be6d5cfb3`
- 行数：改前 31 → 改后 31（事件数不变）；**变更行数 = 4**（点名 4 行）
- 未改动行逐字节不变

## 1. fact_key 统一为 canonical 名（4 行）

| event_id | 改前 fact_key | 改后 fact_key | fact_group_key | evidence_quote（未变） |
|---|---|---|---|---|
| P21-353042-E1 | `p21_news_award_2024` | `p21_cnja34_award_2024` | `12acd461c6e8` | 作品标题：《学习时间》系列报道 发布端/账号/媒体名称：中国纪检监察报 |
| P21-528045-E1 | `p21_news_award_2024` | `p21_cnja34_award_2024` | `12acd461c6e8` | 作品标题：《学习时间》系列报道 发布端/账号/媒体名称：中国纪检监察报 |
| P35-353042-E1 | `p35_news_award_2024` | `p35_cnja34_award_2024` | `4a8f577d9e2a` | 项目：重大主题报道 作品标题：现代化 中国“画” 发布端/账号/媒体名称：广州日报 |
| P35-528045-E1 | `p35_news_award_2024` | `p35_cnja34_award_2024` | `4a8f577d9e2a` | 项目：重大主题报道 作品标题：现代化 中国“画” 发布端/账号/媒体名称：广州日报 |

- 依据 v1.2 §2bis 表：第 34 届中国新闻奖三等奖《学习时间》系列报道（中国纪检监察报）→ `p21_cnja34_award_2024`；第 34 届中国新闻奖三等奖《现代化 中国“画”》（广州日报）→ `p35_cnja34_award_2024`。
- 同一事实的两篇转载（pid 353042 人民日报 / pid 528045 光明日报）保留同 fact_key；`fact_group_key` 由同一引文计算，因此两篇完全相同（符合 v1.2 §1“同一事实同一引证同 key”）。
- 引文、偏移、事件日期、status、notes 均未改动。

## 2. 验证

- `body_text[quote_char_start:quote_char_end] == evidence_quote`：31/31 通过（重读 `documents.parquet` 复算，含 2 篇 truncated 全文）
- event_id 唯一 31/31；枚举全部合法；事件数 31 不变，summary 计数无需改
- 未点名行逐字节比对一致（仅 4 行变更）
- 跨 shard 说明：shard2/shard4 的同一奖项行引文含“奖次：三等奖”前缀，与 shard6 引文文本不同，故 `fact_group_key` 不同；去重由 canonical `fact_key`（v1.2 §2 优先级 2：同 project+fact_key 不同 quote → same_key_diff_quote，报 QA 人工判）兜底。

## 3. 遗留观察（不在 task-23 点名范围，未改）

- `P02-359631-E1`（deployed）、`P58-1482138-E2`（deployed）`adoption_mode` 仍为 `[]`；`P58-1482138-E3`、`P58-1943795-E2`（onward_supply）亦为 `[]`。v1.2 §3 要求采用类事件至少一个值，但这些行未被点名，按“只改点名行”未动。
- 如需补正，建议另开补正单：P02 中国军号上线 → `full_system`；P58 天目蓝云/91 家 → `full_system`；P58 26 省 200 余家输出 → `content_cooperation`（26 省推广整体方案，可判 full_system，需 Lead 定口径）。


## 第二轮补正（Lead 2026-11-24 19:26 裁定；无任务卡，按 Lead 直接指令执行）

- sha256 改前（第一轮后）：`65fcd703320d9c2b78e4a69d5d68762cf513de2fb63e6087a73c2b5be6d5cfb3`
- sha256 改后：`abdeb6ef45222b11ba4445e37b3fc6635032ffa3bdb298a3f4c3d7946cd417d1`
- 行数 31 不变；**变更 4 行 = 点名 4 行**（其余 27 行逐字节不变）

| event_id | 类型 | adoption_mode | 依据 |
|---|---|---|---|
| `P02-359631-E1` | deployed | `["full_system"]` | 中国军号整平台正式上线（system_launch） |
| `P58-1482138-E2` | deployed | `["full_system"]` | 天目蓝云作为省级融媒体云平台“正式启用…全面投入运行”（platform_access→整平台） |
| `P58-1482138-E3` | onward_supply | `["full_system"]` | “智慧网”吸纳 91 家主流媒体加入（整平台接入） |
| `P58-1943795-E2` | onward_supply | `["full_system"]` | 输出“技术平台+治理机制+运营方案”整体方案、服务 26 省 200 余家（整平台输出） |

- 校验（独立脚本）：引证切片 31/31；event_id 唯一；字段布局合法；枚举合法；notes ≤120；本 shard 采用类事件 `adoption_mode` 空值归零。
- 上节“遗留观察”中列出的 4 行已全部补正，作废。
