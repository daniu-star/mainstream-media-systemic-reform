"""T0.3 契约测试：retrieval_log / near_dup_clusters / retrieval_lexicon / retrieval_stats。

全部断言都对照 retrieval_stats.json 与 retrieval_lexicon.json，确保日志行数、批次、
字符区间与批次 ID 可重放；数字变化时测试会先失败，而不是悄悄漂移。
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
STAGED = ROOT / "outputs" / "staged"
AUDIT = ROOT / "outputs" / "audit"


def _stats() -> dict:
    return json.loads((AUDIT / "retrieval_stats.json").read_text(encoding="utf-8"))


def _lexicon() -> dict:
    return json.loads((AUDIT / "retrieval_lexicon.json").read_text(encoding="utf-8"))


def _log() -> pd.DataFrame:
    return pd.read_parquet(STAGED / "retrieval_log.parquet")


def test_log_rows_match_stats():
    log, st = _log(), _stats()
    assert len(log) == st["counts"]["log_rows"] == 4059
    assert log["candidate_id"].is_unique
    assert log["candidate_id"].astype(str).str.fullmatch(r"C\d{6}").all()
    assert log["publication_id"].notna().all()
    assert log["project_id"].notna().all()
    assert log["project_id"].nunique() == st["counts"]["projects_with_candidates"] == 60


def test_batches_and_match_types():
    log, st = _log(), _stats()
    by_batch = log["recall_batch"].value_counts().to_dict()
    assert by_batch == st["counts"]["by_batch"] == {"B_thematic": 2704, "A_title": 811, "A_body": 544}
    by_type = log["match_type"].value_counts().to_dict()
    assert by_type == st["counts"]["by_match_type"] == {"thematic": 2704, "alias": 934, "project_name": 421}
    assert set(by_type) <= {"project_name", "alias", "thematic"}


def test_field_consistency_and_char_ranges():
    log = _log()
    assert (log.loc[log["match_type"] == "thematic", "field"] == "body").all()
    assert (log.loc[log["recall_batch"] == "A_title", "field"] == "title").all()
    assert (log.loc[log["recall_batch"].isin(["A_body", "B_thematic"]), "field"] == "body").all()
    assert (log["char_start"] >= 0).all()
    assert log["char_start"].notna().all() and log["char_end"].notna().all()
    assert (log["char_end"] > log["char_start"]).all()
    assert log["snippet"].astype(str).str.len().gt(0).all()
    assert log["matched_term"].astype(str).str.len().gt(0).all()


def test_batch_id_and_lexicon_replayable():
    log, st, lex = _log(), _stats(), _lexicon()
    batch = st["batch_id"]
    assert re.fullmatch(r"[0-9a-f]{16,32}", batch)
    assert lex["batch_id"] == batch
    assert log["batch_id"].nunique() == 1 and log["batch_id"].iloc[0] == batch
    assert re.fullmatch(r"[0-9a-f]{64}", lex["aliases_sha256"])
    assert re.fullmatch(r"[0-9a-f]{64}", lex["thematic_sha256"])
    assert set(lex["thematic"]) == {"学习", "采用", "部署", "研发", "供给"}
    assert set(lex["five_functions"]) == {"智能采编", "媒资管理", "技术运维", "内容供给", "培训"}
    assert lex["weak_cap"] == 100


def test_integrity_and_cooccur():
    log, st = _log(), _stats()
    assert st["integrity"]["dup_candidate_id"] == 0
    assert st["integrity"]["null_publication_id"] == 0
    assert st["integrity"]["bad_char_range"] == 0
    assert st["integrity"]["rows"] == len(log)
    assert int(log["cooccur_ok"].fillna(False).sum()) == st["counts"]["cooccur_ok_rows"] == 3346
    assert st["verdict"] == "PASS"


def test_near_dup_clusters():
    df = pd.read_parquet(STAGED / "near_dup_clusters.parquet")
    st = _stats()["counts"]["C_neardup"]
    assert len(df) == 6716
    assert df["publication_id"].is_unique
    assert df["dup_cluster"].notna().all()
    assert df["dup_cluster"].nunique() == st["clusters"] == 4974
    assert int(df["cluster_size"].max()) == st["max_cluster_size"] == 123
    assert st["anchor_jaccard_ge_0.8"] == 1


def test_projects_observability_backfilled():
    pr = pd.read_parquet(STAGED / "projects.parquet")
    log = _log()
    assert set(pr["observability"]) <= {"高", "中", "低"}
    assert pr["observability"].notna().all()
    assert pr["candidate_docs"].notna().all() and (pr["candidate_docs"] > 0).all()
    # candidate_docs 必须等于 retrieval_log 中 cooccur_ok=True 的去重稿件数
    expected = (log[log["cooccur_ok"].fillna(False).astype(bool)]
                .groupby("project_id")["publication_id"].nunique())
    got = pr.set_index("project_id")["candidate_docs"].astype(int)
    assert got.sort_index().equals(expected.sort_index())
    # observability 分界：<5 低、<20 中、>=20 高
    assert pr["observability"].value_counts().to_dict() == {"低": 40, "中": 15, "高": 5}