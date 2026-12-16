"""覆盖漂移面板测试：unknown 不填零、上下界、与勘察参照逐月对齐。

核心口径（D5）：全库未归一化计数不得直接当趋势（覆盖漂移是头号混杂）。
- 媒体在库但当月无稿 = 观测到的 0 → n_docs=0 / has_doc=False（可判定）
- 媒体整段不在库 = 未观测 → 一律 null（不可判定，绝不填 0）
"""
from __future__ import annotations

import datetime as dt
from pathlib import Path

import pandas as pd
import pytest

from longitudinal import calendar as cal
from longitudinal import coverage as cov

PANEL = Path(__file__).resolve().parents[1] / "outputs" / "staged" / "panel"
BASELINE_DOCS = 2_220_249
BASELINE_FILTERED = 6_716
BASELINE_TIER_ABC = 6_040
BASELINE_TIER_W = 676


@pytest.fixture(scope="module")
def pm():
    p = PANEL / "publisher_month.parquet"
    if not p.exists():
        pytest.skip("publisher_month.parquet 未生成")
    return pd.read_parquet(p)


@pytest.fixture(scope="module")
def curve():
    p = PANEL / "coverage_curve.parquet"
    if not p.exists():
        pytest.skip("coverage_curve.parquet 未生成")
    return pd.read_parquet(p)


def _ref():
    if not cov.REF_YM.exists():
        pytest.skip("参照表 全库统计_按年月.csv 不存在")
    return pd.read_csv(cov.REF_YM, encoding="utf-8-sig")


# --------------------------------------------------------------------------- #
# 稠密网格与上下界
# --------------------------------------------------------------------------- #
def test_grid_is_dense_and_within_window(pm):
    assert len(pm) == 199 * 34, "媒体池 × 34 月必须是稠密网格"
    assert pm.duplicated(["media_id", "month_id"]).sum() == 0
    assert sorted(pm.month_id.unique()) == cal.MONTHS
    assert pm.groupby("media_id").size().eq(34).all()
    assert (pd.to_datetime(pm.month_start) >= pd.Timestamp(cal.WINDOW_START)).all()
    assert (pd.to_datetime(pm.month_end) <= pd.Timestamp(cal.WINDOW_END)).all()
    q4 = pm[pm.quarter_id == "2026Q4"]
    assert len(q4) == 199
    assert (q4.quarter_status == "partial").all()


# --------------------------------------------------------------------------- #
# unknown 不填零（本文件最关键断言）
# --------------------------------------------------------------------------- #
def test_out_of_library_cells_are_null_not_zero(pm):
    out = pm[pm.coverage_flag == "out_of_library"]
    assert len(out) == 748, "22 家库外媒体 × 34 月"
    assert (~out.in_library).all()
    for c in ("n_docs", "has_doc", "n_filtered", "n_filtered_abc", "n_filtered_w"):
        assert out[c].isna().all(), f"{c} 在库外单元必须为 null，不得填 0"
        assert not (out[c] == 0).any(), f"{c} 出现了 0（把未知当成零）"
    assert out.first_doc_date_media.isna().all()


def test_in_library_zero_is_observed_zero(pm):
    z = pm[(pm.in_library) & (pm.coverage_flag == "no_doc_in_library")]
    assert len(z) == 3_021
    assert (z.n_docs == 0).all(), "库内无稿月是观测到的 0（不是 null）"
    assert (z.has_doc == False).all()
    assert (z.n_filtered == 0).all()


def test_in_library_media_never_all_null(pm):
    lib = pm[pm.in_library]
    assert len(lib.media_id.unique()) == 177
    # 至少有一个月是真观测（0 或正数），不允许整段 null
    assert lib.groupby("media_id")["n_docs"].apply(lambda s: s.notna().sum()).eq(34).all()
    assert (lib.n_docs >= 0).all()


# --------------------------------------------------------------------------- #
# 计数守恒与筛选层分层
# --------------------------------------------------------------------------- #
def test_totals_match_baseline(pm):
    assert int(pm.n_docs.sum()) == BASELINE_DOCS
    assert int(pm.n_filtered.sum()) == BASELINE_FILTERED
    assert int(pm.n_filtered_abc.sum()) == BASELINE_TIER_ABC
    assert int(pm.n_filtered_w.sum()) == BASELINE_TIER_W, "W 敏感性层不得丢失"
    assert pm[pm.has_doc == True].shape[0] == 2_997


def test_media_with_doc_range(curve):
    assert curve.n_media_with_doc.min() == 56
    assert curve.n_media_with_doc.max() == 138
    assert (curve.n_media_in_library == 177).all()
    assert (curve.media_pool_size == 199).all()


def test_coverage_trough_flag_is_2024_apr_aug(pm, curve):
    trough = set(curve[curve.is_coverage_trough].month_id)
    assert trough == {"2024-04", "2024-05", "2024-06", "2024-07", "2024-08"}, trough


# --------------------------------------------------------------------------- #
# 与勘察参照逐月对齐（漂移不是脚本产物）
# --------------------------------------------------------------------------- #
def test_monthly_counts_match_reference(curve):
    ref = _ref()
    ref.columns = ["month_id", "n_docs_ref", "n_media_ref"]
    ref["month_id"] = ref.month_id.astype(str).str.strip()
    got = curve[["month_id", "n_docs", "n_media_with_doc"]].merge(ref, on="month_id", how="outer")
    assert len(got) == 34
    assert got.n_docs_ref.notna().all() and got.n_docs.notna().all()
    diff_docs = (got.n_docs.astype(int) - got.n_docs_ref.astype(int)).abs()
    diff_media = (got.n_media_with_doc.astype(int) - got.n_media_ref.astype(int)).abs()
    assert diff_docs.max() == 0, got[diff_docs > 0]
    assert diff_media.max() == 0, got[diff_media > 0]
    assert int(got.n_docs_ref.sum()) == BASELINE_DOCS


def test_curve_ratios_and_window(curve):
    assert len(curve) == 34
    assert curve.month_id.tolist() == cal.MONTHS
    expect = curve.n_media_with_doc / curve.media_pool_size
    assert (abs(curve.share_media_with_doc - expect) < 1e-9).all()
    assert (abs(curve.share_filtered_of_full - curve.n_filtered / curve.n_docs) < 1e-9).all()
    assert curve.share_filtered_of_full.max() < 0.02, "筛选层占比极小，不能当趋势主指标"
    assert curve.share_media_with_doc.between(0, 1).all()
    assert curve.calendar_version.nunique() == 1
    assert curve.generated_at.notna().all()


def test_two_curves_are_separate(curve):
    # 全库曲线与筛选层曲线各自独立，W 层不并入 A/B/C 主曲线
    assert curve.n_filtered_abc.le(curve.n_filtered).all()
    assert curve.n_filtered_w.le(curve.n_filtered).all()
    assert (curve.n_filtered_abc + curve.n_filtered_w == curve.n_filtered).all()
    assert curve.n_media_with_filtered_abc.le(curve.n_media_with_filtered).all()
