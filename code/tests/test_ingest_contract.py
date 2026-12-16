"""T0.1 交付物契约测试：documents / filtered / index_stage / ingest_report。

运行：
    PYTHONUTF8=1 ./.venv/Scripts/python.exe -m pytest 正式研究/tests -q
说明：
- 全部用 DuckDB 直接读 parquet，不把 2.5GB 正文整体载入 pandas；
- 数字基线写死在 BASELINES 里，与任务书/01 勘察报告一致，不等就是回归。
"""

from __future__ import annotations

import json
from pathlib import Path

import duckdb
import pytest

ROOT = Path(__file__).resolve().parents[1]
STAGED = ROOT / "outputs" / "staged"
AUDIT = ROOT / "outputs" / "audit"
DOCUMENTS = STAGED / "documents.parquet"
FILTERED = STAGED / "filtered.parquet"
INDEX_STAGE = STAGED / "index_stage.parquet"
PROJECTS = STAGED / "projects.parquet"
ALIASES = STAGED / "aliases.parquet"
REPORT = AUDIT / "ingest_report.json"

BASELINES = {
    "all_rows": 2_220_249,
    "filtered_rows": 6_716,
    "filtered_dup_groups": 5_792,
    "filtered_media": 144,
    "tier": {"A": 2_677, "B": 2_803, "C": 560, "W": 676},
    "window_start": "2024-01-01",
    "window_end": "2026-10-31",
}

DOC_COLS = [
    "publication_id", "media_id", "title", "published_at", "date_precision", "publish_date",
    "body_text", "content_sha256", "content_kind", "text_kind", "canonical_url", "media_url",
    "source_label", "quality_state",
]


@pytest.fixture(scope="session")
def con():
    c = duckdb.connect()
    c.execute("SET threads=8")
    c.execute("SET memory_limit='6GB'")
    yield c
    c.close()


def _scalar(con, sql: str):
    # duckdb 2.0.1 的 con.sql() 返回 relation，没有 fetchone；标量一律走 execute
    return con.execute(sql).fetchone()[0]


def test_outputs_exist():
    for p in (DOCUMENTS, FILTERED, INDEX_STAGE, PROJECTS, ALIASES, REPORT):
        assert p.exists(), f"缺少交付物 {p}"
        assert p.stat().st_size > 0, f"空文件 {p}"


def test_documents_rows_and_columns(con):
    assert _scalar(con, f"SELECT count(*) FROM read_parquet('{DOCUMENTS.as_posix()}')") == BASELINES["all_rows"]
    cols = [c[0] for c in con.execute(
        f"DESCRIBE SELECT * FROM read_parquet('{DOCUMENTS.as_posix()}')").fetchall()]
    for col in DOC_COLS:
        assert col in cols, f"documents 缺列 {col}"
    assert "body_len" in cols and "ym" in cols


def test_documents_window_and_ids(con):
    d = DOCUMENTS.as_posix()
    assert _scalar(con, f"SELECT min(publish_date)::VARCHAR FROM read_parquet('{d}')") == BASELINES["window_start"]
    assert _scalar(con, f"SELECT max(publish_date)::VARCHAR FROM read_parquet('{d}')") == BASELINES["window_end"]
    assert _scalar(con, f"SELECT count(*) FROM read_parquet('{d}') WHERE publish_date < DATE '2024-01-01' OR publish_date > DATE '2026-10-31'") == 0
    assert _scalar(con, f"SELECT count(*) - count(DISTINCT publication_id) FROM read_parquet('{d}')") == 0


def test_documents_body_stats(con):
    d = DOCUMENTS.as_posix()
    assert _scalar(con, f"SELECT count(*) FROM read_parquet('{d}') WHERE body_text IS NULL OR length(body_text)=0") == 1_581
    assert _scalar(con, f"SELECT count(*) FROM read_parquet('{d}') WHERE length(body_text)>=200") == 1_972_074
    assert _scalar(con, f"SELECT count(DISTINCT media_id) FROM read_parquet('{d}')") == 177


def test_filtered_baselines(con):
    f = FILTERED.as_posix()
    assert _scalar(con, f"SELECT count(*) FROM read_parquet('{f}')") == BASELINES["filtered_rows"]
    assert _scalar(con, f"SELECT count(DISTINCT media_id) FROM read_parquet('{f}')") == BASELINES["filtered_media"]
    assert _scalar(con, f"SELECT count(DISTINCT dup_sha) FROM read_parquet('{f}')") == BASELINES["filtered_dup_groups"]
    tiers = dict(con.execute(f"SELECT tier, count(*) FROM read_parquet('{f}') GROUP BY 1").fetchall())
    assert {k: int(v) for k, v in tiers.items()} == BASELINES["tier"]


