# EXTRACTION_SPEC v1.2（fact_key 归一与采用形态必填 · 增补版）

- 版本：v1.2（2026-11-24 19:50，Lead 发布）
- 关系：**supersedes v1.1 的 §1.2 R14 与 §1.1 的 `adoption_mode` 判定**；其余条款全部沿用 v1.1，不重复。
- 变更来源：validation `outputs/validate/contract_report.json` + `c2_fix_plan.md`（C2 9 条真实违规、C3 6 组 fact_key 冲突）+ Lead 裁决（run_log R-054）。
- 不可协商：本增补与 v1.1 同等效力。抽取 Agent 不得自行增删字段；遇到未覆盖情形写 `notes` 并在 `summary.difficulties` 上报。

---

## 1. 新增字段 `fact_group_key`（去重兜底键）

事件对象在 `fact_key` 之后、`dup_group_id` 之前插入一个字段：

```json
"fact_group_key": "a3f19c02d7e4"
```

- 取值算法：把 `evidence_quote` 做归一化——去掉所有空白字符、去掉中英文标点（`，。、；：""''（）《》〈〉【】—…·,. ;:"'()<>[]!?`）、英文转小写——然后取 `sha1(归一化字符串 utf-8)` 的**前 12 位十六进制**。
- 用途：跨 shard、跨 Agent 的**同一事实同一引证**必须得到同一个 `fact_group_key`；这是 R14 去重的机器兜底。
- 参考实现（可直接复制，避免各 Agent 各写一套）：

```python
import hashlib, re, unicodedata
_PUNCT = re.compile(r'[\s，。、；：""''（）《》〈〉【】—…·,.;:"\'()<>\[\]!?]')
def fact_group_key(quote: str) -> str:
    s = _PUNCT.sub('', quote)
    s = unicodedata.normalize('NFKC', s).lower()
    return hashlib.sha1(s.encode('utf-8')).hexdigest()[:12]
```

## 2. `fact_key` 命名规范（人读键）

- 格式：`<项目简称小写>_<事件主题小写下划线>_<年份四位>`，例：`cb_model_launch_2024`、`p58_net91_coop_2025`、`p35_award_cnja_2024`。
- 项目简称统一取 `projects.parquet` 的 `project_id` 小写（`p58`、`p35`…）；**不得**用中文全称、不得用别的 Agent 的缩写（这是上一轮冲突的主因）。
- 同一事实只允许一个 `fact_key`；跨 shard 的同一事实，后发现的 Agent **必须复用**先写者的 `fact_key`（先到先得），并在 `notes` 写 `fact_key_reused_from=<shard>`。
- 去重优先级（v1.2 生效，**注意去重键含 `project_id`**）：
  1. `(project_id, fact_group_key)` 相同 → **视为同一事实**，不论 `fact_key` 是否一致；
  2. `(project_id, fact_key)` 相同但 `fact_group_key` 不同 → 记 `same_key_diff_quote`，**不自动合并**，上报 QA 人工判；
  3. 两者都不同 → 两个事实。
  4. **同一引证覆盖多个项目**（如奖项/案例名录类文本）不算重复：每个项目各行都合法，但每条事件的 `evidence_quote` **必须收缩到与该事件项目直接相关的连续片段**，不得让多个项目共用同一条整段名录引文；收缩后各自算 `fact_group_key`。

## 2bis. 跨 shard 的 canonical `fact_key` 分配表（Lead 统一，禁止各 Agent 自造）

| 事实 | canonical `fact_key` | 适用 event_id |
|---|---|---|
| 第 34 届中国新闻奖三等奖《现代化 中国"画"》（广州日报） | `p35_cnja34_award_2024` | P35-352921-E1（shard2）、P35-353019-E1（shard3）、P35-527933-E1（shard4）、P35-353042-E1 / P35-528045-E1（shard6） |
| 第 34 届中国新闻奖三等奖《学习时间》系列报道（中国纪检监察报） | `p21_cnja34_award_2024` | P21-352921-E2（shard2）、P21-527933-E2（shard4）、P21-353042-E1 / P21-528045-E1（shard6） |
| 传播大脑整合"媒立方/天目云/中国蓝云"构建技术底座（2023） | `cbdd_tianmu_2023` | P58-1482217-E2（shard3）、P58-2175599-E1（shard1） |
| 传播大脑"智慧网"吸纳 91 家主流媒体（2025） | `cbdd_net91_2025` | P58-1482217-E3（shard3）、P58-2175599-E3（shard1） |
| 第四届中国报业深度融合发展创新案例入选（2024） | `p35_case4_2024`（P35） | P35-466529-E1（shard1）、P35-493195-E1（shard6） |

其余事实沿用各 shard 已有 `fact_key`；如发现新的跨 shard 同事实，先报 Lead 分配 canonical 名，**不得自行改名**。

## 3. `adoption_mode` 必填规则（修 C2 的 9 条）

- 采用类事件（`deployed` / `operating` / `self_configured` / `independent_redevelopment` / `onward_supply`）：`adoption_mode` **必须至少一个值**；若原文确实看不出形态，填 `["none"]` 并在 `notes` 写 `mode_unclear`。**不得留空列表**。
- 非采用类事件（`publicity` / `learning` / `intent` / `signed` / `original_innovation` / `institutional_establishment` / `product_launch` / `ended`）：`["none"]` 或 `[]` 均合法，不视为缺失。
- 依据：F3 的 `path_type`（持续服务接入 / 独立实施 / 联合研发）直接读 `adoption_mode`，为空则整条路径判不出来。

## 4. `receiver_media_id` 处理（不要求抽取 Agent 填）

- 抽取 Agent **保持 null，不要猜**；`receiver_org_name` 必须写原文出现的机构正式名。
- 由 validation 用 `outputs/staged/receiver_org_map.parquet`（name → media_id，含匹配分数与 unmapped 标记）回填为账本列 `receiver_media_id_resolved`，**不改抽取源文件**。
- 若原文出现明确的媒体机构简称（如"浙报集团"），在 `receiver_org_name` 写原样，`notes` 可写 `alias_of=浙江日报报业集团`。

## 5. 补正（fix-up）作业协议 —— 只用于修已产出 shard 的指定行

适用：`c2_fix_plan.md` §3 列出的 21 行（shard1 8 / shard3 8 / shard2 3 / shard4 2）。

1. 只改被点名的行，**其余行逐字节不变**（改前记录文件 sha256，改后 diff 行数必须等于被点名行数）。
2. 修改依据必须回到 `documents.parquet` 原文重读，**不得**凭 context 推断或套模板。
3. 补正后重跑本 shard 自检（引证命中率、event_id 唯一、枚举、summary 计数），并更新 `summary_shard<N>.json` 的 `by_event_type` 等计数。
4. 在 `notes` 追加 `fixed_by_v12=<原因>`；run_log 追加一条（编号向 Lead 领）。
5. 交付：修改后的 `events_shard<N>.jsonl` + 一份 `outputs/extract/fix_report_shard<N>.md`（行数、改了什么、依据引文、sha256 前后）。

## 6. 影响范围声明

- 已产出的 shard1—4 中：`adoption_mode` 空列表 9 行需补正；`fact_key` 冲突 6 组需统一（shard1 8 行、shard2 3 行、shard3 8 行、shard4 2 行重叠计数见 `c2_fix_plan.md`）。
- shard5/6 产出即按 v1.2 执行，无需回溯。
- 账本、契约、F2/F3 复算由 validation 在补正后统一重跑；**任何 pass/fail 结论以重跑后为准**。
