# 交付说明：主流媒体系统性变革 · 筛选数据

> 交付日期：2026-11-23　批次：`20261123_0345`　词库版本：v6（`rules_hash=97ea45dff59acf7e`）
> 生成脚本：`scripts/export_handoff.py`　数据来源：PostgreSQL 快照（单事务只读）

## 一、这是什么

从 **2,220,249** 条刊发记录（199 家媒体、2024-01-01 ~ 2026-10-31 研究窗口）中，
按可解释的分层词库筛出 **6,716** 条与「主流媒体系统性变革」相关的报道（占全库
0.30%），精确同文去重后 **5,792** 组，
覆盖 **144** 家媒体。

## 二、文件清单

| 文件 | 说明 |
|---|---|
| `筛选数据.csv` | **完整数据集**，25 列含 `body_text` 正文全文（UTF-8 BOM，Excel 可直接打开） |
| `筛选数据_精简.csv` | 去掉 `body_text`/`lead` 两列，便于检索与传输 |
| `统计_筛选结果.md` | 分层 / 媒体类型 / 行政层级 / 大区 / 月份 / 头部媒体 / 子话题族 / 词频 |
| `主题规则_v6.md` | 筛选规则的人读说明（四层准入、分数、前处理、已知局限） |
| `主题规则_v6.json` | 同一套规则的机读版本（含 `rules_hash`，用于校验「数据是用哪套规则跑出来的」） |
| `样本_A.csv` / `样本_B.csv` / `样本_C.csv` / `样本_W.csv` | 每层随机 50 条抽样（固定种子），供人工判读精度 |
| `全库索引.csv.xz` | **全库抓取总量**：2,220,249 条逐条索引（id/日期/media_id/标题/路径/内容形态），xz 极限压缩，**不含正文** |
| `全库统计_按媒体.csv` | 全库按媒体：篇数、有稿天数、最早/最晚日期、站点（拼完整 URL 用） |
| `全库统计_按年月.csv` | 全库按年月：篇数、有稿媒体数 |
| `抓取任务状态.csv` | 抓取任务状态 × 错误分类计数（含主动裁剪与真实失败） |
| `全库总量统计.md` | 全库规模、三轨/层级/大区/月度分布与文件说明 |
| `code/topic.py` | 筛选实现（`normalize` / `classify` / 就近共现 / 署名尾注清洗） |
| `code/label_topic.py` | 整库并行标注脚本（按 `publication_id` 区间切分 + `COPY`） |
| `lexicon/systemic-reform.yaml` | 词库源文件（分层与词数见规则 JSON 的 `admit`） |
| `manifest.json` | 每个文件的行数、字节数、SHA-256，以及批次号、快照 ID、库总量 |

## 三、字段说明（筛选数据.csv）

| 列 | 含义 |
|---|---|
| `publication_id` | 主键，可回主库 `publication` 表取全部字段 |
| `tier` / `score` | 命中层级（A/B/C/W，W=印记词稿）与**同规则内部排序分**（不同层不可比，B 层满分 110） |
| `terms` / `families` / `matched_fields` | 命中的词 / 词族 / 命中位置（`title`、`body`、`both`） |
| `dup_sha` | 12 位历史展示前缀；完整哈希看 `content_sha256_full` |
| `media_id` / `official_name` / `media_type` / `level` / `region` / `province` | 媒体维表字段（层级=中央/省/市，区域=东/南/西/北/中） |
| `publish_date` | 刊发日期（研究窗口内，越窗行为 0） |
| `title` / `author` / `source_label` / `canonical_url` | 标题、署名、来源标签、规范 URL |
| `content_sha256_full` | 正文完整哈希（同值即精确同文） |
| `content_kind` / `text_kind` / `date_source` | 内容形态（article/video）、文本形态（全文/列表摘要/视频简介）、日期证据来源 |
| `body_text` | 正文全文（数字报按版面分栏，可能含栏目名残留） |

## 四、怎么复核（三步）

1. **看规模与结构**：`统计_筛选结果.md` 的分层/媒体/月份表是否与你的预期一致。
2. **看精度**：`样本_A/B/C.csv` 每层 50 条，逐条判「是否与主流媒体系统性变革有关」，统计准确率；
   已知边界情况写在 `主题规则_v6.md` 的「已知局限」。
3. **看可复现性**：`主题规则_v6.json` 里的 `rules_hash` 与 `manifest.json` 记的 `lexicon_version` 必须与数据同源；
   任何一次重跑都应得到同一 `rules_hash`。

## 五、全库抓取数据怎么用

- 只想核对规模：看 `全库总量统计.md` 与 `全库统计_按媒体.csv`（199 家 × 篇数/有稿天数/首末日期）。
- 想自己重新筛选：用 `全库索引.csv.xz`（2,220,249 条，不含正文）+ `全库统计_按媒体.csv` 的「站点」列拼回 URL，
  再回主库 `publication` 表（`publication_id` 为键）取 `body_text` 复核；正文未随包分发是版权与体积两方面的考虑。
- 读取方式：`pandas.read_csv("全库索引.csv.xz", compression="xz")`；或无 pandas 时用 7-Zip 解压成 CSV 再用 Excel（约 3 GB）。

## 六、已知局限（请勿直接宣称精度）

- **A 层**目测精度最高（核心词直接命中），**B 层次之**（行业专有词 + 就近媒体主体词），**C 层最宽**（边缘词 + 2 词共现），
  三层精度不同，**不要合并成一个「准确率」**。
- 两例已知偏宽样本已写入规则文件：`publication_id=2031584`（国际新闻滚动稿因「新闻客户端」进 B）、
  `1212966`（节目在法国主流媒体播出进 C）。
- 历史行（2026-11-22 之前入库）的 `date_source`/`text_kind` 为空属预期（未回填，避免制造伪证据）；新采集自动写入。
- 约 991 条空标题来自「方正/华文数字报」模板（页面本身不输出标题字段），这类稿子靠正文与命中词仍可判读。

## 六、复现命令

```bash
export DATABASE_URL=postgresql://postgres@127.0.0.1:55432/media_crawl
PYTHONPATH=src PYTHONUTF8=1 ./.venv/Scripts/python.exe scripts/label_topic.py --rebuild --workers 8
PYTHONPATH=src PYTHONUTF8=1 ./.venv/Scripts/python.exe scripts/emit_topic_rules.py      # 生成规则摘要 + 文档
PYTHONPATH=src PYTHONUTF8=1 ./.venv/Scripts/python.exe scripts/export_batch.py --batch-id 20261123_0345
PYTHONPATH=src PYTHONUTF8=1 ./.venv/Scripts/python.exe scripts/export_handoff.py --batch 20261123_0345
```
