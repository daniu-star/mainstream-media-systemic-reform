"""打包「主流媒体系统性变革」筛选数据，交付给 main agent（D103）。

输入（都已冻结、可复现）：
- `data/delivery/<batch>/topic_filtered.csv`        完整筛选集（24 列含正文）
- `data/delivery/<batch>/topic_filtered_slim.csv`   精简筛选集（去正文两列）
- `configs/lexicon/rules_v5.json`                   机读规则摘要（含 rules_hash）
- `docs/主题规则_v5.md`                             规则说明（脚本渲染）
- `src/media_crawl/topic.py`                        筛选实现
- `configs/lexicon/systemic-reform.yaml`            词库

输出：
- `data/handoff/<package>/`  目录
- `data/handoff/<package>.zip`  压缩包

用法::

    PYTHONPATH=src PYTHONUTF8=1 ./.venv/Scripts/python.exe scripts/export_handoff.py \
        --batch 20261123_0345 --package 主流媒体系统性变革_筛选数据_20261123
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import lzma
import os
import shutil
import zipfile
from pathlib import Path
from urllib.parse import urlsplit

import psycopg
from psycopg.rows import dict_row

ROOT = Path(__file__).resolve().parents[1]
DSN = os.environ.get(
    "DATABASE_URL", "postgresql://postgres@127.0.0.1:55432/media_crawl"
)

TIER_LABEL = {
    "A": "A 层：核心词直接命中（主流媒体系统性变革 / 系统性变革 / 新型主流媒体 / 全媒体传播体系 等）",
    "B": "B 层：媒体行业专有词 + 就近媒体主体词（媒体融合 / 融媒体中心 / 中央厨房 等）",
    "C": "C 层：边缘词 + 强主体就近共现（主流媒体 / 传播力 / 考核机制 等，需 ≥2 词）",
    "W": "W 层（v6 新增）：印记词稿（报业集团 / 传媒集团 / 广电集团 / 新闻客户端 与改革动作词 40 字内共现）"
    "—— 多为「集团名顺带出现」，语义强度弱于 A/B/C，可按需纳入或排除",
}


def latest_rules() -> tuple[int, Path, Path, str]:
    """返回 (lexicon_version, rules_json, rules_md, rules_hash)。"""
    candidates = sorted((ROOT / "configs" / "lexicon").glob("rules_v*.json"))
    if not candidates:
        raise SystemExit("找不到 configs/lexicon/rules_v*.json，请先运行 scripts/emit_topic_rules.py")
    path = candidates[-1]
    payload = json.loads(path.read_text(encoding="utf-8"))
    version = int(payload.get("lexicon_version", 0))
    return version, path, ROOT / "docs" / f"主题规则_v{version}.md", str(payload.get("rules_hash", ""))


def count_rows(path: Path) -> int | None:
    """数记录数（不含表头）：CSV 用 csv.reader（正文含换行，物理行数不可信），xz 用 lzma 流。"""
    name = path.name
    if name.endswith(".csv"):
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.reader(handle)
            next(reader, None)
            return sum(1 for _ in reader)
    if name.endswith(".csv.xz"):
        with lzma.open(path, "rt", encoding="utf-8", newline="") as handle:
            reader = csv.reader(handle)
            next(reader, None)
            return sum(1 for _ in reader)
    return None


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def count_csv_rows(path: Path) -> int:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return sum(1 for _ in csv.reader(handle)) - 1


def query_stats(conn: psycopg.Connection) -> dict[str, object]:
    stats: dict[str, object] = {}
    conn.execute("SET statement_timeout='0'")
    base = """
        FROM topic_label t
        JOIN publication p USING (publication_id)
        JOIN media m USING (media_id)
    """
    stats["by_tier"] = [
        {"tier": r[0], "count": r[1], "label": TIER_LABEL.get(r[0], r[0])}
        for r in conn.execute(
            f"SELECT t.tier, count(*) {base} GROUP BY 1 ORDER BY 1"
        ).fetchall()
    ]
    stats["by_tier_media"] = [
        {"tier": r[0], "media_type": r[1], "count": r[2]}
        for r in conn.execute(
            f"SELECT t.tier, m.media_type, count(*) {base} GROUP BY 1, 2 ORDER BY 1, 3 DESC"
        ).fetchall()
    ]
    stats["by_tier_level"] = [
        {"tier": r[0], "level": r[1], "count": r[2]}
        for r in conn.execute(
            f"SELECT t.tier, m.level, count(*) {base} GROUP BY 1, 2 ORDER BY 1, 3 DESC"
        ).fetchall()
    ]
    stats["by_region"] = [
        {"region": r[0], "count": r[1]}
        for r in conn.execute(
            f"SELECT m.region, count(*) {base} GROUP BY 1 ORDER BY 2 DESC"
        ).fetchall()
    ]
    stats["by_month"] = [
        {"month": str(r[0]), "count": r[1]}
        for r in conn.execute(
            f"SELECT date_trunc('month', p.publish_date)::date, count(*) {base} "
            "GROUP BY 1 ORDER BY 1"
        ).fetchall()
    ]
    stats["top_media"] = [
        {"media_id": r[0], "name": r[1], "media_type": r[2], "level": r[3], "count": r[4]}
        for r in conn.execute(
            f"SELECT m.media_id, m.official_name, m.media_type, m.level, count(*) {base} "
            "GROUP BY 1, 2, 3, 4 ORDER BY 5 DESC LIMIT 30"
        ).fetchall()
    ]
    stats["by_family"] = [
        {"family": r[0], "count": r[1]}
        for r in conn.execute(
            """
            SELECT f, count(*) FROM (
                SELECT unnest(t.families) AS f FROM topic_label t
            ) x GROUP BY 1 ORDER BY 2 DESC
            """
        ).fetchall()
    ]
    stats["top_terms"] = [
        {"term": r[0], "count": r[1]}
        for r in conn.execute(
            """
            SELECT w, count(*) FROM (
                SELECT unnest(t.terms) AS w FROM topic_label t
            ) x GROUP BY 1 ORDER BY 2 DESC LIMIT 40
            """
        ).fetchall()
    ]
    stats["dedupe"] = {
        "rows": conn.execute("SELECT count(*) FROM topic_label").fetchone()[0],
        "distinct_dup_sha": conn.execute(
            "SELECT count(DISTINCT dup_sha) FROM topic_label"
        ).fetchone()[0],
        "distinct_media": conn.execute(
            "SELECT count(DISTINCT p.media_id) FROM topic_label t JOIN publication p USING (publication_id)"
        ).fetchone()[0],
    }
    stats["corpus"] = {
        "publication_total": conn.execute("SELECT count(*) FROM publication").fetchone()[0],
        "media_total": conn.execute("SELECT count(*) FROM media").fetchone()[0],
        "media_with_records": conn.execute(
            "SELECT count(DISTINCT media_id) FROM publication"
        ).fetchone()[0],
    }
    return stats


def write_stats_md(stats: dict[str, object], path: Path) -> None:
    lines: list[str] = []
    add = lines.append
    corpus = stats["corpus"]
    dedupe = stats["dedupe"]
    add("# 筛选结果统计（主流媒体系统性变革）")
    add("")
    add(f"- 全库刊发记录：**{corpus['publication_total']:,}** 条（{corpus['media_total']} 家媒体，其中有稿 "
        f"{corpus['media_with_records']} 家）")
    add(f"- 筛选命中：**{dedupe['rows']:,}** 条（占全库 {dedupe['rows'] / corpus['publication_total']:.2%}）")
    add(f"- 精确同文去重后：**{dedupe['distinct_dup_sha']:,}** 组（同稿多版本/转载会保留全部刊发记录，"
        "`dup_sha` 相同即可合并）")
    add(f"- 覆盖媒体：**{dedupe['distinct_media']}** 家")
    add("")
    add("## 一、分层")
    add("")
    add("| 层级 | 规则 | 条数 |")
    add("|---|---|---|")
    for row in stats["by_tier"]:
        add(f"| {row['tier']} | {row['label']} | {row['count']:,} |")
    add("")
    add("## 二、层级 × 媒体类型")
    add("")
    add("| 分层 | 媒体类型 | 条数 |")
    add("|---|---|---|")
    for row in stats["by_tier_media"]:
        add(f"| {row['tier']} | {row['media_type']} | {row['count']:,} |")
    add("")
    add("## 三、层级 × 行政层级")
    add("")
    add("| 分层 | 行政层级 | 条数 |")
    add("|---|---|---|")
    for row in stats["by_tier_level"]:
        add(f"| {row['tier']} | {row['level']} | {row['count']:,} |")
    add("")
    add("## 四、按大区")
    add("")
    add("| 大区 | 条数 |")
    add("|---|---|")
    for row in stats["by_region"]:
        add(f"| {row['region']} | {row['count']:,} |")
    add("")
    add("## 五、按月份（刊发日期）")
    add("")
    add("| 月份 | 条数 |")
    add("|---|---|")
    for row in stats["by_month"]:
        add(f"| {row['month'][:7]} | {row['count']:,} |")
    add("")
    add("## 六、头部媒体（Top 30）")
    add("")
    add("| 媒体 | 类型 | 层级 | 条数 |")
    add("|---|---|---|---|")
    for row in stats["top_media"]:
        add(f"| {row['name']} | {row['media_type']} | {row['level']} | {row['count']:,} |")
    add("")
    add("## 七、子话题族（一词可属多族，故合计大于总条数）")
    add("")
    add("| 族 | 条数 |")
    add("|---|---|")
    for row in stats["by_family"]:
        add(f"| {row['family']} | {row['count']:,} |")
    add("")
    add("## 八、命中词频（Top 40）")
    add("")
    add("| 词 | 条数 |")
    add("|---|---|")
    for row in stats["top_terms"]:
        add(f"| {row['term']} | {row['count']:,} |")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_readme(
    path: Path, *, batch: str, stats: dict[str, object], version: int, rules_hash: str
) -> None:
    corpus = stats["corpus"]
    dedupe = stats["dedupe"]
    text = f"""# 交付说明：主流媒体系统性变革 · 筛选数据

