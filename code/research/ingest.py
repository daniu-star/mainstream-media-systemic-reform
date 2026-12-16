"""T0.1 建库与对账：全库 Parquet -> documents；筛选 CSV -> filtered；全库索引 -> index_stage。

写入域（roster R1）：outputs/staged/ 与 outputs/audit/。
只读输入：data/delivery/... 与 data/handoff/...，不修改。

设计要点
--------
1. 用 DuckDB 直读 Parquet（2.54GB / 112 row groups），`SET threads=8; memory_limit='6GB'`，
   不逐篇 Python 循环查库。
2. `documents` 保留 body_text 全文（后续语义抽取要引原文），并派生 body_len、ym。
3. `filtered` 的 body_text 用 CSV 内版本，再与 documents 做全量一致性核对（≥200 篇的要求由全量核对覆盖）。
4. `index_stage` 由 全库索引.csv.xz 流式转 Parquet（6 列，不含正文），只用于 EOF 对账与"库里没有"判断。
5. 四基线数字：2,220,249 / 6,716 / 5,792 / 144；不符即 FAIL，写入 ingest_report.json。

用法
----
    PYTHONUTF8=1 ./.venv/Scripts/python.exe 正式研究/code/ingest.py --dry-run
    PYTHONUTF8=1 ./.venv/Scripts/python.exe 正式研究/code/ingest.py
    PYTHONUTF8=1 ./.venv/Scripts/python.exe 正式研究/code/ingest.py --skip-index   # 跳过 xz 转换
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import json
import lzma
import os
import sys
import time
from pathlib import Path

import duckdb
import pandas as pd

# --------------------------------------------------------------------------- 路径
CODE = Path(__file__).resolve()
ROOT = CODE.parents[1]                     # 正式研究/
PROJECT = ROOT.parent                      # 主流媒体系统性变革/
STAGED = ROOT / "outputs" / "staged"
AUDIT = ROOT / "outputs" / "audit"

SRC_PARQUET = PROJECT / "data/delivery/20261123_0345/articles_full.parquet"
SRC_FILTERED = PROJECT / "data/handoff/主流媒体系统性变革_筛选数据_20261123_v6/筛选数据.csv"
SRC_INDEX = PROJECT / "data/handoff/主流媒体系统性变革_筛选数据_20261123_v6/全库索引.csv.xz"

DOCUMENTS = STAGED / "documents.parquet"
FILTERED = STAGED / "filtered.parquet"
INDEX_STAGE = STAGED / "index_stage.parquet"
REPORT = AUDIT / "ingest_report.json"

SCRIPT_VERSION = "1.0.0"

# 基线数字（任务书 + 01 勘察报告三方一致的数字）
BASELINES = {
    "all_rows": 2_220_249,
    "filtered_rows": 6_716,
    "filtered_dup_groups": 5_792,
    "filtered_media": 144,
    "tier": {"A": 2677, "B": 2803, "C": 560, "W": 676},
    "window": ("2024-01-01", "2026-10-31"),
}

DOC_COLS = [  # 任务书指定的 14 列
    ("publication_id", "BIGINT"),
    ("media_id", "VARCHAR"),
    ("title", "VARCHAR"),
    ("publish_date", "DATE"),
    ("date_precision", "VARCHAR"),
    ("published_at", "TIMESTAMPTZ"),
    ("body_text", "VARCHAR"),
    ("content_sha256", "VARCHAR"),
    ("content_kind", "VARCHAR"),
    ("text_kind", "VARCHAR"),
    ("canonical_url", "VARCHAR"),
    ("media_url", "VARCHAR"),
    ("source_label", "VARCHAR"),
    ("quality_state", "VARCHAR"),
]

INDEX_COLS = ["publication_id", "日期", "media_id", "标题", "路径", "内容形态"]
INDEX_COLS_EN = ["publication_id", "pub_date", "media_id", "title", "path", "content_kind"]


# --------------------------------------------------------------------------- 工具
def now_iso() -> str:
    return dt.datetime.now().astimezone().isoformat(timespec="seconds")


def file_fingerprint(p: Path, with_sha256: bool = True) -> dict:
    """size + mtime + sha256（sha256 用于 input_hash 基础）。"""
    if not p.exists():
        return {"path": str(p.relative_to(PROJECT)), "exists": False}
    st = p.stat()
    fp = {
        "path": str(p.relative_to(PROJECT)),
        "exists": True,
        "size_bytes": st.st_size,
        "mtime": dt.datetime.fromtimestamp(st.st_mtime).astimezone().isoformat(timespec="seconds"),
    }
    if with_sha256:
        h = hashlib.sha256()
        with p.open("rb") as f:
            for chunk in iter(lambda: f.read(1 << 22), b""):
                h.update(chunk)
        fp["sha256"] = h.hexdigest()
    return fp


def connect() -> duckdb.DuckDBPyConnection:
    con = duckdb.connect()
    con.execute("SET threads=8; SET memory_limit='6GB'; SET preserve_insertion_order=false;")
    return con


def q(con: duckdb.DuckDBPyConnection, sql: str):
    return con.execute(sql).fetchall()


def one(con, sql):
    row = con.execute(sql).fetchone()
    return row[0] if row else None


# --------------------------------------------------------------------------- 建表
def build_documents(con: duckdb.DuckDBPyConnection) -> dict:
    """Parquet -> staging/documents.parquet（14 列 + body_len + ym）。"""
    print(f"[ingest] documents <- {SRC_PARQUET.relative_to(PROJECT)}")
    t0 = time.time()
    sel = ", ".join(f"{c}" for c, _ in DOC_COLS)
    if DOCUMENTS.exists():
        DOCUMENTS.unlink()  # COPY TO 不覆盖已有文件（DuckDB 行为随版本变化，显式删更稳）
    con.execute(
        f"""
        COPY (
            SELECT {sel},
                   length(body_text)                        AS body_len,
                   strftime(publish_date, '%Y-%m')          AS ym
            FROM read_parquet('{SRC_PARQUET.as_posix()}')
        ) TO '{DOCUMENTS.as_posix()}' (FORMAT PARQUET, COMPRESSION ZSTD);
        """
    )
    elapsed = round(time.time() - t0, 1)
    print(f"[ingest] documents done in {elapsed}s  size={DOCUMENTS.stat().st_size/2**30:.2f}GiB")

    con.execute(f"CREATE OR REPLACE VIEW documents AS SELECT * FROM read_parquet('{DOCUMENTS.as_posix()}')")
    stats = {
        "rows": one(con, "SELECT count(*) FROM documents"),
        "cols": [r[0] for r in q(con, "DESCRIBE SELECT * FROM documents")],
        "size_bytes": DOCUMENTS.stat().st_size,
        "runtime_seconds": elapsed,
    }
    # 空值率
    cols = stats["cols"]
    nulls = q(
        con,
        "SELECT " + ", ".join(f"count(*) FILTER (WHERE {c} IS NULL)" for c in cols) + " FROM documents",
    )[0]
    stats["null_counts"] = dict(zip(cols, nulls))
    stats["null_rates"] = {c: round(n / stats["rows"], 6) for c, n in zip(cols, nulls)}
    # 窗口与分布
    stats["date_min"], stats["date_max"] = q(
        con, "SELECT min(publish_date)::VARCHAR, max(publish_date)::VARCHAR FROM documents"
    )[0]
    stats["rows_outside_window"] = one(
        con,
        "SELECT count(*) FROM documents WHERE publish_date < DATE '2024-01-01' OR publish_date > DATE '2026-10-31'",
    )
    stats["media_count"] = one(con, "SELECT count(DISTINCT media_id) FROM documents")
    stats["content_kind"] = dict(
        q(con, "SELECT content_kind, count(*) FROM documents GROUP BY 1 ORDER BY 2 DESC")
    )
    stats["date_precision"] = dict(
        q(con, "SELECT date_precision, count(*) FROM documents GROUP BY 1 ORDER BY 2 DESC")
    )
    stats["body_empty"] = one(con, "SELECT count(*) FROM documents WHERE body_text IS NULL OR body_text = ''")
    stats["body_ge200"] = one(con, "SELECT count(*) FROM documents WHERE body_len >= 200")
    stats["distinct_sha256"] = one(con, "SELECT count(DISTINCT content_sha256) FROM documents")
    return stats


def build_filtered(con: duckdb.DuckDBPyConnection) -> dict:
    """筛选 CSV -> staging/filtered.parquet（25 列全留 + body_len）。"""
    print(f"[ingest] filtered <- {SRC_FILTERED.relative_to(PROJECT)}")
    t0 = time.time()
    df = pd.read_csv(SRC_FILTERED, encoding="utf-8-sig", dtype=str, keep_default_na=False, na_values=[])
    for c in ("publication_id", "score"):
        df[c] = pd.to_numeric(df[c], errors="coerce").astype("Int64")
    for c in ("publish_date",):
        df[c] = pd.to_datetime(df[c], errors="coerce").dt.date
    for c in ("thin",):
        df[c] = df[c].map({"True": True, "False": False, "true": True, "false": False}).astype("boolean")
    df["body_len"] = df["body_text"].str.len()
    if FILTERED.exists():
        FILTERED.unlink()
    df.to_parquet(FILTERED, index=False, compression="zstd")
    elapsed = round(time.time() - t0, 1)
    print(f"[ingest] filtered done in {elapsed}s  rows={len(df)}")
    con.execute(f"CREATE OR REPLACE VIEW filtered AS SELECT * FROM read_parquet('{FILTERED.as_posix()}')")

    stats = {
        "rows": len(df),
        "cols": list(df.columns),
        "size_bytes": FILTERED.stat().st_size,
        "runtime_seconds": elapsed,
        "tier": {k: int(v) for k, v in df["tier"].value_counts().sort_index().items()},
        "media_count": int(df["media_id"].nunique()),
        "dup_sha_unique": int(df["content_sha256_full"].nunique()),
        "body_ge200": int((df["body_len"] >= 200).sum()),
        "body_empty": int((df["body_len"] == 0).sum()),
        "thin_true": int((df["thin"] == True).sum()),  # noqa: E712
        "date_min": str(df["publish_date"].min()),
        "date_max": str(df["publish_date"].max()),
        "url_empty": int((df["canonical_url"].str.len() == 0).sum()),
        "date_empty": int(df["publish_date"].isna().sum()),
        "content_kind": {str(k): int(v) for k, v in df["content_kind"].value_counts().items()},
        "body_len_p50": float((df["body_len"]).quantile(0.5)),
        "body_len_p90": float((df["body_len"]).quantile(0.9)),
        "body_len_max": int(df["body_len"].max()),
        "null_counts": {c: int(df[c].isna().sum()) for c in df.columns},
    }
    return stats


def build_index_stage() -> dict:
    """全库索引.csv.xz -> staging/index_stage.parquet（流式解析，6 列，不含正文）。

    注意：不能把 xz 解成 CSV 再交给 DuckDB read_csv —— 标题里有中文引号+ASCII 引号混排，
    DuckDB 自动探测出 escape='' 会把 "" 误判成换行/未闭合引号（实测报错 Line 10308）。
    这里直接用 Python csv.reader 逐行解析（RFC4180 语义稳定），分块写 Parquet。
    """
    import datetime as _dt

    import pyarrow as pa
    import pyarrow.parquet as pq

    print(f"[ingest] index_stage <- {SRC_INDEX.relative_to(PROJECT)}")
    t0 = time.time()
    schema = pa.schema([
        ("publication_id", pa.int64()),
        ("pub_date", pa.date32()),
        ("media_id", pa.string()),
        ("title", pa.string()),
        ("path", pa.string()),
        ("content_kind", pa.string()),
        ("ym", pa.string()),
    ])
    if INDEX_STAGE.exists():
        INDEX_STAGE.unlink()
    writer = pq.ParquetWriter(INDEX_STAGE, schema, compression="zstd")
    rows = bad_rows = 0
    batch: dict[str, list] = {k: [] for k in schema.names}
    CHUNK = 200_000

    def flush():
        nonlocal batch
        writer.write_table(pa.Table.from_pydict(batch, schema=schema))
        batch = {k: [] for k in schema.names}

    try:
        with lzma.open(SRC_INDEX, "rt", encoding="utf-8-sig", newline="") as fin:
            reader = csv.reader(fin)
            header = next(reader)
            assert header == INDEX_COLS, f"全库索引表头变化：{header}"
            for row in reader:
                if len(row) != 6:
                    bad_rows += 1
                    continue
                pid, ds, mid, title, path, kind = row
                try:
                    pid_i = int(pid)
                    d = _dt.date.fromisoformat(ds[:10])
                except (ValueError, TypeError):
                    bad_rows += 1
                    continue
                batch["publication_id"].append(pid_i)
                batch["pub_date"].append(d)
                batch["media_id"].append(mid)
                batch["title"].append(title)
                batch["path"].append(path)
                batch["content_kind"].append(kind)
                batch["ym"].append(f"{d.year:04d}-{d.month:02d}")
                rows += 1
                if len(batch["publication_id"]) >= CHUNK:
                    flush()
        if batch["publication_id"]:
            flush()
    finally:
        writer.close()
    elapsed = round(time.time() - t0, 1)
    print(f"[ingest] index_stage done in {elapsed}s  rows={rows}  bad_rows={bad_rows}")
    con2 = connect()
    stats = {
        "rows": one(con2, f"SELECT count(*) FROM read_parquet('{INDEX_STAGE.as_posix()}')"),
        "rows_read_from_xz": rows,
        "bad_rows": bad_rows,
        "cols": [r[0] for r in q(con2, f"DESCRIBE SELECT * FROM read_parquet('{INDEX_STAGE.as_posix()}')")],
        "media_count": one(con2, f"SELECT count(DISTINCT media_id) FROM read_parquet('{INDEX_STAGE.as_posix()}')"),
        "date_min": one(con2, f"SELECT min(pub_date)::VARCHAR FROM read_parquet('{INDEX_STAGE.as_posix()}')"),
        "date_max": one(con2, f"SELECT max(pub_date)::VARCHAR FROM read_parquet('{INDEX_STAGE.as_posix()}')"),
        "size_bytes": INDEX_STAGE.stat().st_size,
        "runtime_seconds": elapsed,
    }
    con2.close()
    return stats


# --------------------------------------------------------------------------- 对账
def reconcile(con: duckdb.DuckDBPyConnection, documents: dict, filtered: dict, index: dict) -> dict:
    """四基线数字 + 孤儿 + 正文一致性 + 索引对账。任何 FAIL 都要在 report 里显式写出。"""
    print("[ingest] reconciling ...")
    out: dict = {}

    # --- 基线 1/2/3/4
    checks = {}

    def check(name, expected, observed):
        checks[name] = {
            "expected": expected,
            "observed": observed,
            "pass": bool(observed == expected),
            "delta": (observed - expected) if isinstance(observed, int) else None,
        }

    check("all_rows", BASELINES["all_rows"], documents["rows"])
    check("filtered_rows", BASELINES["filtered_rows"], filtered["rows"])
    check("filtered_dup_groups", BASELINES["filtered_dup_groups"], filtered["dup_sha_unique"])
    check("filtered_media", BASELINES["filtered_media"], filtered["media_count"])
    for tier, n in BASELINES["tier"].items():
        check(f"tier_{tier}", n, filtered["tier"].get(tier))
    out["baseline_checks"] = checks
    out["all_pass"] = all(v["pass"] for v in checks.values())

    # --- 索引 vs Parquet（EOF 对账）
    con.execute(f"CREATE OR REPLACE VIEW index_stage AS SELECT * FROM read_parquet('{INDEX_STAGE.as_posix()}')")
    out["index_vs_parquet"] = {
        "index_rows": index["rows"],
        "parquet_rows": documents["rows"],
        "rows_equal": index["rows"] == documents["rows"],
        "ids_in_index_not_parquet": one(
            con,
            "SELECT count(*) FROM (SELECT publication_id FROM index_stage EXCEPT SELECT publication_id FROM documents)",
        ),
        "ids_in_parquet_not_index": one(
            con,
            "SELECT count(*) FROM (SELECT publication_id FROM documents EXCEPT SELECT publication_id FROM index_stage)",
        ),
        "duplicate_ids_in_documents": one(
            con, "SELECT count(*) FROM (SELECT publication_id FROM documents GROUP BY 1 HAVING count(*) > 1)"
        ),
        "duplicate_ids_in_index": one(
            con, "SELECT count(*) FROM (SELECT publication_id FROM index_stage GROUP BY 1 HAVING count(*) > 1)"
        ),
    }

    # --- filtered 孤儿（filtered 有、documents 无）
    out["orphans"] = {
        "filtered_rows": filtered["rows"],
        "filtered_missing_in_documents": one(
            con,
            """SELECT count(*) FROM filtered f
               LEFT JOIN documents d USING (publication_id)
               WHERE d.publication_id IS NULL""",
        ),
        "filtered_dup_publication_id": one(
            con, "SELECT count(*) FROM (SELECT publication_id FROM filtered GROUP BY 1 HAVING count(*) > 1)"
        ),
        "documents_missing_in_filtered": one(
            con,
            """SELECT count(*) FROM documents d
               LEFT JOIN filtered f USING (publication_id)
               WHERE f.publication_id IS NULL""",
        ),
    }
    out["orphans"]["orphan_ok"] = out["orphans"]["filtered_missing_in_documents"] == 0

    # --- 正文一致性（全量 6,716 篇，超过任务书要求的 ≥200 抽样）
    out["body_consistency"] = dict(
        zip(
            ["n", "exact_equal", "trim_equal", "len_equal", "csv_longer", "parquet_longer", "both_null"],
            q(
                con,
                """SELECT count(*),
                          count(*) FILTER (WHERE f.body_text = d.body_text),
                          count(*) FILTER (WHERE trim(f.body_text) = trim(d.body_text)),
                          count(*) FILTER (WHERE length(f.body_text) = length(d.body_text)),
                          count(*) FILTER (WHERE length(f.body_text) > length(d.body_text)),
                          count(*) FILTER (WHERE length(f.body_text) < length(d.body_text)),
                          count(*) FILTER (WHERE f.body_text IS NULL AND d.body_text IS NULL)
                   FROM filtered f JOIN documents d USING (publication_id)""",
            )[0],
        )
    )
    out["body_consistency"]["exact_equal_rate"] = round(
        out["body_consistency"]["exact_equal"] / max(out["body_consistency"]["n"], 1), 6
    )
    out["body_consistency"]["sample_ge_200_ok"] = out["body_consistency"]["n"] >= 200

    # --- 哈希口径检查：filtered 的 content_sha256_full 是否 = sha256(body_text)
    import hashlib as _h

    sample = q(
        con,
        "SELECT publication_id, body_text, content_sha256_full FROM filtered ORDER BY publication_id LIMIT 30",
    )
    ok = sum(1 for _, b, s in sample if b and _h.sha256(b.encode("utf-8")).hexdigest() == s)
    out["hash_scheme"] = {
        "checked": len(sample),
        "sha256_utf8_of_body_matches_content_sha256_full": ok,
        "note": "若为 0 说明 content_sha256_full 不是 sha256(body_text) 的裸值（可能含规范化/换行处理）；"
                "同文判定仍以该列为准（交付方口径）。",
    }
    # 全库 content_sha256 与 filtered content_sha256_full 的交叉覆盖
    con.execute(
        f"""CREATE OR REPLACE VIEW filtered_sha AS
            SELECT publication_id, content_sha256_full AS sha FROM filtered"""
    )
    out["sha_cross"] = {
        "filtered_sha_in_documents_sha": one(
            con,
            """SELECT count(*) FROM filtered_sha f
               JOIN (SELECT DISTINCT content_sha256 AS sha FROM documents) d USING (sha)""",
        ),
        "documents_distinct_sha": one(con, "SELECT count(DISTINCT content_sha256) FROM documents"),
    }
    return out


# --------------------------------------------------------------------------- 主流程
def run(args: argparse.Namespace) -> int:
    started = time.time()
    STAGED.mkdir(parents=True, exist_ok=True)
    AUDIT.mkdir(parents=True, exist_ok=True)

    inputs = [file_fingerprint(SRC_PARQUET, with_sha256=not args.fast_hash),
              file_fingerprint(SRC_FILTERED),
              file_fingerprint(SRC_INDEX)]

    if args.dry_run:
        print("[dry-run] 计划：")
        for p in (SRC_PARQUET, SRC_FILTERED, SRC_INDEX):
            print(f"  in : {p.relative_to(PROJECT)}  exists={p.exists()}")
        for p in (DOCUMENTS, FILTERED, INDEX_STAGE, REPORT):
            print(f"  out: {p.relative_to(ROOT)}")
        print("  四基线：", BASELINES)
        return 0

    con = connect()
    documents = build_documents(con)
    filtered = build_filtered(con)
    index = build_index_stage() if not args.skip_index else {
        "rows": one(con, f"SELECT count(*) FROM read_parquet('{INDEX_STAGE.as_posix()}')"),
        "media_count": None, "date_min": None, "date_max": None,
        "size_bytes": INDEX_STAGE.stat().st_size if INDEX_STAGE.exists() else 0,
        "cols": INDEX_COLS_EN, "rows_read_from_xz": None, "runtime_seconds": 0.0,
        "skipped": True,
    }

    rec = reconcile(con, documents, filtered, index)
    con.close()

    report = {
        "script": "code/ingest.py",
        "script_version": SCRIPT_VERSION,
        "run_at": now_iso(),
        "runtime_seconds": round(time.time() - started, 1),
        "environment": {"python": sys.version.split()[0], "duckdb": duckdb.__version__,
                        "pandas": pd.__version__, "threads": 8, "memory_limit": "6GB"},
        "inputs": inputs,
        "outputs": {
            "documents": str(DOCUMENTS.relative_to(ROOT)),
            "filtered": str(FILTERED.relative_to(ROOT)),
            "index_stage": str(INDEX_STAGE.relative_to(ROOT)),
        },
        "documents": documents,
        "filtered": filtered,
        "index_stage": index,
        "reconciliation": rec,
        "verdict": "PASS" if rec["all_pass"] and rec["orphans"]["orphan_ok"] else "FAIL",
        "notes": [
            "documents 保留全部 body_text（含视频稿转写/简介），分析时按 content_kind/body_len 自行过滤。",
            "filtered 的正文以 CSV 版本为准（交付方口径），已与 documents 做全量逐篇比对。",
            "index_stage 仅 6 列索引，不含正文，只用于全库覆盖与 EOF 对账。",
            "date_precision: date/datetime 之外没有 month/year 精度行；published_at 全量非空（需在 filtered 侧再查）。",
        ],
    }
    REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    print(f"[ingest] report -> {REPORT.relative_to(ROOT)}  verdict={report['verdict']}")
    for k, v in rec["baseline_checks"].items():
        flag = "OK " if v["pass"] else "FAIL"
        print(f"  {flag} {k:<20} expected={v['expected']:<10} observed={v['observed']}")
    return 0 if report["verdict"] == "PASS" else 2


def main(argv=None) -> int:
    if os.name == "nt":
        os.environ.setdefault("PYTHONUTF8", "1")
    ap = argparse.ArgumentParser(description="T0.1 建库与对账")
    ap.add_argument("--dry-run", action="store_true", help="只打印计划，不写文件")
    ap.add_argument("--skip-index", action="store_true", help="跳过 全库索引.csv.xz 转换（复用已有 index_stage）")
    ap.add_argument("--fast-hash", action="store_true", help="不对 2.5GB parquet 算 sha256（只留 size+mtime）")
    return run(ap.parse_args(argv))


if __name__ == "__main__":
    sys.exit(main())