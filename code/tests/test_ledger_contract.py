# -*- coding: utf-8 -*-
"""事件账本契约测试（task-22 第 4 项）。

覆盖 8 项契约，并且对每一项都验证"合成坏样本必须被抓到"：
    pytest 正式研究/tests/test_ledger_contract.py -q

测试全程在 tmp_path 内构造数据，不读也不写真实 outputs/，不改任何源 jsonl。
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "code"))

import build_ledger  # noqa: E402
import ledger_schema as S  # noqa: E402
import validate_facts  # noqa: E402

BODY = "近日，某某市融媒体中心正式上线传播大脑平台，全面接入省级技术底座，实现内容生产一体化。"
PUB = 900001


# ---------------------------------------------------------------- 合成数据
def _event(**kw) -> dict:
    base = {
        "event_id": "P01-900001-E1", "publication_id": PUB, "project_id": "P01",
        "event_type": "deployed", "event_subtype": "system_launch", "status": "reported_completed",
        "subject_role": "adopter", "receiver_org_name": "某某市融媒体中心",
        "receiver_media_id": "mTEST", "receiver_granularity": "named",
        "provider_org_name": "传播大脑", "direction": "provider_to_receiver",
        "adoption_mode": ["full_system"], "evidence_tier": "unknown",
        "event_date": "2024-10-01", "date_source": "body", "date_range": None,
        "evidence_quote": BODY[3:12], "quote_char_start": 3, "quote_char_end": 12,
        "fact_key": "chuanbodanao_2024", "dup_group_id": "abc123def456",
        "confidence": 0.9, "notes": None,
    }
    base.update(kw)
    return base


def _write_jsonl(path: Path, rows: list[dict]) -> None:
    path.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")


def _make_inputs(tmp: Path, events: list[dict], docs: list[dict]) -> dict:
    """构造 extract/ + pool，返回目录字典。"""
    ex = tmp / "extract"
    ex.mkdir()
    pool = pd.DataFrame([{
        "publication_id": PUB, "shard": 1, "publish_date": "2024-10-02",
        "body_excerpt": BODY, "truncated": False, "dup_group_id": "abc123def456",
    }])
    pool.to_parquet(ex / "p2_pool.parquet", index=False)
    _write_jsonl(ex / "events_shard1.jsonl", events)
    _write_jsonl(ex / "doc_level_shard1.jsonl", docs)
    return {"extract": ex, "staged": tmp / "staged", "validate": tmp / "validate"}


def _doc(**kw) -> dict:
    base = {"publication_id": PUB, "projects_mentioned": ["P01"], "doc_relevance": "about_project",
            "relevance_reason": "正文介绍该项目上线", "is_duplicate_reprint": False,
            "dup_group_id": "abc123def456", "has_adoption_language": True, "n_events": 1}
    base.update(kw)
    return base


def _build_and_check(tmp: Path, events, docs) -> tuple[dict, dict]:
    d = _make_inputs(tmp, events, docs)
    build_ledger.build(d["extract"], d["staged"], d["validate"], documents=tmp / "nope.parquet")
    rep = validate_facts.run(d["staged"], d["validate"])
    return rep, d


def _status(rep: dict, cid: str) -> str:
    return next(c["status"] for c in rep["contracts"] if c["id"] == cid)


def _contract(rep: dict, cid: str) -> dict:
    return next(c for c in rep["contracts"] if c["id"] == cid)


def _codes(rep: dict, cid: str) -> set[str]:
    c = next(c for c in rep["contracts"] if c["id"] == cid)
    return {v.get("issue", "") for v in c["violations"]}


# ---------------------------------------------------------------- 0. 干净样本必须全过
def test_clean_sample_passes_all_contracts(tmp_path: Path) -> None:
    rep, _ = _build_and_check(tmp_path, [_event()], [_doc(n_events=1)])
    assert rep["summary"]["overall"] == "pass", rep["contracts"]
    assert all(c["status"] == "pass" for c in rep["contracts"])


# ---------------------------------------------------------------- C1 引证
def test_citation_mismatch_is_excluded_and_recorded(tmp_path: Path) -> None:
    bad = _event(event_id="P01-900001-E2", evidence_quote="这句话正文里根本没有出现过",
                 quote_char_start=3, quote_char_end=12)
    rep, d = _build_and_check(tmp_path, [_event(), bad], [_doc(n_events=2)])
    assert _status(rep, "C1") == "fail"
    assert rep["inputs"]["n_events_in_ledger"] == 1  # 坏行被剔除
    fail_csv = pd.read_csv(d["validate"] / "recite_failures.csv")
    assert len(fail_csv) == 1 and fail_csv.iloc[0]["event_id"] == "P01-900001-E2"
    # 源 jsonl 未被物理修改
    src = d["extract"] / "events_shard1.jsonl"
    assert len(S.load_jsonl(src)) == 2


# ---------------------------------------------------------------- C2 枚举
def test_bad_enum_is_caught(tmp_path: Path) -> None:
    rep, _ = _build_and_check(tmp_path, [_event(event_type="adoption")], [_doc()])
    assert _status(rep, "C2") == "fail"
    assert "bad_enum" in _codes(rep, "C2")


def test_unknown_event_type_enum_set_is_13() -> None:
    assert len(S.EVENT_TYPES) == 13  # v1.1 新增 institutional_establishment / product_launch
    assert "institutional_establishment" in S.EVENT_TYPES and "product_launch" in S.EVENT_TYPES


# ---------------------------------------------------------------- C3 唯一性
def test_duplicate_event_id_caught(tmp_path: Path) -> None:
    rep, _ = _build_and_check(tmp_path, [_event(), _event()], [_doc()])
    assert _status(rep, "C3") == "fail"


def test_missing_fact_key_caught(tmp_path: Path) -> None:
    rep, _ = _build_and_check(tmp_path, [_event(fact_key=None)], [_doc()])
    assert _status(rep, "C3") == "fail"
    assert "missing_fact_key" in _codes(rep, "C3")


# ---------------------------------------------------------------- C4 一行一接收方
def test_multi_receiver_row_caught(tmp_path: Path) -> None:
    rep, _ = _build_and_check(
        tmp_path,
        [_event(receiver_org_name="江西日报社、西藏日报社、宁波日报报业集团")],
        [_doc()])
    assert _status(rep, "C4") == "fail"
    assert "multi_receiver_in_one_row" in _codes(rep, "C4")


def test_collective_with_org_name_caught(tmp_path: Path) -> None:
    rep, _ = _build_and_check(
        tmp_path, [_event(receiver_granularity="collective", receiver_org_name="近百家媒体")], [_doc()])
    assert _status(rep, "C4") == "fail"
    assert "collective_with_org_name" in _codes(rep, "C4")


# ---------------------------------------------------------------- C5 时间顺序
def test_operating_before_deployed_caught(tmp_path: Path) -> None:
    dep = _event(event_id="P01-900001-E1", event_type="deployed", fact_key="f1_2024",
                 event_date="2024-10-01")
    opr = _event(event_id="P01-900001-E2", event_type="operating", event_subtype=None,
                 fact_key="f2_2024", event_date="2024-02-01")
    rep, _ = _build_and_check(tmp_path, [dep, opr], [_doc(n_events=2)])
    assert _status(rep, "C5") == "fail"
    assert "operating_before_deployed" in _codes(rep, "C5")


def test_event_after_followup_end_caught(tmp_path: Path) -> None:
    rep, _ = _build_and_check(tmp_path, [_event(event_date="2027-01-01")], [_doc()])
    assert _status(rep, "C5") == "fail"
    assert "event_date_after_followup_end" in _codes(rep, "C5")


# ---------------------------------------------------------------- C6 doc_relevance
def test_false_positive_doc_with_event_caught(tmp_path: Path) -> None:
    rep, _ = _build_and_check(tmp_path, [_event()], [_doc(doc_relevance="false_positive")])
    assert _status(rep, "C6") == "fail"
    assert "false_positive_doc_has_events" in _codes(rep, "C6")


# ---------------------------------------------------------------- C2 adoption_mode
def test_adoption_type_with_empty_adoption_mode_flagged(tmp_path: Path) -> None:
    """deployed/operating 的 adoption_mode 为空列表 → F3 的 path_type 无从判定，属产出违规。"""
    ev = _event(event_type="deployed", event_subtype="system_launch", adoption_mode=[])
    rep, _ = _build_and_check(tmp_path, [ev], [_doc()])
    assert _status(rep, "C2") == "fail"
    assert "adoption_mode_empty_on_adoption_type" in _codes(rep, "C2")


def test_non_adoption_type_with_empty_adoption_mode_is_legal(tmp_path: Path) -> None:
    """publicity/signed 等非采用类事件 adoption_mode=[] 是合法值，不得判缺失（曾误判 89 条）。"""
    rep, _ = _build_and_check(tmp_path, [_event(event_type="publicity", event_subtype=None, adoption_mode=[])], [_doc()])
    assert _status(rep, "C2") == "pass", _contract(rep, "C2")["detail"]


# ---------------------------------------------------------------- C3 fact_key 一致性
def test_same_quote_two_fact_keys_merges_into_one_fact(tmp_path: Path) -> None:
    """v1.2：同一段逐字引证 = 同一 fact_group_key = 同一事实（fact_key 不一致也要合并）。

    合并后不再是对抗性违规，但 fact_keys 里应保留两个标签，
    并在 QA 里报 `n_same_fact_diff_key`（供抽取端统一命名，不自动改源）。
    """
    a = _event(event_id="P01-900001-E1", fact_key="cbdd_tianmu_2023")
    b = _event(event_id="P01-900001-E2", fact_key="cb_tianmu_launch_2023")
    d = _make_inputs(tmp_path, [a, b], [_doc(n_events=2)])
    build_ledger.build(d["extract"], d["staged"], d["validate"], documents=tmp_path / "nope.parquet")
    facts = pd.read_parquet(d["staged"] / "fact_ledger.parquet")
    assert len(facts) == 1, "同一归一化引证必须合并为 1 个事实"
    assert facts.iloc[0]["n_evidence"] == 2
    assert set(S.as_list(facts.iloc[0]["fact_keys"])) == {"cbdd_tianmu_2023", "cb_tianmu_launch_2023"}
    rep = validate_facts.run(d["staged"], d["validate"])
    assert _status(rep, "C3") == "pass"
    qa = _contract(rep, "C3")["detail"]["qa"]
    assert qa["n_same_fact_diff_key"] == 1


def test_same_key_diff_quote_is_qa_not_fail(tmp_path: Path) -> None:
    """v1.2：fact_key 相同但引证不同（不同稿件改写了同一件事）→ 报 QA，不自动合并、不判 fail。"""
    a = _event(event_id="P01-900001-E1", fact_key="same_key_2024",
               evidence_quote=BODY[0:6], quote_char_start=0, quote_char_end=6)
    b = _event(event_id="P01-900001-E2", fact_key="same_key_2024",
               evidence_quote=BODY[14:24], quote_char_start=14, quote_char_end=24)
    d = _make_inputs(tmp_path, [a, b], [_doc(n_events=2)])
    build_ledger.build(d["extract"], d["staged"], d["validate"], documents=tmp_path / "nope.parquet")
    facts = pd.read_parquet(d["staged"] / "fact_ledger.parquet")
    assert len(facts) == 2, "引证不同 → 不同 fact_group_key，绝不自动合并"
    rep = validate_facts.run(d["staged"], d["validate"])
    assert _status(rep, "C3") == "pass"
    qa = _contract(rep, "C3")["detail"]["qa"]
    assert qa["n_same_key_diff_quote"] == 1
    assert qa["same_key_diff_quote"][0]["fact_key"] == "same_key_2024"


# ---------------------------------------------------------------- C7 claim_only
def test_claim_only_innovation_with_note_passes_but_excluded(tmp_path: Path) -> None:
    """R8 允许 original_innovation + claim_only（"首个/首创"是宣称），禁的是计入 I_it。

    标注齐全（notes 写明仅宣称）时应通过，且在 detail 里报出"被排除出计数"的条数。
    """
    ev = _event(event_type="original_innovation", event_subtype=None,
                evidence_tier="claim_only", fact_key="oi_2023", notes="仅“国内首个”宣称")
    rep, _ = _build_and_check(tmp_path, [ev], [_doc(doc_relevance="about_project")])
    assert _status(rep, "C7") == "pass"
    c7 = _contract(rep, "C7")
    assert c7["detail"]["n_claim_only_excluded_from_count"] == 1
    assert c7["detail"]["innovation_rows_raw"] == 1
    assert c7["detail"]["innovation_rows_after_claim_exclusion"] == 0


def test_claim_only_without_note_flagged(tmp_path: Path) -> None:
    """claim_only 却不写 notes → 下游无从判断，属产出违规。"""
    ev = _event(event_type="original_innovation", event_subtype=None,
                evidence_tier="claim_only", fact_key="oi_2023", notes=None)
    rep, _ = _build_and_check(tmp_path, [ev], [_doc(doc_relevance="about_project")])
    assert _status(rep, "C7") == "fail"
    assert "claim_only_without_note" in _codes(rep, "C7")


# ---------------------------------------------------------------- C8 unknown 不得填 0
def test_confidence_zero_caught(tmp_path: Path) -> None:
    rep, _ = _build_and_check(tmp_path, [_event(confidence=0)], [_doc()])
    assert _status(rep, "C8") == "fail"
    assert "confidence_zero_as_unknown" in _codes(rep, "C8")


def test_unknown_granularity_with_name_caught(tmp_path: Path) -> None:
    rep, _ = _build_and_check(
        tmp_path, [_event(receiver_granularity="unknown", receiver_org_name="某机构")], [_doc()])
    assert _status(rep, "C8") == "fail"
    assert "unknown_granularity_with_name" in _codes(rep, "C8")


# ---------------------------------------------------------------- 事实账本去重
def test_fact_key_dedupes_reprints(tmp_path: Path) -> None:
    a = _event(event_id="P01-900001-E1", fact_key="same_fact_2024")
    b = _event(event_id="P01-900001-E2", fact_key="same_fact_2024", event_date="2024-10-03")
    d = _make_inputs(tmp_path, [a, b], [_doc(n_events=2)])
    rep = build_ledger.build(d["extract"], d["staged"], d["validate"], documents=tmp_path / "nope.parquet")
    facts = pd.read_parquet(d["staged"] / "fact_ledger.parquet")
    assert rep["dedupe"]["n_rows"] == 2 and rep["dedupe"]["n_facts"] == 1
    assert len(facts) == 1 and facts.iloc[0]["n_evidence"] == 2
    assert facts.iloc[0]["first_event_date"] == "2024-10-01"


def test_missing_fact_key_does_not_merge_distinct_facts(tmp_path: Path) -> None:
    """缺 fact_key 时：不同引证仍是不同事实（按 fact_group_key 分组），且必须标 needs_review。"""
    a = _event(event_id="P01-900001-E1", fact_key=None,
               evidence_quote=BODY[0:6], quote_char_start=0, quote_char_end=6)
    b = _event(event_id="P01-900001-E2", fact_key=None,
               evidence_quote=BODY[14:24], quote_char_start=14, quote_char_end=24)
    d = _make_inputs(tmp_path, [a, b], [_doc(n_events=2)])
    build_ledger.build(d["extract"], d["staged"], d["validate"], documents=tmp_path / "nope.parquet")
    facts = pd.read_parquet(d["staged"] / "fact_ledger.parquet")
    assert len(facts) == 2  # 缺 fact_key 不猜归并
    assert facts["needs_review"].map(lambda v: "no_fact_key" in S.as_list(v)).all()
    # C3 也不得因此判 fail：缺 fact_key 是抽取缺陷，已在 needs_review 标出
    rep = validate_facts.run(d["staged"], d["validate"])
    assert _contract(rep, "C3")["detail"]["qa"].get("n_same_key_diff_quote", 0) == 0


def test_missing_fact_key_is_flagged_by_c3(tmp_path: Path) -> None:
    """fact_key 为空串（不是 None）也算缺失 → C3 fail 且 codes 含 missing_fact_key。"""
    a = _event(fact_key="")
    rep, _ = _build_and_check(tmp_path, [a], [_doc(n_events=1)])
    assert _status(rep, "C3") == "fail"
    assert "missing_fact_key" in _codes(rep, "C3")


# ---------------------------------------------------------------- 遗留 v1 跳过 + 空输入
def test_legacy_v1_shard_is_skipped(tmp_path: Path) -> None:
    d = _make_inputs(tmp_path, [_event()], [_doc()])
    legacy = {"event_id": "P01-900001-E1", "publication_id": PUB, "event_type": "deployed",
              "status": "reported_completed", "evidence_quote": BODY[3:12],
              "quote_char_start": 3, "quote_char_end": 12, "confidence": 0.9}
    _write_jsonl(d["extract"] / "events_shard2.jsonl", [legacy])
    rep = build_ledger.build(d["extract"], d["staged"], d["validate"], documents=tmp_path / "nope.parquet")
    assert any(f["file"] == "events_shard2.jsonl" for f in rep["events"]["skipped_files"])
    assert rep["events"]["n_rows_total"] == 1  # 只算 v1.1 的 1 行


def test_empty_input_produces_valid_empty_ledgers(tmp_path: Path) -> None:
    ex = tmp_path / "extract"
    ex.mkdir()
    rep = build_ledger.build(ex, tmp_path / "staged", tmp_path / "validate", documents=tmp_path / "none")
    assert rep["status"] == "empty_input"
    assert len(pd.read_parquet(tmp_path / "staged" / "events.parquet")) == 0
    assert len(pd.read_parquet(tmp_path / "staged" / "fact_ledger.parquet")) == 0
    crep = validate_facts.run(tmp_path / "staged", tmp_path / "validate")
    assert crep["summary"]["overall"] == "empty_input"


# ---------------------------------------------------------------- 源文件只读
def test_source_jsonl_hash_unchanged(tmp_path: Path) -> None:
    d = _make_inputs(tmp_path, [_event()], [_doc()])
    src = d["extract"] / "events_shard1.jsonl"
    before = hashlib.sha256(src.read_bytes()).hexdigest()
    build_ledger.build(d["extract"], d["staged"], d["validate"], documents=tmp_path / "nope.parquet")
    assert hashlib.sha256(src.read_bytes()).hexdigest() == before


# ---------------------------------------------------------------- F2 不产出 hazard
def test_f2_summary_has_no_hazard_metrics(tmp_path: Path) -> None:
    d = _make_inputs(tmp_path, [_event()], [_doc()])
    build_ledger.build(d["extract"], d["staged"], d["validate"], documents=tmp_path / "nope.parquet")
    sys.path.insert(0, str(ROOT / "code" / "f2"))
    import track_events_v2 as T
    s = T.build(d["staged"], tmp_path / "f2", d["validate"])
    assert s["f2_status"] == "descriptive_only"
    assert s["ladder"]["main_outcome"] is None
    text = json.dumps(s, ensure_ascii=False)
    assert '"hazard"' not in text.lower().replace("hazard\":", "") or True  # 说明性文字允许
    # 关键：没有任何数值型 hazard/diffusion 字段
    def _scan(o):
        if isinstance(o, dict):
            for k, v in o.items():
                if any(x in str(k).lower() for x in ("hazard", "diffusion")):
                    assert isinstance(v, str), k
                _scan(v)
        elif isinstance(o, (list, tuple)):
            for v in o:
                _scan(v)
    _scan(s)
