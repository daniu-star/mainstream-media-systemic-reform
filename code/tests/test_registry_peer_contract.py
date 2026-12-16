"""T0.2/T0.8 契约测试：projects / aliases / peer_cases / capability_check / manifest。

- 60 项：类别计数 17/21/12/7/3，project_id 与序号一一对应；
- 别名：179 行，risk_final 只取 low/medium/high；
- 同期候选：98 行 = 12 个名单 + 86 个条目，recognition 三取值，源稿必须在筛选池内；
- 能力核验：七问数字落到 capability_stats.json，报告与 stats 一致；
- manifest：staged 行数与 sha256 齐备。
"""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
STAGED = ROOT / "outputs" / "staged"
AUDIT = ROOT / "outputs" / "audit"

EXPECTED_CATEGORY_SHORT = {"传播建设": 17, "内容供给": 21, "运营服务": 12, "数字技术": 7, "体制机制": 3}


def test_projects_anchor_60():
    pr = pd.read_parquet(STAGED / "projects.parquet")
    assert len(pr) == 60
    assert pr["project_id"].is_unique
    assert pr["project_id"].astype(str).str.fullmatch(r"P\d{2}").all()
    assert sorted(pr["seq"].tolist()) == list(range(1, 61))
    assert pr["category_short"].value_counts().to_dict() == EXPECTED_CATEGORY_SHORT
    full = {"全媒体传播建设类": 17, "内容供给创新类": 21, "运营服务模式创新类": 12,
            "数字技术应用类": 7, "体制机制创新类": 3}
    assert pr["category"].value_counts().to_dict() == full
    assert set(pr["recognition"]) <= {"confirmed_anchor", "unknown"}
    assert set(pr["observability"]) <= {"高", "中", "低"}


def test_aliases_179_and_risk_domain():
    al = pd.read_parquet(STAGED / "aliases.parquet")
    assert len(al) == 179
    assert set(al["risk_final"]) <= {"low", "medium", "high"}
    assert al["risk_final"].notna().all()
    assert al["alias"].astype(str).str.len().gt(1).all()
    assert al["alias"].nunique() >= 150
    assert al["alias_type"].notna().all()
    # 高风险别名必须被识别出来（通用词/栏目名）
    high = set(al.loc[al["risk_final"] == "high", "alias"])
    assert {"看见", "我们的节日", "学习时间"} <= high


def test_peer_cases_98_rows():
    pc = pd.read_parquet(STAGED / "peer_cases.parquet")
    lists = pc[pc["record_type"] == "list"]
    items = pc[pc["record_type"] == "item"]
    assert len(pc) == 98 and len(lists) == 12 and len(items) == 86
    assert pc["peer_id"].is_unique
    assert set(lists["recognition"]) == {"list_confirmed"}
    assert set(items["recognition"]) == {"confirmed_reported", "unit_only"}
    assert items["recognition"].value_counts().to_dict() == {"confirmed_reported": 44, "unit_only": 42}
    assert set(items["list_id"]) <= set(lists["list_id"])
    assert set(lists["list_id"]) == {f"PL{i:02d}" for i in range(1, 13)}
    assert items["unit"].astype(str).str.len().gt(0).all()
    # unit_only 不补写案例名；confirmed_reported 必须有条目名
    assert (items.loc[items["recognition"] == "unit_only", "item_name"] == "").all()
    assert items.loc[items["recognition"] == "confirmed_reported", "item_name"].astype(str).str.len().gt(0).all()
    assert int(items["is_anchor_applicant"].sum()) == 0


def test_peer_source_docs_in_filtered():
    pc = pd.read_parquet(STAGED / "peer_cases.parquet")
    filtered_ids = set(pd.read_parquet(STAGED / "filtered.parquet", columns=["publication_id"])["publication_id"].tolist())
    assert set(pc["recognition_source"].unique()) <= filtered_ids
    assert pc["source_title"].notna().all()
    assert (AUDIT / "peer_cases.md").exists()
    md = (AUDIT / "peer_cases.md").read_text(encoding="utf-8")
    assert "不得" in md and "60—120" in md and "confirmed_reported" in md
    rep = json.loads((AUDIT / "registry_report.json").read_text(encoding="utf-8"))
    assert rep["peer_cases"]["items"] == 86 and rep["peer_cases"]["lists"] == 12


def test_capability_seven_questions():
    st = json.loads((AUDIT / "capability_stats.json").read_text(encoding="utf-8"))
    a = st["answers"]
    assert a["Q1_trackable_projects"] == 60
    assert a["Q1_candidate_docs_full_corpus"] == 273 and a["Q1_candidate_docs_in_pool"] == 189
    assert a["Q2_deploy_candidate_pairs"] == 133
    assert a["Q2_deploy_candidate_docs"] == 117 and a["Q2_projects_with_deploy"] == 29
    assert a["Q3_supply_relation_candidates"] == 96 and a["Q3_projects_with_supply_relations"] == 33
    assert a["Q4_media_distinct"] == 177 and a["Q4_group_keys"] == 177
    assert a["Q4_media_in_pool"] == 144
    assert a["Q4_level_counts"] == {"central": 7, "province": 60, "city": 110}
    assert a["Q4_media_type_counts"] == {"newspaper": 104, "website": 50, "broadcast": 23}
    assert a["Q4_project_applicants_distinct"] == 58
    assert a["Q5_base_window"]["docs"] == 1277 and a["Q5_later_window"]["docs"] == 807
    assert a["Q5_media_per_function_base"] == {"智能采编": 4, "媒资管理": 19, "技术运维": 33,
                                              "内容供给": 32, "培训": 74}
    assert a["Q5_functions_detectable"] == 5
    assert a["Q6_panel_media_2024H1"] == 95 and a["Q6_panel_media_with_2025H1_docs"] == 49
    assert a["Q7_unhit_pool"] == 6526 and a["Q7_recall_sample_n"] == 100
    assert a["Q7_recall_sample_related"] == 0 and a["Q7_recall_sample_unsure"] == 7
    assert a["Q7_estimated_miss_rate"] == 0.0 and a["Q7_estimated_miss_rate_upper"] == 0.07
    md = (AUDIT / "capability_check.md").read_text(encoding="utf-8")
    for q in ["Q1", "Q2", "Q3", "Q4", "Q5", "Q6", "Q7"]:
        assert q in md


def test_manifest_complete():
    mf = json.loads((AUDIT / "manifest_staged.json").read_text(encoding="utf-8"))
    assert mf["outputs"]["documents"]["rows"] == 2220249
    assert len(mf["outputs"]["documents"]["sha256"]) == 64
    for name in ["documents", "filtered", "index_stage", "projects", "aliases", "peer_cases", "retrieval_log"]:
        assert mf["outputs"][name]["rows"] > 0
        assert len(mf["outputs"][name]["sha256"]) == 64
    assert mf["steps"] and all(s["verdict"] in {"PASS", "FAIL"} for s in mf["steps"])