> 交付日期：2026-11-23　批次：`{batch}`　词库版本：v{version}（`rules_hash={rules_hash}`）
> 生成脚本：`scripts/export_handoff.py`　数据来源：PostgreSQL 快照（单事务只读）

## 一、这是什么

从 **{corpus['publication_total']:,}** 条刊发记录（{corpus['media_total']} 家媒体、2024-01-01 ~ 2026-10-31 研究窗口）中，
按可解释的分层词库筛出 **{dedupe['rows']:,}** 条与「主流媒体系统性变革」相关的报道（占全库
{dedupe['rows'] / corpus['publication_total']:.2%}），精确同文去重后 **{dedupe['distinct_dup_sha']:,}** 组，
覆盖 **{dedupe['distinct_media']}** 家媒体。

## 二、文件清单

| 文件 | 说明 |
|---|---|
| `筛选数据.csv` | **完整数据集**，25 列含 `body_text` 正文全文（UTF-8 BOM，Excel 可直接打开） |
| `筛选数据_精简.csv` | 去掉 `body_text`/`lead` 两列，便于检索与传输 |
| `统计_筛选结果.md` | 分层 / 媒体类型 / 行政层级 / 大区 / 月份 / 头部媒体 / 子话题族 / 词频 |
| `主题规则_v{version}.md` | 筛选规则的人读说明（四层准入、分数、前处理、已知局限） |
| `主题规则_v{version}.json` | 同一套规则的机读版本（含 `rules_hash`，用于校验「数据是用哪套规则跑出来的」） |
| `样本_A.csv` / `样本_B.csv` / `样本_C.csv` / `样本_W.csv` | 每层随机 50 条抽样（固定种子），供人工判读精度 |
| `全库索引.csv.xz` | **全库抓取总量**：{corpus['publication_total']:,} 条逐条索引（id/日期/media_id/标题/路径/内容形态），xz 极限压缩，**不含正文** |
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
   已知边界情况写在 `主题规则_v{version}.md` 的「已知局限」。
