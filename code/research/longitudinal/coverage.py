"""coverage.py — 覆盖漂移显式建模（D5，本项目头号混杂）。

产出：
- outputs/staged/panel/publisher_month.parquet：媒体 × 月 网格（199 家媒体池 × 34 月）
    每格给出：全库稿件数 n_docs、是否有稿 has_doc、筛选层稿件数 n_filtered/n_filtered_abc；
    从未在库中出现过的媒体 → n_docs/has_doc 一律 null（不是 0）："没采集到"不等于"没发稿"。
- outputs/staged/panel/coverage_curve.parquet：逐月两套覆盖曲线（全库 vs 筛选层）

纪律：
- 输入只读 documents.parquet / filtered.parquet / delivery media.csv；
- 全库逐月篇数与"有稿媒体数"必须与 01_数据勘察/全库统计_按年月.csv 逐月对上；
- 右截尾 2026-10-31，窗口外不得有行。
"""
from __future__ import annotations

import datetime as _dt
import os
import sys
from pathlib import Path

import duckdb
import pandas as pd

from .calendar import (
    CALENDAR_VERSION, MONTHS, PANEL_DIR, PROJECT_ROOT, QUARTERS_FULL,
    RESEARCH_ROOT, WINDOW_END, WINDOW_START, month_bounds, month_id_of, quarter_of,
)

DOCUMENTS = RESEARCH_ROOT / "outputs" / "staged" / "documents.parquet"
FILTERED = RESEARCH_ROOT / "outputs" / "staged" / "filtered.parquet"
MEDIA_CSV = PROJECT_ROOT / "data" / "delivery" / "20261123_0345" / "media.csv"
REF_YM = PROJECT_ROOT / "data" / "handoff" / "主流媒体系统性变革_筛选数据_20261123_v6" / "全库统计_按年月.csv"

W_FREE_TIERS = ("A", "B", "C")   # W 仅作敏感性（勘察报告 §三）


def _now() -> str:
    return _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _connect() -> duckdb.DuckDBPyConnection:
    con = duckdb.connect()
    con.execute("SET threads=8")
    con.execute("SET memory_limit='6GB'")
    return con