def test_filtered_no_orphan(con):
    f, d = FILTERED.as_posix(), DOCUMENTS.as_posix()
    missing = _scalar(con, f"""
        SELECT count(*) FROM (SELECT DISTINCT publication_id FROM read_parquet('{f}')
        EXCEPT SELECT publication_id FROM read_parquet('{d}'))
    """)
    assert missing == 0, f"filtered 有 {missing} 个 publication_id 不在 documents"
    dup = _scalar(con, f"SELECT count(*) - count(DISTINCT publication_id) FROM read_parquet('{f}')")
    assert dup == 0


def test_filtered_body_equals_documents(con):
    """全量 6,716 篇正文一致性（不是抽样）：CSV 版与 parquet 版正文必须完全相同。"""
    f, d = FILTERED.as_posix(), DOCUMENTS.as_posix()
    diff = _scalar(con, f"""
        SELECT count(*) FROM read_parquet('{f}') x
        JOIN read_parquet('{d}') y USING (publication_id)
        WHERE coalesce(x.body_text,'') <> coalesce(y.body_text,'')
    """)
    assert diff == 0, f"有 {diff} 篇正文不一致"


def test_filtered_sha_matches_documents(con):
    """filtered.content_sha256_full 必须能在 documents.content_sha256 里找到。"""
    f, d = FILTERED.as_posix(), DOCUMENTS.as_posix()
    missing = _scalar(con, f"""
        SELECT count(*) FROM (SELECT DISTINCT content_sha256_full FROM read_parquet('{f}')
        WHERE content_sha256_full IS NOT NULL
        EXCEPT SELECT content_sha256 FROM read_parquet('{d}'))
    """)
    assert missing == 0


def test_index_stage_equals_documents(con):
    i, d = INDEX_STAGE.as_posix(), DOCUMENTS.as_posix()
    assert _scalar(con, f"SELECT count(*) FROM read_parquet('{i}')") == BASELINES["all_rows"]
    assert _scalar(con, f"SELECT count(*) - count(DISTINCT publication_id) FROM read_parquet('{i}')") == 0
    a = _scalar(con, f"""
        SELECT count(*) FROM (SELECT publication_id FROM read_parquet('{i}')
        EXCEPT SELECT publication_id FROM read_parquet('{d}'))
    """)
    b = _scalar(con, f"""
        SELECT count(*) FROM (SELECT publication_id FROM read_parquet('{d}')
        EXCEPT SELECT publication_id FROM read_parquet('{i}'))
    """)
    assert (a, b) == (0, 0), f"index_stage 与 documents 不一致：index 多 {a}，parquet 多 {b}"


def test_projects_registry():
    import pandas as pd
    p = pd.read_parquet(PROJECTS)
    assert len(p) == 60
    assert (p["project_id"] == [f"P{i:02d}" for i in range(1, 61)]).all()
    cats = p["category_short"].value_counts().to_dict()
    assert cats == {"内容供给": 21, "传播建设": 17, "运营服务": 12, "数字技术": 7, "体制机制": 3}
    raw = p["category"].value_counts().to_dict()
    assert raw == {"内容供给创新类": 21, "全媒体传播建设类": 17, "运营服务模式创新类": 12,
                   "数字技术应用类": 7, "体制机制创新类": 3}
    assert set(p["recognition"].unique()) <= {"confirmed_anchor", "unknown"}
    for col in ("project_id", "seq", "project_name", "applicant", "recommender", "category", "note"):
        assert col in p.columns, f"projects 缺列 {col}"
    a = pd.read_parquet(ALIASES)
    assert len(a) >= 100
    assert set(a["risk_final"]) <= {"low", "medium", "high"}


def test_ingest_report_pass():
    r = json.loads(REPORT.read_text(encoding="utf-8"))
    assert r["verdict"] == "PASS"
    rec = r["reconciliation"]
    assert rec["orphans"]["filtered_missing_in_documents"] == 0
    assert rec["body_consistency"]["exact_equal_rate"] == 1.0
    assert rec["index_vs_parquet"]["rows_equal"] is True
    for key, expected in {
        "all_rows": BASELINES["all_rows"],
        "filtered_rows": BASELINES["filtered_rows"],
        "filtered_dup_groups": BASELINES["filtered_dup_groups"],
        "filtered_media": BASELINES["filtered_media"],
    }.items():
        chk = rec["baseline_checks"][key]
        assert chk["observed"] == expected and chk["pass"] is True
