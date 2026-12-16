"""项目时钟/事件时间测试：引用偏移、区间互斥、时间顺序、缺失=null。

口径：D0=认可日（项目）或部署日（组织）；0-30 / 31-90 / 91-180 / 181-365 天
为互斥闭区间；<0 记 pre_anchor、>365 记 beyond_365、锚点或事件缺失记 missing，
三者都不并入主区间，也不得用 0 冒充"当天"。
"""
from __future__ import annotations

import datetime as dt
from pathlib import Path

import pandas as pd
import pytest

from longitudinal import event_time as et

PANEL = Path(__file__).resolve().parents[1] / "outputs" / "staged" / "panel"
D0 = dt.date(2024, 9, 2)


# --------------------------------------------------------------------------- #
# 引用偏移与区间互斥
# --------------------------------------------------------------------------- #
def test_relative_days_missing_is_none_not_zero():
    assert et.relative_days(None, dt.date(2025, 1, 1)) is None
    assert et.relative_days(D0, None) is None
    assert et.relative_days(None, None) is None
    assert et.relative_days(D0, D0) == 0
    # 关键：缺失与"当天"必须可区分（0 是真实观测，None 是不可得）
    assert et.relative_days(D0, D0) != et.relative_days(D0, None)


@pytest.mark.parametrize("rel,expect_bin,expect_reason", [
    (-9999, None, "pre_anchor"), (-1, None, "pre_anchor"),
    (0, "0-30d", "ok"), (1, "0-30d", "ok"), (30, "0-30d", "ok"),
    (31, "31-90d", "ok"), (60, "31-90d", "ok"), (90, "31-90d", "ok"),
    (91, "91-180d", "ok"), (180, "91-180d", "ok"),
    (181, "181-365d", "ok"), (365, "181-365d", "ok"),
    (366, None, "beyond_365"), (9999, None, "beyond_365"),
])
def test_bin_edges_closed_and_exclusive(rel, expect_bin, expect_reason):
    assert et.assign_bin(rel) == (expect_bin, expect_reason)


def test_assign_bin_missing_is_null():
    bid, reason = et.assign_bin(None)
    assert bid is None and reason == "missing"


def test_every_day_maps_to_exactly_one_bin():
    seen = {}
    for d in range(0, 366):
        bid, reason = et.assign_bin(d)
        assert reason == "ok"
        assert bid in {b[2] for b in et.BINS}
        seen.setdefault(bid, []).append(d)
    # 每个区间连续、互斥、无缝
    expected = [(0, 30), (31, 90), (91, 180), (181, 365)]
    for (lo, hi), (b_lo, b_hi, bid) in zip(expected, et.BINS):
        assert (b_lo, b_hi) == (lo, hi)
        assert seen[bid] == list(range(lo, hi + 1))
    total = sum(len(v) for v in seen.values())
    assert total == 366
    for d in (-1, 366, -2, 500):
        assert et.assign_bin(d)[1] != "ok"


def test_assign_event_keeps_bin_day_range():
    r = et.assign_event(D0, D0 + dt.timedelta(days=95))
    assert r["rel_days"] == 95 and r["bin_id"] == "91-180d"
    assert (r["bin_day_start"], r["bin_day_end"]) == (91, 180)
    r = et.assign_event(D0, D0 - dt.timedelta(days=3))
    assert r["rel_days"] == -3 and r["bin_id"] is None and r["bin_reason"] == "pre_anchor"
    assert r["bin_day_start"] is None and r["bin_day_end"] is None


# --------------------------------------------------------------------------- #
# 时间顺序（引用偏移随事件日单调）
# --------------------------------------------------------------------------- #
def test_relative_days_monotonic_in_event_date():
    days = [et.relative_days(D0, D0 + dt.timedelta(days=k)) for k in range(0, 400, 37)]
    assert days == sorted(days) and all(isinstance(d, int) for d in days)
    # 跨月/跨年边界不跳：12-31→01-01 连续
    a = et.relative_days(dt.date(2024, 12, 31), dt.date(2025, 1, 1))
    assert a == 1


# --------------------------------------------------------------------------- #
# 定义表落盘断言
# --------------------------------------------------------------------------- #
@pytest.fixture(scope="module")
def etdf():
    p = PANEL / "event_time.parquet"
    if not p.exists():
        pytest.skip("event_time.parquet 未生成")
    return pd.read_parquet(p)


def test_event_time_table_structure(etdf):
    assert len(etdf) == 40
    assert set(etdf.clock_type) == {c for c, _ in et.CLOCK_TYPES}
    day = etdf[etdf.period_kind == "day_bin"]
    assert len(day) == 28                      # 4 时钟 ×(4 主区间+pre+beyond+missing)
    for clock, g in day.groupby("clock_type"):
        assert g.is_main_bin.sum() == 4, clock
        assert set(g[g.is_main_bin].bin_id) == {b[2] for b in et.BINS}
        assert set(g[~g.is_main_bin].bin_id) == {"pre_anchor", "beyond_365", "missing"}
    assert (etdf.calendar_version == "cal-v1.2024M01-2026M10").all()
    assert etdf.generated_at.notna().all()
    assert etdf.n_rows.dropna().unique().tolist() == [40]


def test_month_windows_are_6_12_18_24(etdf):
    mw = etdf[etdf.period_kind == "month_window"]
    assert len(mw) == 12
    assert sorted(mw.bin_id.unique()) == ["12m", "18m", "24m", "6m"]
    assert set(mw.clock_type) == {"project_recognized", "project_deployed", "org_deployed"}
    assert (mw.month_start == 0).all()
    assert (mw.month_end == mw.bin_index * 6).all()   # 6/12/18/24


def test_assert_bins_passes(etdf):
    res = et.assert_bins(etdf)
    assert res["ok"] is True, res
    edges = res["edges"]
    assert edges["0"] == "0-30d" and edges["30"] == "0-30d"
    assert edges["31"] == "31-90d" and edges["90"] == "31-90d"
    assert edges["91"] == "91-180d" and edges["180"] == "91-180d"
    assert edges["181"] == "181-365d" and edges["365"] == "181-365d"
    # 边界外一律落空（不并入主区间）
    assert edges["-1"] is None and edges["366"] is None


def test_bin_day_range_matches_bins():
    for lo, hi, bid in et.BINS:
        assert et.bin_day_range(bid) == (lo, hi)
    # 非主区间没有天区间（不得伪造 0 起点）
    assert et.bin_day_range("pre_anchor") is None
    assert et.bin_day_range("missing") is None
    assert et.bin_day_range("beyond_365") is None
