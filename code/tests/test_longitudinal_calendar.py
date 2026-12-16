"""日历口径测试：①日期上下界 ②跨季/跨年月末 ③年度=各年 1—10 月 ④右截尾。

对应任务书 §10 必测项（日期上下界、月末季末截尾）。
"""
from __future__ import annotations

import datetime as dt
from pathlib import Path

import pandas as pd
import pytest

from longitudinal import calendar as cal

PANEL = Path(__file__).resolve().parents[1] / "outputs" / "staged" / "panel"


# --------------------------------------------------------------------------- #
# 日期上下界
# --------------------------------------------------------------------------- #
def test_window_constants():
    assert cal.WINDOW_START == dt.date(2024, 1, 1)
    assert cal.WINDOW_END == dt.date(2026, 10, 31)
    assert len(cal.MONTHS) == 34
    assert cal.MONTHS[0] == "2024-01" and cal.MONTHS[-1] == "2026-10"
    assert len(cal.QUARTERS_FULL) == 11


def test_month_bounds_never_cross_window():
    for m in cal.MONTHS:
        s, e = cal.month_bounds(m)
        assert s >= cal.WINDOW_START, f"{m} 起点越界"
        assert e <= cal.WINDOW_END, f"{m} 终点越界：{e}"
    assert cal.month_bounds("2024-01")[0] == dt.date(2024, 1, 1)
    assert cal.month_bounds("2026-10")[1] == dt.date(2026, 10, 31)
    # 2026-10 之后的月份不得存在
    assert "2026-11" not in cal.MONTHS and "2026-12" not in cal.MONTHS


def test_in_window_edges():
    assert cal.in_window(dt.date(2024, 1, 1))
    assert cal.in_window(dt.date(2026, 10, 31))
    assert not cal.in_window(dt.date(2023, 12, 31))
    assert not cal.in_window(dt.date(2026, 11, 1))


# --------------------------------------------------------------------------- #
# 跨季 / 跨年月末（含闰年 2 月）
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("y,m,d", [
    (2024, 2, 29),   # 闰年
    (2025, 2, 28),
    (2026, 2, 28),
    (2024, 4, 30), (2024, 6, 30), (2024, 9, 30), (2024, 11, 30), (2024, 12, 31),
])
def test_month_end_calendar_math(y, m, d):
    assert cal.last_day(y, m) == dt.date(y, m, d)
    assert cal.month_bounds(cal.month_id_of(dt.date(y, m, d)))[1] == dt.date(y, m, d)


@pytest.mark.parametrize("qid,s,e", [
    ("2024Q1", dt.date(2024, 1, 1), dt.date(2024, 3, 31)),
    ("2024Q2", dt.date(2024, 4, 1), dt.date(2024, 6, 30)),
    ("2024Q3", dt.date(2024, 7, 1), dt.date(2024, 9, 30)),
    ("2024Q4", dt.date(2024, 10, 1), dt.date(2024, 12, 31)),
    ("2025Q3", dt.date(2025, 7, 1), dt.date(2025, 9, 30)),
    ("2026Q1", dt.date(2026, 1, 1), dt.date(2026, 3, 31)),
])
def test_quarter_months_have_no_gap(qid, s, e):
    got_s, got_e = cal.quarter_bounds(qid)
    assert (got_s, got_e) == (s, e)
    # 季度由 3 个自然月拼成，相邻月必须首尾相接（跨季不丢日、不重日）
    months = [m for m in cal.MONTHS if cal.quarter_of(m) == qid]
    assert len(months) == 3
    prev_end = None
    for m in months:
        ms, me = cal.month_bounds(m)
        if prev_end is not None:
            assert (ms - prev_end).days == 1, f"{qid} 月份不连续：{m}"
        prev_end = me
    assert cal.month_bounds(months[0])[0] == s
    assert cal.month_bounds(months[-1])[1] == e