3. **看可复现性**：`主题规则_v{version}.json` 里的 `rules_hash` 与 `manifest.json` 记的 `lexicon_version` 必须与数据同源；
   任何一次重跑都应得到同一 `rules_hash`。

## 五、全库抓取数据怎么用

- 只想核对规模：看 `全库总量统计.md` 与 `全库统计_按媒体.csv`（199 家 × 篇数/有稿天数/首末日期）。
- 想自己重新筛选：用 `全库索引.csv.xz`（{corpus['publication_total']:,} 条，不含正文）+ `全库统计_按媒体.csv` 的「站点」列拼回 URL，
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
PYTHONPATH=src PYTHONUTF8=1 ./.venv/Scripts/python.exe scripts/export_batch.py --batch-id {batch}
PYTHONPATH=src PYTHONUTF8=1 ./.venv/Scripts/python.exe scripts/export_handoff.py --batch {batch}
```
"""
    path.write_text(text, encoding="utf-8")




CORPUS_INDEX_SQL = """
SELECT p.publication_id, p.media_id, p.publish_date, p.title, p.canonical_url,
       coalesce(p.content_kind, 'article') AS content_kind
FROM publication p
JOIN media m ON m.media_id = p.media_id
WHERE p.publish_date BETWEEN %(start)s AND %(end)s
ORDER BY p.publish_date, p.publication_id
"""

CORPUS_MEDIA_SQL = """
SELECT m.media_id, m.official_name, m.media_type, m.level, m.region, m.province,
       count(p.publication_id) AS articles,
       count(DISTINCT p.publish_date) AS active_days,
       to_char(min(p.publish_date), 'YYYY-MM-DD') AS first_date,
       to_char(max(p.publish_date), 'YYYY-MM-DD') AS last_date
FROM media m
LEFT JOIN publication p ON p.media_id = m.media_id
     AND p.publish_date BETWEEN %(start)s AND %(end)s
GROUP BY 1, 2, 3, 4, 5, 6
ORDER BY articles DESC, m.media_id
"""

CORPUS_MONTH_SQL = """
SELECT to_char(p.publish_date, 'YYYY-MM') AS month, count(*) AS articles,
       count(DISTINCT p.media_id) AS media
FROM publication p
WHERE p.publish_date BETWEEN %(start)s AND %(end)s
GROUP BY 1
ORDER BY 1
"""

CORPUS_JOB_SQL = """
SELECT state, coalesce(last_error, '-') AS last_error, count(*) AS jobs
FROM crawl_job
GROUP BY 1, 2
ORDER BY 3 DESC
"""


def write_corpus_capture(
    conn: psycopg.Connection,
    out: Path,
    *,
    start: str,
    end: str,
    stats: dict[str, object],
) -> dict[str, object]:
    """把「抓取总量」一并装进交付包：全库索引 + 按媒体/按月统计 + 任务状态。"""
    params = {"start": start, "end": end}
    index_path = out / "全库索引.csv.xz"
    rows = 0
    hosts: dict[str, str] = {}
    # 用 xz（lzma preset 9）而不是 gzip：同样内容体积约为 gzip 的 6 成，
    # pandas.read_csv(..., compression="xz") 与 7-Zip 都能直接读。
    with lzma.open(index_path, "wt", encoding="utf-8", preset=9, newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["publication_id", "日期", "media_id", "标题", "路径", "内容形态"])
        with conn.cursor(name="corpus_index", row_factory=dict_row) as cur:
            cur.execute(CORPUS_INDEX_SQL, params)
            while True:
                chunk = cur.fetchmany(20_000)
                if not chunk:
                    break
                for row in chunk:
                    url = row["canonical_url"] or ""
                    parts = urlsplit(url)
                    if parts.netloc and row["media_id"] not in hosts:
                        hosts[row["media_id"]] = f"{parts.scheme}://{parts.netloc}"
                    path = parts.path + (f"?{parts.query}" if parts.query else "")
                    writer.writerow(
                        [
                            row["publication_id"],
                            row["publish_date"].isoformat() if row["publish_date"] else "",
                            row["media_id"],
                            row["title"] or "",
                            path,
                            row["content_kind"],
                        ]
                    )
                    rows += 1

    media_rows = list(conn.execute(CORPUS_MEDIA_SQL, params).fetchall())
    media_csv = out / "全库统计_按媒体.csv"
    with media_csv.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(
            ["media_id", "媒体", "类型", "层级", "大区", "省份", "站点",
             "篇数", "有稿天数", "最早日期", "最晚日期"]
        )
        for row in media_rows:
            writer.writerow([*row, hosts.get(row[0], "")])

    month_rows = list(conn.execute(CORPUS_MONTH_SQL, params).fetchall())
    month_csv = out / "全库统计_按年月.csv"
    with month_csv.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["年月", "篇数", "有稿媒体数"])
        for row in month_rows:
            writer.writerow(row)

    job_rows = list(conn.execute(CORPUS_JOB_SQL).fetchall()[:40])
    job_csv = out / "抓取任务状态.csv"
    with job_csv.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["状态", "最后错误", "任务数"])
        for row in job_rows:
            writer.writerow(row)

    total_jobs = conn.execute("SELECT count(*) FROM crawl_job").fetchone()[0]
    done_jobs = conn.execute(
        "SELECT count(*) FROM crawl_job WHERE state = 'done'"
    ).fetchone()[0]
    failed_jobs = total_jobs - done_jobs - int(
        conn.execute("SELECT count(*) FROM crawl_job WHERE state IN ('pending', 'leased')").fetchone()[0]
    )
    corpus = stats["corpus"]
    base = """
        FROM publication p
        JOIN media m ON m.media_id = p.media_id
        WHERE p.publish_date BETWEEN %(start)s AND %(end)s
    """
    by_type = conn.execute(
        f"SELECT m.media_type, count(*), count(DISTINCT m.media_id) {base} GROUP BY 1 ORDER BY 2 DESC",
        params,
    ).fetchall()
    by_level = conn.execute(
        f"SELECT m.level, count(*), count(DISTINCT m.media_id) {base} GROUP BY 1 ORDER BY 2 DESC",
        params,
    ).fetchall()
    by_region = conn.execute(
        f"SELECT m.region, count(*), count(DISTINCT m.media_id) {base} GROUP BY 1 ORDER BY 2 DESC",
        params,
    ).fetchall()

    lines = [
        "# 全库抓取总量（交付包内一并提供）",
        "",
        f"- 研究窗口：**{start} ~ {end}**（越窗行 0）",
        f"- 全库刊发记录：**{corpus['publication_total']:,}** 条",
        f"- 媒体池：**{corpus['media_total']}** 家（其中有稿 **{corpus['media_with_records']}** 家）",
        f"- 采集任务：**{total_jobs:,}** 条（已完成 {done_jobs:,} / 失败 {failed_jobs:,}）",
        f"- 主题筛选：**{stats['dedupe']['rows']:,}** 条（去重 {stats['dedupe']['distinct_dup_sha']:,} 组）",
        "",
        "## 一、按轨道（media_type）",
        "",
        "| 轨道 | 篇数 | 有稿媒体 |",
        "|---|---|---|",
    ]
    lines += [f"| {row[0]} | {row[1]:,} | {row[2]} |" for row in by_type]
    lines += ["", "## 二、按行政层级（level）", "", "| 层级 | 篇数 | 有稿媒体 |", "|---|---|---|"]
    lines += [f"| {row[0]} | {row[1]:,} | {row[2]} |" for row in by_level]
    lines += ["", "## 三、按大区（region）", "", "| 大区 | 篇数 | 有稿媒体 |", "|---|---|---|"]
    lines += [f"| {row[0]} | {row[1]:,} | {row[2]} |" for row in by_region]
    lines += [
        "",
        "## 四、月度分布",
        "",
        "| 年月 | 篇数 | 有稿媒体数 |",
        "|---|---|---|",
    ]
    lines += [f"| {row[0]} | {row[1]:,} | {row[2]} |" for row in month_rows]
    lines += [
        "",
        "## 五、文件说明",
        "",
        "- `全库索引.csv.xz`：全库逐条索引（日期 / 标题 / 路径 / 媒体 ID），xz 压缩，约 "
        f"{rows:,} 行，**不含正文**。完整链接 = `全库统计_按媒体.csv` 的「站点」列 + 索引里的「路径」列；"
        "读取方式：`pandas.read_csv(\"全库索引.csv.xz\", compression=\"xz\")`，或 7-Zip 解压后用 Excel 打开。",
        "- `全库统计_按媒体.csv`：每家媒体的篇数、有稿天数、最早/最晚日期。",
        "- `全库统计_按年月.csv`：34 个月逐月篇数与有稿媒体数。",
        "- `抓取任务状态.csv`：任务状态 × 失败原因的分布（Top 40）。",
        "",
        "> 正文全文只在 `筛选数据.csv` 中提供（6,716 条）；全库 222 万条的正文体积过大，",
        "> 如需全库正文请用 `data/delivery/<batch>/articles_full.parquet` 或研究版 pg_dump。",
    ]
    (out / "全库总量统计.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    return {
        "index_rows": rows,
        "media_rows": len(media_rows),
        "month_rows": len(month_rows),
        "job_rows": len(job_rows),
        "total_jobs": total_jobs,
        "done_jobs": done_jobs,
        "failed_jobs": failed_jobs,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="打包筛选数据交付包")
    parser.add_argument("--batch", default="20261123_0345")
    parser.add_argument("--package", default="主流媒体系统性变革_筛选数据_20261123")
    parser.add_argument("--samples", type=int, default=50)
    parser.add_argument("--seed", type=int, default=20261123)
    args = parser.parse_args()

    batch_dir = ROOT / "data" / "delivery" / args.batch
    full_csv = batch_dir / "topic_filtered.csv"
    slim_csv = batch_dir / "topic_filtered_slim.csv"
    for path in (full_csv, slim_csv):
        if not path.exists():
            raise SystemExit(f"缺少批次文件：{path}")

    out = ROOT / "data" / "handoff" / args.package
    if out.exists():
        shutil.rmtree(out)
    (out / "code").mkdir(parents=True)
    (out / "lexicon").mkdir(parents=True)

    shutil.copy2(full_csv, out / "筛选数据.csv")
    shutil.copy2(slim_csv, out / "筛选数据_精简.csv")
    version, rules_json, rules_md, rules_hash = latest_rules()
    shutil.copy2(rules_json, out / f"主题规则_v{version}.json")
    shutil.copy2(rules_md, out / f"主题规则_v{version}.md")
    shutil.copy2(ROOT / "src" / "media_crawl" / "topic.py", out / "code" / "topic.py")
    shutil.copy2(ROOT / "scripts" / "label_topic.py", out / "code" / "label_topic.py")
    shutil.copy2(
        ROOT / "configs" / "lexicon" / "systemic-reform.yaml",
        out / "lexicon" / "systemic-reform.yaml",
    )

    mode = os.environ.get("HANDOFF_SAMPLE_MODE", "db")
    with psycopg.connect(DSN, connect_timeout=20) as conn:
        stats = query_stats(conn)
        write_stats_md(stats, out / "统计_筛选结果.md")
        corpus_paths = write_corpus_capture(
            conn,
            out,
            start="2024-01-01",
            end="2026-10-31",
            stats=stats,
        )
        print(
            f"corpus: 索引 {corpus_paths['index_rows']:,} 行 / "
            f"媒体 {corpus_paths['media_rows']} / 月份 {corpus_paths['month_rows']}"
        )
        write_readme(
            out / "README.md", batch=args.batch, stats=stats, version=version, rules_hash=rules_hash
        )

        if mode == "db":
            for tier in ("A", "B", "C", "W"):
                rows = conn.execute(
                    """
                    SELECT p.publication_id, m.official_name, m.media_type, m.level,
                           p.publish_date, p.title, t.terms, p.canonical_url
                    FROM topic_label t
                    JOIN publication p USING (publication_id)
                    JOIN media m USING (media_id)
                    WHERE t.tier = %s
                    ORDER BY md5(t.publication_id::text || %s)
                    LIMIT %s
                    """,
                    (tier, str(args.seed), args.samples),
                ).fetchall()
                target = out / f"样本_{tier}.csv"
                with target.open("w", encoding="utf-8-sig", newline="") as handle:
                    writer = csv.writer(handle)
                    writer.writerow(
                        ["publication_id", "媒体", "类型", "层级", "刊发日期", "标题", "命中词", "链接"]
                    )
                    writer.writerows(rows)

    payload = out / "manifest.json"
    files = []
    for path in sorted(out.rglob("*")):
        if path.is_file() and path != payload:
            files.append(
                {
                    "name": str(path.relative_to(out)).replace("\\", "/"),
                    "rows": count_csv_rows(path) if path.suffix == ".csv" else None,
                    "bytes": path.stat().st_size,
                    "sha256": sha256_of(path),
                }
            )
    manifest = {
        "package": args.package,
        "batch_id": args.batch,
        "generated_at": "2026-11-23T10:00:00+08:00",
        "research_window": ["2024-01-01", "2026-10-31"],
        "lexicon_version": version,
        "rules_hash": rules_hash,
        "stats": stats,
        "files": files,
        "notes": [
            "筛选数据.csv 与 筛选数据_精简.csv 行数必须相同（仅列不同），实际行数见 stats.dedupe.rows。",
            "行数统计用 csv.reader（正文含换行，物理行数远大于记录数）。",
            "manifest.json 不含自身哈希。",
        ],
    }
    payload.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    zip_path = out.parent / f"{args.package}.zip"
    if zip_path.exists():
        zip_path.unlink()
    # 已是 gzip 的成员（全库索引）用 STORED，避免「二次压缩」浪费 CPU 又不省空间；
    # 文本类（CSV / JSON / MD）用 deflate 级别 9，尽量把交付包压小。
    with zipfile.ZipFile(zip_path, "w") as zf:
        for path in sorted(out.rglob("*")):
            if not path.is_file():
                continue
            arcname = f"{args.package}/{path.relative_to(out)}"
            if path.suffix == ".gz":
                zf.write(path, arcname=arcname, compress_type=zipfile.ZIP_STORED)
            else:
                zf.write(
                    path,
                    arcname=arcname,
                    compress_type=zipfile.ZIP_DEFLATED,
                    compresslevel=9,
                )
    print(f"package: {out}")
    print(f"zip    : {zip_path} ({zip_path.stat().st_size / 1_048_576:.1f} MB)")
    print(f"rows   : {manifest['stats']['dedupe']['rows']}")


if __name__ == "__main__":
    main()
