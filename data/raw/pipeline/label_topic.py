"""整库主题标注：主流媒体系统性变革（PRD D97）。

用法：
    python scripts/label_topic.py --rebuild --workers 8
    python scripts/label_topic.py --stats-only

实现要点：
* **按主键区间切分**，每个进程用 PK 索引范围扫描（`BETWEEN a AND b`），不是全表扫 N 遍。
* 每个进程只写自己那段 id 的标注，最后各自 `COPY ... FROM STDIN` 进 `topic_label`，无锁竞争。
* 标注是派生数据：词表改了就 `--rebuild`（TRUNCATE 后重算），不动 `publication` 一行。
"""

from __future__ import annotations

import argparse
import os
import sys
import time
from collections import Counter
from multiprocessing import Pool
from pathlib import Path

import psycopg

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from media_crawl.topic import classify, load_lexicon  # noqa: E402

DSN = os.environ.get("DATABASE_URL", "postgresql://postgres@127.0.0.1:55432/media_crawl")
LEXICON_PATH = ROOT / "configs" / "lexicon" / "systemic-reform.yaml"

_COPY_SQL = (
    "COPY topic_label (publication_id, tier, score, terms, families, matched_fields, thin, dup_sha,"
    " lexicon_version) FROM STDIN"
)


def _array(values: tuple[str, ...] | list[str]) -> str:
    """PostgreSQL 数组字面量：逐项加双引号并转义内部双引号。"""
    items = ",".join('"' + str(value).replace('"', '""') + '"' for value in values)
    return "{" + items + "}"


def _copy_row(match, publication_id: int, dup_sha: str | None, version: int) -> str:
    fields = [
        str(publication_id),
        match.tier,
        str(match.score),
        _array(match.terms),
        _array(match.families),
        _array(match.matched_fields),
        "t" if match.thin else "f",
        dup_sha or "\\N",
        str(version),
    ]
    return "\t".join(fields)


def _worker(task: tuple[int, int, int, str, str]) -> dict[str, int]:
    low, high, chunk, lexicon_path, dsn = task
    lexicon = load_lexicon(lexicon_path)
    counts: Counter[str] = Counter()
    started = time.perf_counter()
    with psycopg.connect(dsn, connect_timeout=15) as conn:
        conn.execute("SET statement_timeout='0'")
        with conn.cursor(name=f"scan_{low}_{high}", row_factory=psycopg.rows.tuple_row) as cur:
            cur.execute(
                "SELECT publication_id, title, body_text, content_sha256 FROM publication"
                " WHERE publication_id BETWEEN %s AND %s",
                (low, high),
            )
            while True:
                rows = cur.fetchmany(chunk)
                if not rows:
                    break
                payload: list[str] = []
                for publication_id, title, body, digest in rows:
                    counts["scanned"] += 1
                    match = classify(lexicon, title, body)
                    if match is None:
                        continue
                    dup = (digest or "")[:12] or None
                    payload.append(_copy_row(match, publication_id, dup, lexicon.version))
                    counts["labeled"] += 1
                    counts[f"tier_{match.tier}"] += 1
                    counts["thin"] += 1 if match.thin else 0
                if payload:
                    with conn.cursor() as writer:
                        with writer.copy(_COPY_SQL) as copy:
                            copy.write("\n".join(payload) + "\n")
                del rows, payload
        conn.commit()
    counts["seconds"] = int(time.perf_counter() - started)
    return dict(counts)


def _ranges(workers: int, chunk: int, lexicon_path: Path) -> list[tuple[int, int, int, str, str]]:
    with psycopg.connect(DSN, connect_timeout=15) as conn:
        low, high = conn.execute("SELECT min(publication_id), max(publication_id) FROM publication").fetchone()
    if low is None:
        return []
    span = (high - low) // workers + 1
    tasks = []
    for index in range(workers):
        start = low + index * span
        end = min(high, start + span - 1)
        if start > high:
            break
        tasks.append((start, end, chunk, str(lexicon_path), DSN))
    return tasks


def rebuild(workers: int, chunk: int, lexicon_path: Path) -> dict[str, int]:
    tasks = _ranges(workers, chunk, lexicon_path)
    started = time.perf_counter()
    with psycopg.connect(DSN, connect_timeout=15) as conn:
        conn.execute("SET statement_timeout='0'")
        conn.execute("TRUNCATE topic_label")
        conn.commit()
    with Pool(workers) as pool:
        parts = pool.map(_worker, tasks)
    total: Counter[str] = Counter()
    for part in parts:
        total.update(part)
    total["wall_seconds"] = int(time.perf_counter() - started)
    return dict(total)


def stats() -> None:
    columns = [
        ("tier", "SELECT tier, count(*) FROM topic_label GROUP BY 1 ORDER BY 1"),
        (
            "media_type",
            "SELECT m.media_type, count(*) FROM topic_label t JOIN publication p USING (publication_id)"
            " JOIN media m USING (media_id) GROUP BY 1 ORDER BY 2 DESC",
        ),
        (
            "year",
            "SELECT extract(year FROM p.publish_date)::int, count(*) FROM topic_label t"
            " JOIN publication p USING (publication_id) GROUP BY 1 ORDER BY 1",
        ),
        (
            "families",
            "SELECT family, count(*) FROM topic_label t, unnest(t.families) AS family"
            " GROUP BY 1 ORDER BY 2 DESC",
        ),
    ]
    with psycopg.connect(DSN, connect_timeout=15) as conn:
        conn.execute("SET statement_timeout='0'")
        for name, sql in columns:
            print(f"--- {name}")
            for row in conn.execute(sql).fetchall():
                print("   ", row)
        print("--- dup")
        print("   ", conn.execute(
            "SELECT count(*) AS labeled, count(DISTINCT dup_sha) AS distinct_docs FROM topic_label"
        ).fetchone())


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--chunk", type=int, default=20000)
    parser.add_argument("--rebuild", action="store_true")
    parser.add_argument("--stats-only", action="store_true")
    parser.add_argument("--lexicon", default=str(LEXICON_PATH))
    args = parser.parse_args()
    lexicon_path = Path(args.lexicon)
    load_lexicon(lexicon_path)  # 先校验词表可解析，避免 8 个进程各自报同一个错
    if args.rebuild:
        result = rebuild(args.workers, args.chunk, lexicon_path)
        print("rebuild:", result)
    if args.stats_only or args.rebuild:
        stats()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