def aggregate_full(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    """全库：媒体 × 月 稿件数（只读，聚合下推）。"""
    return con.execute(f"""
        SELECT media_id,
               ym                                   AS month_id,
               count(*)                             AS n_docs,
               min(publish_date)                    AS first_doc_date,
               max(publish_date)                    AS last_doc_date,
               count(DISTINCT content_sha256)       AS n_distinct_sha
        FROM '{DOCUMENTS}'
        GROUP BY 1, 2
    """).fetchdf()


def aggregate_filtered(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    """筛选层：媒体 × 月 命中数（含 A/B/C 主层与 W 敏感性层分列）。"""
    return con.execute(f"""
        SELECT d.media_id, d.ym AS month_id,
               count(*)                                                AS n_filtered,
               count(*) FILTER (WHERE f.tier IN {W_FREE_TIERS})        AS n_filtered_abc,
               count(*) FILTER (WHERE f.tier = 'W')                    AS n_filtered_w
        FROM '{FILTERED}' f
        JOIN '{DOCUMENTS}' d USING (publication_id)
        GROUP BY 1, 2
    """).fetchdf()


def load_media_pool() -> pd.DataFrame:
    return pd.read_csv(MEDIA_CSV, encoding="utf-8-sig", dtype=str)


def build_publisher_month(full: pd.DataFrame, filt: pd.DataFrame,
                          media_pool: pd.DataFrame) -> pd.DataFrame:
    pool = media_pool[["media_id", "official_name", "media_type", "level", "region", "province"]].copy()
    pool["in_media_pool"] = True
    # 媒体池 × 34 月 稠密网格（面板必须能区分"有稿/无稿/未观测"）
    grid = pool.merge(pd.DataFrame({"month_id": MONTHS}), how="cross")
    g = grid.merge(full, on=["media_id", "month_id"], how="left") \
              .merge(filt, on=["media_id", "month_id"], how="left")

    # 该媒体是否在库中出现过（一次都没有 → 整段不可观测，不能记 0）
    any_doc = full.groupby("media_id")["n_docs"].sum().rename("total_docs_media")
    g = g.merge(any_doc, on="media_id", how="left")
    g["in_library"] = g["total_docs_media"].notna()

    g["n_docs_observed"] = g["n_docs"].fillna(0).astype("int64")
    g["n_filtered_observed"] = g["n_filtered"].fillna(0).astype("int64")
    g["n_filtered_abc_observed"] = g["n_filtered_abc"].fillna(0).astype("int64")
    # W 敏感性层单独记（不得因主层覆盖而丢失）：先留存观测值，再按 in_library 赋 null
    g["n_filtered_w_observed"] = g["n_filtered_w"].fillna(0).astype("int64")

    # 语义：有稿=True；观测到当月无稿=False；整段不在库= None（unknown，不填 0/False）
    g["has_doc"] = g["has_doc_raw"] = None
    g.loc[g.in_library, "has_doc"] = (g.loc[g.in_library, "n_docs_observed"] > 0)
    g.loc[~g.in_library, "has_doc"] = None

    g["n_docs"] = None
    g.loc[g.in_library, "n_docs"] = g.loc[g.in_library, "n_docs_observed"]
    g["n_filtered"] = None
    g.loc[g.in_library, "n_filtered"] = g.loc[g.in_library, "n_filtered_observed"]
    g["n_filtered_abc"] = None
    g.loc[g.in_library, "n_filtered_abc"] = g.loc[g.in_library, "n_filtered_abc_observed"]
    g["n_filtered_w"] = None
    g.loc[g.in_library, "n_filtered_w"] = g.loc[g.in_library, "n_filtered_w_observed"]

    g["coverage_flag"] = "no_doc_in_library"
    g.loc[g.has_doc == True, "coverage_flag"] = "has_doc"
    g.loc[~g.in_library, "coverage_flag"] = "out_of_library"

    # 期属性
    g["year"] = g.month_id.str[:4].astype(int)
    g["quarter_id"] = g.month_id.map(quarter_of)
    g["quarter_status"] = g.quarter_id.map(lambda q: "complete" if q in QUARTERS_FULL else "partial")
    g["month_start"] = g.month_id.map(lambda m: month_bounds(m)[0])
    g["month_end"] = g.month_id.map(lambda m: month_bounds(m)[1])
    g["month_index"] = g.month_id.map(lambda m: MONTHS.index(m) + 1)
    g["base_period_2024h1"] = g.month_id <= "2024-06"
    g["window_start"] = WINDOW_START
    g["window_end"] = WINDOW_END

    for c in ("official_name", "media_type", "level", "region", "province"):
        g[c] = g[c].fillna("unknown")      # 元数据缺失标 unknown，不影响计数语义
    g["calendar_version"] = CALENDAR_VERSION
    g["generated_at"] = _now()
    g["n_rows"] = len(g)
    g = g.drop(columns=["has_doc_raw", "n_docs_observed", "n_filtered_observed",
                        "n_filtered_abc_observed", "n_filtered_w_observed", "total_docs_media"])
    g["first_doc_date_media"] = g.groupby("media_id")["first_doc_date"].transform("min")
    g["last_doc_date_media"] = g.groupby("media_id")["last_doc_date"].transform("max")
    cols = ["media_id", "official_name", "media_type", "level", "region", "province",
            "in_media_pool", "in_library", "month_id", "month_index", "year", "quarter_id",
            "quarter_status", "month_start", "month_end", "n_docs", "has_doc",
            "n_filtered", "n_filtered_abc", "n_filtered_w", "coverage_flag",
            "first_doc_date", "last_doc_date", "first_doc_date_media", "last_doc_date_media",
            "base_period_2024h1", "window_start", "window_end",
            "calendar_version", "generated_at", "n_rows"]
    return g[cols].sort_values(["month_id", "media_id"]).reset_index(drop=True)


def build_coverage_curve(pub_month: pd.DataFrame, media_pool: pd.DataFrame,
                         con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    """逐月两套曲线：全库层 vs 筛选层（W 单列，不并入主曲线）。"""
    in_lib = pub_month[pub_month.in_library]
    curve = (in_lib.groupby("month_id")
             .agg(n_docs=("n_docs", "sum"),
                  n_media_with_doc=("has_doc", lambda s: int((s == True).sum())),
                  n_media_in_library=("in_library", "sum"),
                  n_filtered=("n_filtered", "sum"),
                  n_filtered_abc=("n_filtered_abc", "sum"),
                  n_filtered_w=("n_filtered_w", "sum"),
                  n_media_with_filtered=("n_filtered", lambda s: int((s > 0).sum())),
                  n_media_with_filtered_abc=("n_filtered_abc", lambda s: int((s > 0).sum())),
                  )
             .reset_index())
    curve["media_pool_size"] = len(media_pool)
    curve["share_media_with_doc"] = curve.n_media_with_doc / curve.media_pool_size
    curve["share_filtered_of_full"] = curve.n_filtered / curve.n_docs
    curve["n_media_with_filtered_abc"] = (
        in_lib.assign(f=(in_lib.n_filtered_abc > 0)).groupby("month_id")["f"].sum().values)
    curve["year"] = curve.month_id.str[:4].astype(int)
    curve["quarter_id"] = curve.month_id.map(quarter_of)
    curve["quarter_status"] = curve.quarter_id.map(
        lambda q: "complete" if q in QUARTERS_FULL else "partial")
    curve["is_coverage_trough"] = curve.n_media_with_doc < 60   # 2024-04—08 低谷标记
    curve["window_start"] = WINDOW_START
    curve["window_end"] = WINDOW_END
    curve["calendar_version"] = CALENDAR_VERSION
    curve["generated_at"] = _now()
    curve["n_rows"] = len(curve)
    return curve.sort_values("month_id").reset_index(drop=True)


def assert_coverage(pub_month: pd.DataFrame, curve: pd.DataFrame,
                    ref_ym: pd.DataFrame) -> dict:
    """与勘察报告参照值逐月对账（全库篇数 + 有稿媒体数）。"""
    checks: dict[str, object] = {}
    assert len(curve) == 34, f"覆盖曲线应为 34 月，实得 {len(curve)}"
    assert pub_month.month_id.nunique() == 34
    assert set(pub_month.month_id) == set(MONTHS)
    # 窗口上下界
    _ws, _we = pd.Timestamp(WINDOW_START), pd.Timestamp(WINDOW_END)
    assert pub_month.first_doc_date.min() >= _ws
    assert pub_month.last_doc_date.max() <= _we
    checks["max_publish_date"] = str(pub_month.last_doc_date.max())

    ref = ref_ym.rename(columns={"年月": "month_id", "篇数": "ref_docs", "有稿媒体数": "ref_media"})
    cmp = curve[["month_id", "n_docs", "n_media_with_doc"]].merge(ref, on="month_id", how="outer")
    assert cmp.ref_docs.notna().all() and cmp.n_docs.notna().all(), "参照表月份应与曲线完全对齐"
    bad_docs = cmp[cmp.n_docs != cmp.ref_docs]
    bad_media = cmp[cmp.n_media_with_doc != cmp.ref_media]
    checks["month_count_mismatch"] = bad_docs.month_id.tolist()
    checks["month_media_mismatch"] = bad_media.month_id.tolist()
    assert bad_docs.empty, f"篇数对不上：{bad_docs.to_dict('records')}"
    assert bad_media.empty, f"有稿媒体数对不上：{bad_media.to_dict('records')}"
    checks["n_docs_total"] = int(curve.n_docs.sum())
    checks["n_media_with_doc_range"] = [int(curve.n_media_with_doc.min()),
                                        int(curve.n_media_with_doc.max())]
    checks["n_filtered_total"] = int(curve.n_filtered.sum())
    assert checks["n_docs_total"] == 2220249, f"全库篇数应为 2,220,249，实得 {checks['n_docs_total']}"
    assert checks["n_filtered_total"] == 6716, f"筛选层应为 6,716，实得 {checks['n_filtered_total']}"
    # 未观测媒体必须 null 而不是 0
    out = pub_month[~pub_month.in_library]
    assert out.n_docs.isna().all() and out.has_doc.isna().all(), "库外媒体不得填 0"
    # 库内媒体：无稿月必须是 False + 0（观测到的零），不是 null
    inn = pub_month[pub_month.in_library]
    assert inn.n_docs.notna().all() and inn.has_doc.notna().all()
    checks["n_out_of_library_cells"] = int(len(out))
    checks["n_in_library_cells"] = int(len(inn))
    checks["n_media_in_library"] = int(pub_month[pub_month.in_library].media_id.nunique())
    checks["ok"] = True
    return checks


def run(out_dir: Path | None = None, write: bool = True) -> dict:
    out_dir = out_dir or PANEL_DIR
    con = _connect()
    full = aggregate_full(con)
    filt = aggregate_filtered(con)
    pool = load_media_pool()
    ref = pd.read_csv(REF_YM, encoding="utf-8-sig")

    pub = build_publisher_month(full, filt, pool)
    curve = build_coverage_curve(pub, pool, con)
    checks = assert_coverage(pub, curve, ref)

    if write:
        out_dir.mkdir(parents=True, exist_ok=True)
        pub.to_parquet(out_dir / "publisher_month.parquet", engine="pyarrow", index=False)
        curve.to_parquet(out_dir / "coverage_curve.parquet", engine="pyarrow", index=False)
    checks["publisher_month_rows"] = len(pub)
    checks["coverage_curve_rows"] = len(curve)
    con.close()
    return checks


def main(argv: list[str] | None = None) -> int:
    if os.name == "nt":
        os.environ.setdefault("PYTHONUTF8", "1")
    checks = run()
    print("[coverage] publisher_month rows="
          f"{checks['publisher_month_rows']}  coverage_curve rows={checks['coverage_curve_rows']}")
    print(f"[coverage] docs_total={checks['n_docs_total']} filtered_total={checks['n_filtered_total']}")
    print(f"[coverage] media_with_doc min/max per month={checks['n_media_with_doc_range']}")
    print(f"[coverage] in_library_media={checks['n_media_in_library']} "
          f"out_cells={checks['n_out_of_library_cells']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