def test_add_months_month_end_alignment():
    # 月末加月必须落在目标月月末（不是简单 +30 天）
    assert cal.add_months(dt.date(2024, 1, 31), 1) == dt.date(2024, 2, 29)
    assert cal.add_months(dt.date(2024, 3, 31), 1) == dt.date(2024, 4, 30)
    assert cal.add_months(dt.date(2024, 2, 29), 12) == dt.date(2025, 2, 28)
    assert cal.add_months(dt.date(2024, 6, 30), 6) == dt.date(2024, 12, 30)


# --------------------------------------------------------------------------- #
# 右截尾 / partial 季度 / 年度口径
# --------------------------------------------------------------------------- #
def test_last_quarter_is_partial_and_truncated():
    # quarter_bounds 返回名义自然季（2026Q4 名义止于 12-31），实际观测末端由 truncate 给出
    q_s, q_e = cal.quarter_bounds("2026Q4")
    assert (q_s, q_e) == (dt.date(2026, 10, 1), dt.date(2026, 12, 31))
    end, truncated = cal.truncate(q_s, q_e)
    assert (end, truncated) == (dt.date(2026, 10, 31), True), "2026Q4 必须右截尾到 2026-10-31"
    assert "2026Q4" not in cal.QUARTERS_FULL
    # 完整季不得被截尾
    for q in cal.QUARTERS_FULL:
        s, e = cal.quarter_bounds(q)
        assert cal.truncate(s, e) == (e, False), q


def test_annual_rule_jan_oct():
    for y in cal.YEARS:
        s, e = cal.year_bounds_jan_oct(y)
        assert (s, e) == (dt.date(y, 1, 1), dt.date(y, 10, 31)), "年度口径=各年 1—10 月"
        n = cal.days_inclusive(s, e)
        # 闰年 2024=305，平年=304
        assert n == (305 if y % 4 == 0 else 304)


# --------------------------------------------------------------------------- #
# calendar.parquet 实测断言（落盘件与函数同源）
# --------------------------------------------------------------------------- #
@pytest.fixture(scope="module")
def cal_df():
    p = PANEL / "calendar.parquet"
    if not p.exists():
        pytest.skip("calendar.parquet 未生成")
    return pd.read_parquet(p)


def test_calendar_table_structure(cal_df):
    assert cal_df.period_kind.nunique() == 3
    assert (cal_df.period_kind == "month").sum() == 34
    assert (cal_df.period_kind == "quarter").sum() == 12
    assert (cal_df.period_kind == "year").sum() == 3
    assert cal_df.calendar_version.dropna().unique().tolist() == [cal.CALENDAR_VERSION]
    assert cal_df.generated_at.notna().all()
    assert cal_df.n_rows.dropna().unique().tolist() == [len(cal_df)]


def test_calendar_table_bounds(cal_df):
    start = pd.to_datetime(cal_df.start_date)
    end = pd.to_datetime(cal_df.end_date)
    assert start.min() == pd.Timestamp(cal.WINDOW_START)
    assert end.max() == pd.Timestamp(cal.WINDOW_END)
    assert (start >= pd.Timestamp(cal.WINDOW_START)).all()
    assert (end <= pd.Timestamp(cal.WINDOW_END)).all()


def test_only_2026q4_partial(cal_df):
    q = cal_df[cal_df.period_kind == "quarter"]
    partial = q[q.status == "partial"]
    assert partial.period_id.tolist() == ["2026Q4"]
    assert pd.to_datetime(partial.end_date).iloc[0] == pd.Timestamp(cal.WINDOW_END)
    assert bool(partial.truncated_by_window_end.iloc[0]) is True


def test_calendar_table_matches_functions(cal_df):
    for _, r in cal_df[cal_df.period_kind == "month"].iterrows():
        s, e = cal.month_bounds(r.period_id)
        assert r.start_date == s and r.end_date == e
    for q in cal.QUARTERS_FULL:
        s, e = cal.quarter_bounds(q)
        got = cal_df[(cal_df.period_kind == "quarter") & (cal_df.period_id == q)]
        assert got.end_date.iloc[0] == e
