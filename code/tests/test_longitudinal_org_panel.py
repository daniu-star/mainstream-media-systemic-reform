"""组织面板测试：F5 固定组不变、两张映射表严格分开、证据缺失不填零。

口径（analysis_plan.yaml data_contract / F5）：
- 刊发机构键 = media_id（F1—F4 主体）；改革主体键 = reform_subject_id（F5 主体），
  两张映射表不得混用主键，也不得互相覆盖。
- F5 主面板 = 2024H1 有稿机构（fixed_panel_2024H1），成员一次确定、不随季度变动。
- 功能集 = config/analysis_plan.yaml#function_set.functions（5 项，G1 冻结）。
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from longitudinal import org_panel as op

PANEL = Path(__file__).resolve().parents[1] / "outputs" / "staged" / "panel"
BASELINE = {
    "media_map": 199,
    "subject_map": 93,
    "f5_subjects": 58,
    "org_function_period": 3_480,
    "eligible": 2_124,
    "main_media": 109,
    "sensitivity_media": 68,
    "project_clock": 60,
    "n_docs_total": 2_220_249,
}
FUNC_IDS = ["F_EDIT", "F_ASSET", "F_OPS", "F_CONTENT", "F_TRAINING"]


def _load(name):
    p = PANEL / f"{name}.parquet"
    if not p.exists():
        pytest.skip(f"{name}.parquet 未生成")
    return pd.read_parquet(p)


@pytest.fixture(scope="module")
def mm():
    return _load("media_map")


@pytest.fixture(scope="module")
def sm():
    return _load("reform_subject_map")


@pytest.fixture(scope="module")
def fp():
    return _load("org_function_period")


@pytest.fixture(scope="module")
def el():
    return _load("eligible_org_panel")


# --------------------------------------------------------------------------- #
# 两张映射表严格分开
# --------------------------------------------------------------------------- #
def test_media_map_keys_are_media_ids(mm):
    assert len(mm) == BASELINE["media_map"]
    assert mm.media_id.is_unique
    assert mm.media_id.str.startswith("m").all()
    assert "reform_subject_id" not in mm.columns, "刊发机构表不得混入改革主体键"
    assert "media_id" in mm.columns and "official_name" in mm.columns


def test_subject_map_keys_are_subject_ids(sm):
    assert len(sm) == BASELINE["subject_map"]
    assert sm.reform_subject_id.is_unique
    assert sm.reform_subject_id.str.startswith("RS_").all()
    assert "media_id" not in sm.columns, "改革主体表主键不得是 media_id"
    assert sm.is_f5_subject.sum() == BASELINE["f5_subjects"]
    assert set(sm.link_status) <= {"linked", "unlinked", "multi_media_conflict"}
    # 主体→媒体只能作为旁路信息存在（列名显式标注 linked/media，绝不得叫 media_id）
    side = [c for c in sm.columns if "media" in c.lower()]
    assert side, "主体表应保留旁路媒体关联列"
    assert all(c.startswith("linked_media") or "media_id_matched" in c for c in side)


def test_mapping_tables_have_no_shared_primary_key(mm, sm):
    assert not set(mm.media_id).intersection(set(sm.reform_subject_id))
    # 同一机构名可以对应多个主体，反之亦然：只允许在 side 列上关联
    merged = mm.merge(sm, on="official_name", how="inner") if "official_name" in sm.columns else None
    if merged is not None:
        assert len(merged) <= max(len(mm), len(sm))


# --------------------------------------------------------------------------- #
# F5 固定组不变（任务书 §10 必测项）
# --------------------------------------------------------------------------- #
def test_main_panel_membership_is_fixed(el):
    assert len(el) == BASELINE["eligible"]
    assert el.duplicated(["media_id", "quarter_id"]).sum() == 0
    assert el.quarter_id.nunique() == 12
    # 每媒体 12 季且角色唯一 = 成员一次确定，不随季度进出
    roles = el.groupby("media_id").panel_role.nunique()
    assert (roles == 1).all(), "同一媒体的 panel_role 在季度间发生变化"
    n_rows = el.groupby("media_id").size()
    assert (n_rows == 12).all()
    main = el[el.panel_role == "main_fixed_2024h1"]
    sens = el[el.panel_role == "sensitivity_time_varying"]
    assert main.media_id.nunique() == BASELINE["main_media"]
    assert sens.media_id.nunique() == BASELINE["sensitivity_media"]
    assert not set(main.media_id) & set(sens.media_id), "主面板与敏感性面板必须互斥"


def test_main_panel_equals_2024h1_eligible(el, mm):
    main_ids = set(el[el.panel_role == "main_fixed_2024h1"].media_id)
    assert main_ids == set(mm[mm.is_eligible_2024h1].media_id)
    # 主面板成员必须在 2024H1 内真实有稿（不是靠后期补进）
    h1 = el[el.quarter_id.isin(["2024Q1", "2024Q2"])].groupby("media_id").n_docs.sum()
    assert (h1[list(main_ids)] > 0).all()
    # 反向：2024H1 无稿的库内媒体绝不在主面板
    zero_h1 = set(ll_media for ll_media in mm[~mm.is_eligible_2024h1].media_id)
    assert not (zero_h1 & main_ids)


def test_quarter_coverage_and_main_analysis(el):
    assert sorted(el.quarter_id.unique()) == sorted(
        ["2024Q1", "2024Q2", "2024Q3", "2024Q4",
         "2025Q1", "2025Q2", "2025Q3", "2025Q4",
         "2026Q1", "2026Q2", "2026Q3", "2026Q4"])
    # 2026Q4 是右截尾 partial 季，不进主分析
    assert not el[el.quarter_id == "2026Q4"].in_main_analysis.any()
    assert el[el.quarter_id != "2026Q4"].in_main_analysis.all()


def test_no_out_of_library_media_in_panel(el, mm):
    # 面板只含在库媒体；库外媒体（22 家）不得以 0 稿身份混入
    assert set(el.media_id) == set(mm[mm.in_library].media_id)
    assert el.n_docs.notna().all(), "库内媒体的季度计数必须可判定（0 或正数）"
    assert int(el.n_docs.sum()) == BASELINE["n_docs_total"]
    assert (el.n_docs >= 0).all()
    assert el.n_docs.dtype.kind in "iu"


def test_baseline_quartile_only_for_main_panel(el):
    q = el[["media_id", "panel_role", "baseline_output_quartile"]].drop_duplicates("media_id")
    main = q[q.panel_role == "main_fixed_2024h1"]
    sens = q[q.panel_role == "sensitivity_time_varying"]
    assert main.baseline_output_quartile.notna().all(), "F5 fallback 分组需四分位覆盖主面板"
    assert set(main.baseline_output_quartile.dropna().astype(int)) <= {1, 2, 3, 4}
    assert sens.baseline_output_quartile.isna().all(), "敏感性面板不预设 F5 分组"


# --------------------------------------------------------------------------- #
# 功能维：5 项冻结功能 × 主体 × 季度，证据缺失一律 null
# --------------------------------------------------------------------------- #
def test_function_set_is_frozen_five(fp):
    got = fp[["function_id", "function_name"]].drop_duplicates()
    assert len(got) == 5
    assert set(got.function_id) == set(FUNC_IDS), "功能集必须与 G1 冻结的 5 项一致"
    assert got.function_name.nunique() == 5
    assert (fp.function_denominator_default == 5).all()
    assert fp.function_set_source.nunique() == 1
    assert "analysis_plan" in fp.function_set_source.iloc[0]


def test_function_panel_is_complete_cross(fp):
    assert len(fp) == BASELINE["org_function_period"]
    assert fp.reform_subject_id.nunique() == BASELINE["f5_subjects"]
    assert fp.quarter_id.nunique() == 12
    assert fp.function_id.nunique() == 5
    per = fp.groupby("reform_subject_id").size()
    assert (per == 60).all(), "每主体必须 5 功能 × 12 季齐全（缺格不得省略）"
    per_q = fp.groupby("quarter_id").size()
    assert per_q.nunique() == 1 and per_q.iloc[0] == BASELINE["f5_subjects"] * 5


def test_evidence_unknown_is_null_not_zero(fp):
    # P0 尚未抽取部署/运行证据：这些列必须全 null，绝不能以 0/False 冒充"未部署"
    for c in ("has_evidence", "evidence_count", "deployment_status", "U_component"):
        assert fp[c].isna().all(), f"{c} 在证据层未抽取时必须为 null"
    assert fp.evidence_layer_status.nunique() == 1
    assert "not_yet_extracted" in fp.evidence_layer_status.iloc[0]
    # 适用性：默认 applicable，not_applicable 需结构性证据 → P0 未启用
    assert fp.applicable.all()
    assert not fp.not_applicable.any()
    assert not fp.unknown_applicability.any()
    assert (fp.function_denominator_default == 5).all()


def test_unlinked_subject_counts_are_null(fp, sm):
    linked = set(sm[sm.link_status == "linked"].reform_subject_id)
    assert len(linked) > 0
    unl = fp[~fp.reform_subject_id.isin(linked)]
    assert unl.org_observed_quarter.isna().all()
    assert unl.n_docs_quarter.isna().all()
    # 已链接但媒体不在库（22 家库外）→ 计数仍为 null，不得填 0
    out_lib = set(sm[(sm.link_status == "linked") & (sm.linked_media_in_library == False)]
                  .reform_subject_id)
    ok = linked - out_lib
    fp_ok = fp[fp.reform_subject_id.isin(ok)]
    assert fp_ok.n_docs_quarter.notna().all()
    fp_out = fp[fp.reform_subject_id.isin(out_lib)]
    assert fp_out.n_docs_quarter.isna().all()
