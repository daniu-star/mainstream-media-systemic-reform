"""等长窗口与截尾测试（任务书 §10 必测项：同长窗口 / 月末季末截尾）。

口径：所有随访窗口按自然月定义、天数取等长；不足期右截尾到 2026-10-31，
截尾窗口 complete=False 且 estimable=False，但天数仍如实记录（不补齐）。
"""
from __future__ import annotations

import datetime as dt
from pathlib import Path

import pandas as pd
import pytest

from longitudinal import cohort_windows as cw

PANEL = Path(__file__).resolve().parents[1] / "outputs" / "staged" / "panel"
ANCHOR = dt.date(2024, 9, 2)          # 项目认可日 D0（projects registry 唯一可得锚点）
WINDOW_END = dt.date(2026, 10, 31)


# --------------------------------------------------------------------------- #
# 同长窗口：同 months 的完整窗口天数必须落在自然月允许区间内
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("m", cw.FOLLOWUP_MONTHS)
def test_followup_windows_equal_length(m):
    w = cw.followup(ANCHOR, m)
    assert w.complete and not w.truncated
    assert w.start == ANCHOR
    lo, hi = 30 * m - 3, 31 * m + 3      # 自然月长度 28—31 天
    assert lo <= w.observed_days <= hi, f"m={m} 天数 {w.observed_days} 超出等长带"
    assert w.observed_days == cw.days_inclusive(w.start, w.end)
    assert cw.assert_equal_length([w], tolerance_days=3)["ok"] is True


def test_followup_set_shares_one_anchor_and_is_nested():
    ws = cw.followup_set(ANCHOR)
    assert [w.months for w in ws] == list(cw.FOLLOWUP_MONTHS)
    assert all(w.start == ANCHOR for w in ws)
    # 嵌套：6 ⊂ 12 ⊂ 18 ⊂ 24 月窗口
    for a, b in zip(ws, ws[1:]):
        assert a.end < b.end
        assert b.nominal_end > a.nominal_end


def test_followup_set_equal_length_across_months():
    ws = cw.followup_set(ANCHOR)
    for m in cw.FOLLOWUP_MONTHS:
        group = [w for w in ws if w.months == m]
        assert cw.assert_equal_length(group, tolerance_days=3)["ok"] is True


def test_org_clock_months_subset():
    assert cw.ORG_CLOCK_MONTHS == (6, 12)
    assert cw.MATURE_COHORT_MONTHS == (18, 24)
    assert set(cw.ORG_CLOCK_MONTHS) < set(cw.FOLLOWUP_MONTHS)


# --------------------------------------------------------------------------- #
# 右截尾：绝不用"补齐窗口"冒充完整窗口
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("m", [6, 12, 18, 24])
def test_right_truncation_flags(m):
    late = dt.date(2026, 8, 1)
    w = cw.followup(late, m)
    nominal = cw.window_end_for(late, m)
    if nominal > WINDOW_END:
        assert w.truncated is True
        assert w.complete is False
        assert w.end == WINDOW_END
        assert w.nominal_end == nominal
        assert w.observed_days < w.nominal_days
    else:
        assert w.complete and not w.truncated


def test_2026_mid_anchor_six_month_truncated():
    w = cw.followup(dt.date(2026, 5, 2), 6)
    assert (w.start, w.nominal_end, w.end) == (
        dt.date(2026, 5, 2), dt.date(2026, 11, 1), dt.date(2026, 10, 31))
    assert w.truncated and not w.complete
    assert w.observed_days == cw.days_inclusive(dt.date(2026, 5, 2), WINDOW_END)


def test_truncated_windows_excluded_from_equal_length_check():
    ws = [cw.followup(dt.date(2025, 12, 1), 6), cw.followup(dt.date(2026, 8, 1), 6)]
    assert ws[0].complete and not ws[0].truncated
    assert ws[1].truncated and not ws[1].complete
    # 只拿完整窗口比较 → 通过
    assert cw.assert_equal_length([ws[0]], tolerance_days=3)["ok"] is True
    # 混入截尾窗口 → 必须报错（既报"截尾不得参与"，天数也越界）
    with pytest.raises(AssertionError):
        cw.assert_equal_length(ws, require_complete=True)
    with pytest.raises(AssertionError):
        cw.assert_equal_length(ws, require_complete=False)


# --------------------------------------------------------------------------- #
# 缺失锚点：一律 null，绝不拿运行日/首篇报道兜底
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("bad", [None, dt.date(2023, 12, 31), dt.date(2026, 12, 1)])
def test_missing_or_out_of_window_anchor_is_null(bad):
    w = cw.followup(bad, 6)
    assert w.start is None and w.end is None and w.nominal_end is None
    assert w.observed_days is None and w.nominal_days is None
    assert w.complete is False and w.truncated is False
    row = w.to_row()
    assert row["start"] is None and row["end"] is None

# --------------------------------------------------------------------------- #
# project_clock.parquet 落盘断言
# --------------------------------------------------------------------------- #
@pytest.fixture(scope="module")
def clock():
    p = PANEL / "project_clock.parquet"
    if not p.exists():
        pytest.skip("project_clock.parquet 未生成")
    return pd.read_parquet(p)


def test_project_clock_shape(clock):
    assert len(clock) == 60
    assert clock.project_id.is_unique
    assert clock.calendar_version.nunique() == 1
    assert clock.generated_at.notna().all()
    assert clock.n_rows.nunique() == 1 and clock.n_rows.iloc[0] == len(clock)


def test_project_clock_recognized_windows_complete(clock):
    assert pd.to_datetime(clock.recognized_date).eq(pd.Timestamp(ANCHOR)).all()
    for m in cw.FOLLOWUP_MONTHS:
        assert clock[f"project_recognized_m{m}_estimable"].all()
        assert not clock[f"project_recognized_m{m}_truncated"].any()
        assert (clock[f"project_recognized_m{m}_months_observed"] == m).all()
        days = clock[f"project_recognized_m{m}_days_observed"]
        assert days.between(30 * m - 3, 31 * m + 3).all()
    # 23 号窗口全部落在窗口内
    ends = [c for c in clock.columns if c.startswith("project_recognized_m") and c.endswith("_end")]
    for c in ends:
        assert (pd.to_datetime(clock[c]) <= pd.Timestamp(WINDOW_END)).all()


def test_project_clock_deployed_absent_is_null_not_zero(clock):
    assert clock.deployed_date.isna().all(), "部署日在 registry 缺失必须是 null"
    for m in cw.FOLLOWUP_MONTHS:
        assert clock[f"project_deployed_m{m}_start"].isna().all()
        assert clock[f"project_deployed_m{m}_days_observed"].isna().all()
        assert not clock[f"project_deployed_m{m}_estimable"].any()


def test_project_clock_day_bins_are_disjoint_and_cover():
    bins = cw.DAY_BINS
    assert bins[0] == (0, 30) and bins[-1] == (181, 365)
    for (lo1, hi1), (lo2, hi2) in zip(bins, bins[1:]):
        assert hi1 + 1 == lo2, "天区间必须首尾相接且互斥"
        assert lo1 <= hi1 and lo2 <= hi2
    # 0—365 每天恰好落入一个区间
    covered = []
    for lo, hi in bins:
        covered.extend(range(lo, hi + 1))
    assert covered == list(range(0, 366)) and len(covered) == len(set(covered))
