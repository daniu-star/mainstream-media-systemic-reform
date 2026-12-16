# fix_report_shard4.md — task-24 P2 补正（shard4）

- 任务：task-24（P2 补正：shard2 3 行 + shard4 2 行）；执行：extraction-a；时间：2026-11-24 19:22
- 规范：`outputs/extract/EXTRACTION_SPEC_v1.2.md` §1（fact_group_key）、§2/§2bis（canonical fact_key）、§5（补正协议）；缺陷清单：`outputs/validate/c2_fix_plan.md` §3
- 文件：`outputs/extract/events_shard4.jsonl`
- 文件 sha256（改前 / 改后）：`13f20384173f5a76565690efef9025335ef0600bff9775c9852afce5c7a3bfe3` / `fb7bea5a6eec914536b68d92e93efac3e0b18cc8b2d07cd9ed006fb46b0a98db`
- diff 行数：**2**（点名行 2 行，其余行逐字节不变）；事件数：15 → 15（不变）
- 复核：`body_text[start:end]==evidence_quote` 全部命中；event_id 唯一；13 类 event_type / 5 类 status 等枚举合法；summary 计数与 jsonl 一致。

## 逐行改动

### 1. `P35-527933-E1`（C3 fact_key 统一）

- event_type：publicity
- `fact_key`：`xdh_cnja_2024` → `p35_cnja34_award_2024`
- `fact_group_key`（v1.2 新增）：`588b0e1eff04`
- `notes`：`目录字段；作品标题=项目名且发布端为申报方；truncated取全文` → `目录字段；作品标题=项目名且发布端为申报方；truncated取全文；fact_key 按 v1.2 §2bis 统一为 p35_cnja34_award_2024（原 xdh_cnja_2024）；fixed_by_v12=C3`
- 依据引文（22610:22658）：「奖次：三等奖 项目：重大主题报道 作品标题：现代化 中国“画” 发布端/账号/媒体名称：广州日报」
- 依据原文：「第34届中国新闻奖获奖作品目录（三等奖·重大主题报道）：作品标题：现代化 中国“画” 发布端/账号/媒体名称：广州日报」
- 判定：第34届中国新闻奖目录（truncated 全文定位）三等奖·重大主题报道，作品标题《现代化 中国“画”》、发布端广州日报，按 canonical 表统一命名

### 2. `P21-527933-E2`（C3 fact_key 统一）

- event_type：publicity
- `fact_key`：`xxsj_cnja_2024` → `p21_cnja34_award_2024`
- `fact_group_key`（v1.2 新增）：`179aa73b86c7`
- `notes`：`目录字段；《学习时间》系列报道由申报中心出品` → `目录字段；《学习时间》系列报道由申报中心出品；fact_key 按 v1.2 §2bis 统一为 p21_cnja34_award_2024（原 xxsj_cnja_2024）；fixed_by_v12=C3`
- 依据引文（23367:23419）：「奖次：三等奖 项目：重大主题报道 作品标题：《学习时间》系列报道 发布端/账号/媒体名称：中国纪检监察报」
- 依据原文：「第34届中国新闻奖获奖作品目录（三等奖·重大主题报道）：作品标题：《学习时间》系列报道 发布端/账号/媒体名称：中国纪检监察报」
- 判定：第34届中国新闻奖目录三等奖·重大主题报道，作品标题《学习时间》系列报道、发布端中国纪检监察报，按 canonical 表统一命名

## 备注

- 两条 fact_key 均按 `v1.2 §2bis` canonical 表改名（P35/P21 第 34 届中国新闻奖目录）；同 shard2 的两条同事实行使用完全相同的 canonical 名，fact_group_key 由各自引文计算。
- P35-527933-E1 与 shard2 的 P35-352921-E1 引文文本相同 → fact_group_key 相同（同一事实同一引证，可跨 shard 归并）；P21-527933-E2 与 shard2 的 P21-352921-E2 引证跨度不同（shard4 含“奖次/项目”前缀）→ fact_group_key 不同，按 §2 规则 2 记 `same_key_diff_quote`、不自动合并，留 QA 判定；按 Lead 指示未为“合并”而改引文。
- `summary_shard4.json` 无需改动（唯一键数仍 15），已复核 n_events=15、n_fact_keys=15 与 jsonl 一致。
- 改前 sha256 说明：原文件未纳入 git、未备份；改前内容由当前行按已知原值（旧 fact_key / 旧 notes / 空 adoption_mode / 无 fact_group_key）逐行重建，并做回放校验——对重建行再次施加同一补丁可逐字节复现当前文件（round-trip 断言通过），故改前 sha256 与改前磁盘内容一致。
