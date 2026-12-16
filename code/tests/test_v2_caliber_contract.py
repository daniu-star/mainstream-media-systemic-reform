"""P1 口径修正 v2 的契约测试（task-8）。

不修改既有 v1 测试：本文件只验证 v2 产物与三口径数字。
运行：cd 正式研究 && PYTHONUTF8=1 ../.venv/Scripts/python.exe -m pytest tests/test_v2_caliber_contract.py -q
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
CODE = ROOT / "code"
STAGED = ROOT / "outputs" / "staged"
AUDIT = ROOT / "outputs" / "audit"

V2_LOG = STAGED / "retrieval_log_v2.parquet"
V1_LOG = STAGED / "retrieval_log.parquet"
ALIASES = STAGED / "aliases.parquet"
CAP_V2_JSON = AUDIT / "capability_stats_v2.json"
CAP_V2_MD = AUDIT / "capability_check_v2.md"
ALIAS_SAMPLE = AUDIT / "alias_precision_sample.csv"
ANCHOR_ID = 1951603


@pytest.fixture(scope="module")
def stats() -> dict:
    assert CAP_V2_JSON.exists(), f"缺少 {CAP_V2_JSON}"
    return json.loads(CAP_V2_JSON.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def log() -> pd.DataFrame:
    assert V2_LOG.exists(), f"缺少 {V2_LOG}（先跑 retrieve.py --caliber-v2）"
    return pd.read_parquet(V2_LOG)


# ---------------------------------------------------------------- 日志结构
def test_v2_log_keeps_all_v1_rows_and_adds_caliber_columns(log: pd.DataFrame) -> None:
    v1 = pd.read_parquet(V1_LOG)
    assert len(log) == len(v1) == 4059
    for col in ("alias_risk", "is_anchor_self", "in_main_caliber", "caliber_batch_id"):
        assert col in log.columns
    # caliber_batch_id 可重放：别名表 sha256 + 口径配置
    cid = str(log["caliber_batch_id"].iloc[0])
    assert 16 <= len(cid) <= 32 and cid == str(stats_batch_id())
    # v1 文件未被覆盖
    assert len(v1) == 4059


def stats_batch_id() -> str:
    return json.loads(CAP_V2_JSON.read_text(encoding="utf-8"))["caliber_batch_id"]


def test_anchor_self_rows_marked_and_excluded_from_main_caliber(log: pd.DataFrame) -> None:
    anchor = log[log["publication_id"] == ANCHOR_ID]
    assert len(anchor) == 460
    assert bool(anchor["is_anchor_self"].all())
    main = log[log["in_main_caliber"].astype(bool)]
    assert (main["publication_id"] != ANCHOR_ID).all()
    # 锚点篇确实会造成 60/60 自我指认：含全部 60 个项目名
    assert anchor["project_id"].nunique() == 60


def test_high_risk_alias_not_in_main_caliber(log: pd.DataFrame) -> None:
    aliases = pd.read_parquet(ALIASES)
    high = set(aliases.loc[aliases["risk_final"] == "high", "alias"].astype(str))
    assert {"看见", "我们的节日", "学习时间"} <= high
    main = log[log["in_main_caliber"].astype(bool)]
    alias_rows = main[main["match_type"] == "alias"]
    assert not set(alias_rows["matched_term"].astype(str)) & high
    assert set(alias_rows["alias_risk"].dropna().unique()) <= {"low", "medium"}
    # high 风险行仍保留在日志里，仅不计主口径
    assert (log["alias_risk"] == "high").sum() > 0


# ---------------------------------------------------------------- Q1 三口径
def test_q1_three_calibers_match_lead_recompute(stats: dict) -> None:
    q1 = stats["q1"]
    assert q1["strict"]["projects_with_hit"] == 27
    assert q1["strict"]["docs_sum_by_project"] == 114
    assert q1["strict"]["docs_distinct"] == 73
    assert q1["strict"]["traceable"] == 2
    assert q1["curated"]["projects_with_hit"] == 39
    assert q1["curated"]["docs_sum_by_project"] == 293
    assert q1["curated"]["docs_distinct"] == 217
    assert q1["curated"]["traceable"] == 9
    assert q1["all"]["projects_with_hit"] == 41
    assert q1["all"]["docs_sum_by_project"] == 352
    assert q1["all"]["docs_distinct"] == 272
    assert q1["all"]["traceable"] == 10
    assert [q1[c]["traceable"] for c in ("strict", "curated", "all")] == [2, 9, 10]


def test_main_caliber_not_60_projects_and_legacy_reproducible(stats: dict) -> None:
    assert stats["main_caliber"] == "curated"
    assert stats["q1"]["curated"]["projects_with_hit"] != 60
    assert stats["q1"]["all"]["projects_with_hit"] != 60
    # 关掉排除锚点 → v1 的 60/60（功能级复现，不写文件）
    sys.path.insert(0, str(CODE))
    import retrieve  # noqa: PLC0415

    log = retrieve.load_v2_log()
    filtered = pd.read_parquet(STAGED / "filtered.parquet", columns=["publication_id", "media_id", "official_name", "publish_date", "title", "body_text"])
    pool = set(filtered["publication_id"].astype("int64"))
    legacy = retrieve.q1_calibers(log, pool, exclude_anchor=False)
    assert legacy["all"]["projects_with_hit"] == 60
    assert legacy["curated"]["projects_with_hit"] == 60


# ---------------------------------------------------------------- Q2/Q3/Q7
def test_q2_deploy_adopt_counts(stats: dict) -> None:
    q2 = stats["q2"]["all"]
    assert q2["部署"]["rows"] == 85
    assert q2["采用"]["rows"] == 9
    assert q2["合计"]["rows"] == 94  # = Lead 的 94 对（G0 用的是行数）
    assert q2["合计"]["pairs"] == 38
    assert q2["合计"]["docs"] == 33
    assert q2["合计"]["projects"] == 18
    # 精选口径更小，且 high 风险别名被排除
    assert stats["q2"]["curated"]["合计"]["rows"] == 80
    assert stats["q2"]["strict"]["合计"]["rows"] == 33


def test_q3_supply_pairs(stats: dict) -> None:
    q3 = stats["q3"]
    assert q3["all"]["pairs"] == 96  # 与 Lead 复算一致
    assert q3["all"]["projects"] == 33
    assert q3["curated"]["pairs"] == 81
    assert q3["strict"]["pairs"] == 27


def test_q7_pool_by_caliber(stats: dict) -> None:
    q7 = stats["q7"]
    assert q7["strict"]["unhit_pool"] == 6663
    assert q7["curated"]["unhit_pool"] == 6568
    assert q7["all"]["unhit_pool"] == 6528
    assert q7["curated"]["hit_docs_in_pool"] + q7["curated"]["unhit_pool"] == 6716


# ---------------------------------------------------------------- 样本与文档
def test_alias_precision_sample() -> None:
    s = pd.read_csv(ALIAS_SAMPLE, encoding="utf-8-sig", dtype=str, keep_default_na=False)
    assert len(s) == 50
    for col in (
        "sample_id", "publication_id", "project_id", "matched_term", "alias_risk",
        "title", "body_excerpt", "judged_correct", "judge_note",
    ):
        assert col in s.columns
    assert s["sample_id"].is_unique
    assert set(s["alias_risk"]) <= {"low", "medium"}
    assert (s["publication_id"].astype("int64") != ANCHOR_ID).all()
    assert s.groupby("project_id").size().max() <= 3
    assert (s["body_excerpt"].str.len() <= 400).all()
    assert (s["judged_correct"] == "").all()  # 待判读


def test_capability_v2_md_content() -> None:
    md = CAP_V2_MD.read_text(encoding="utf-8")
    for token in ("严格", "精选别名", "全别名", "1951603", "篇次和", "可追踪", "94", "96"):
        assert token in md
    assert "60/60" in md  # 旧口径解释必须保留


def test_v2_artifacts_exist_and_v1_untouched() -> None:
    for p in (V2_LOG, CAP_V2_JSON, CAP_V2_MD, ALIAS_SAMPLE):
        assert p.exists(), f"缺少 {p}"
    v1 = pd.read_parquet(V1_LOG)
    assert len(v1) == 4059
    assert "alias_risk" not in v1.columns  # v1 文件结构未变
    assert V2_LOG.stat().st_size > 0 and ALIAS_SAMPLE.stat().st_size > 0

def test_manifest_includes_v2_outputs_and_caliber_section() -> None:
    m = json.loads((AUDIT / "manifest_staged.json").read_text(encoding="utf-8"))
    assert m["outputs"]["retrieval_log_v2"]["rows"] == 4059
    for name in ("capability_check_v2.md", "capability_stats_v2.json", "alias_precision_sample.csv"):
        assert name in m["audit_files"]
        assert m["audit_files"][name]["exists"]
        assert len(m["audit_files"][name]["sha256"]) == 64
    cal = m["caliber"]
    assert cal["caliber_batch_id"] == "b955134a9b6858cc5"
    assert cal["exclude_anchor_ids"] == [ANCHOR_ID]
    assert cal["alias_risk_allow"] == ["low", "medium"]
    assert (cal["main_caliber_rows"], cal["main_caliber_docs"], cal["main_caliber_projects"]) == (3203, 614, 42)
    assert cal["q1_traceable"] == {"strict": 2, "curated": 9, "all": 10}
    assert "60/60" in cal["legacy_caliber"]
    assert any(s["name"] == "caliber_v2" for s in m["steps"])
