"""calendar.py — 全项目唯一时间源（D3）。

口径（不得自行改动，来自 config/analysis_plan_v0.yaml 的 time 段 与 P0任务书 §任务书2）：
- 研究窗口 2024-01-01 — 2026-10-31（右端含，左端含）
- 34 个自然月（2024-01..2026-10）
- 11 个完整季度 2024Q1..2026Q3；2026Q4 只观测到 10 月 → status=partial
- 年度口径统一为各年 1—10 月（不是自然年 1—12 月，也不是财年）
- 所有周期都同时给出 nominal_end（自然边界）与 end_date（窗口内可观测终点），
  截尾一律显式标注，不静默缩短。

本文件是唯一允许定义窗口边界的地方；其它模块一律 import 这里。
"""
from __future__ import annotations

import datetime as _dt
import json
import os
import sys
from pathlib import Path

import pandas as pd

# ---------------------------------------------------------------- 常量（唯一事实源）
WINDOW_START = _dt.date(2024, 1, 1)
WINDOW_END = _dt.date(2026, 10, 31)
CALENDAR_VERSION = "cal-v1.2024M01-2026M10"
ANNUAL_RULE = "各年 1—10 月（jan_oct）"
PROJECT_ROOT = Path(__file__).resolve().parents[3]          # 主流媒体系统性变革/
RESEARCH_ROOT = PROJECT_ROOT / "正式研究"
PANEL_DIR = RESEARCH_ROOT / "outputs" / "staged" / "panel"

MONTHS = [f"{y}-{m:02d}" for y in (2024, 2025, 2026)
          for m in range(1, (10 if y == 2026 else 12) + 1)]
QUARTERS_FULL = ["2024Q1", "2024Q2", "2024Q3", "2024Q4",
                "2025Q1", "2025Q2", "2025Q3", "2025Q4",
                "2026Q1", "2026Q2", "2026Q3"]
YEARS = [2024, 2025, 2026]


def _utc_now() -> str:
    return _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# ---------------------------------------------------------------- 原子日期运算
def last_day(y: int, m: int) -> _dt.date:
    # 不 import 标准库 calendar（本模块同名，直接以脚本运行时会互相遮蔽）
    return _dt.date(y, 12, 31) if m == 12 else (_dt.date(y, m + 1, 1) - _dt.timedelta(days=1))


def month_start(d: _dt.date) -> _dt.date:
    return _dt.date(d.year, d.month, 1)


def month_end_of(d: _dt.date) -> _dt.date:
    return last_day(d.year, d.month)


def month_id_of(d: _dt.date) -> str:
    return f"{d.year}-{d.month:02d}"


def month_bounds(mid: str) -> tuple[_dt.date, _dt.date]:
    y, m = int(mid[:4]), int(mid[5:7])
    return _dt.date(y, m, 1), last_day(y, m)


def add_months(d: _dt.date, k: int) -> _dt.date:
    """加 k 个自然月，保持"月末对齐"：2024-01-31 +1m = 2024-02-29；
    非月末日期被截到目标月末（2024-01-30 +1m = 2024-02-29）。"""
    total = (d.year * 12 + (d.month - 1)) + k
    y, m = total // 12, total % 12 + 1
    return _dt.date(y, m, min(d.day, last_day(y, m).day))


def window_end_for(anchor: _dt.date, months: int) -> _dt.date:
    """window = [anchor, anchor + months - 1 天]，含两端。"""
    return add_months(anchor, months) - _dt.timedelta(days=1)


def truncate(start: _dt.date, nominal_end: _dt.date,
             window_end: _dt.date = WINDOW_END) -> tuple[_dt.date, bool]:
    """右截尾到研究窗口；返回 (可观测终点, 是否被截)。"""
    if nominal_end > window_end:
        return window_end, True
    return nominal_end, False


def days_inclusive(start: _dt.date, end: _dt.date) -> int:
    if end < start:
        return 0
    return (end - start).days + 1


def in_window(d: _dt.date | None) -> bool:
    return d is not None and WINDOW_START <= d <= WINDOW_END


def quarter_of(mid: str) -> str:
    y, m = int(mid[:4]), int(mid[5:7])
    return f"{y}Q{(m - 1) // 3 + 1}"


def quarter_bounds(qid: str) -> tuple[_dt.date, _dt.date]:
    y, q = int(qid[:4]), int(qid[-1])
    qs = _dt.date(y, 3 * (q - 1) + 1, 1)
    qe = last_day(y, 3 * q)
    return qs, qe


def year_bounds_jan_oct(y: int) -> tuple[_dt.date, _dt.date]:
    return _dt.date(y, 1, 1), _dt.date(y, 10, 31)


def month_index(mid: str) -> int:
    return MONTHS.index(mid) + 1


def quarter_index(qid: str) -> int:
    return quarter_ids().index(qid) + 1


def quarter_ids() -> list[str]:
    return [f"{y}Q{q}" for y in (2024, 2025, 2026) for q in (1, 2, 3, 4)]


def filter_window(df: pd.DataFrame, col: str) -> pd.DataFrame:
    """统一右截尾：去掉 2026-10-31 之后的行（验收项：窗口外无行）。"""
    d = pd.to_datetime(df[col]).dt.date
    return df[(d >= WINDOW_START) & (d <= WINDOW_END)].copy()


# ---------------------------------------------------------------- 日历表
def build_calendar() -> pd.DataFrame:
    """月度 / 季度 / 年度三种粒度合并在同一张"日历维度表"（long 格式）。

    每行都带：
      period_kind, period_id, start_date, nominal_end, end_date(可观测终点),
      n_months, nominal_days, observed_days, status(complete|partial),
      truncated_by_window_end, in_main_analysis, 以及 generated_at/calendar_version/n_rows。
    """
    rows: list[dict] = []
    n_rows_placeholder = 0  # 先占位，最后回填真实行数

    # ---- 月
    for i, mid in enumerate(MONTHS, start=1):
        s, e = month_bounds(mid)
        obs, trunc = truncate(s, e)
        rows.append(dict(
            period_kind="month", period_id=mid, period_level=1, period_index=i,
            parent_id=quarter_of(mid), year=int(mid[:4]), quarter=(int(mid[5:7]) - 1) // 3 + 1,
            start_date=s, nominal_end=e, end_date=obs,
            n_months=1, nominal_days=days_inclusive(s, e), observed_days=days_inclusive(s, obs),
            status="complete" if not trunc else "partial",
            truncated_by_window_end=trunc, in_main_analysis=True,
            days_vs_group_min=0,
            note="",
        ))

    # ---- 季
    qdays = []
    for i, qid in enumerate(quarter_ids(), start=1):
        s, e = quarter_bounds(qid)
        qdays.append(days_inclusive(s, e))
    qmin = min(qdays)
    for i, (qid, nd) in enumerate(zip(quarter_ids(), qdays), start=1):
        s, e = quarter_bounds(qid)
        obs, trunc = truncate(s, e)
        obs_days = days_inclusive(s, obs)
        status = "partial" if trunc else "complete"
        rows.append(dict(
            period_kind="quarter", period_id=qid, period_level=2, period_index=i,
            parent_id=str(int(qid[:4])), year=int(qid[:4]), quarter=int(qid[-1]),
            start_date=s, nominal_end=e, end_date=obs,
            n_months=3, nominal_days=nd, observed_days=obs_days,
            status=status, truncated_by_window_end=trunc,
            in_main_analysis=(status == "complete"),
            days_vs_group_min=nd - qmin,
            note=("仅观测到 2026-10（31 天）；名义 92 天" if trunc else ""),
        ))

    # ---- 年（口径 = 各年 1—10 月）
    ydays = [days_inclusive(*year_bounds_jan_oct(y)) for y in YEARS]
    ymin = min(ydays)
    for i, (y, yd) in enumerate(zip(YEARS, ydays), start=1):
        s, e = year_bounds_jan_oct(y)
        obs, trunc = truncate(s, e)
        rows.append(dict(
            period_kind="year", period_id=str(y), period_level=3, period_index=i,
            parent_id=None, year=y, quarter=0,
            start_date=s, nominal_end=e, end_date=obs,
            n_months=10, nominal_days=yd, observed_days=days_inclusive(s, obs),
            status="complete" if not trunc else "partial",
            truncated_by_window_end=trunc, in_main_analysis=True,
            days_vs_group_min=yd - ymin,
            note=ANNUAL_RULE,
        ))

    df = pd.DataFrame(rows)
    df["calendar_version"] = CALENDAR_VERSION
    df["generated_at"] = _utc_now()
    df["n_rows"] = len(df)
    return df


# ---------------------------------------------------------------- 断言（验收口径）
def assert_calendar(df: pd.DataFrame) -> dict:
    """返回自检结果字典；任何一项失败直接抛 AssertionError。"""
    checks: dict[str, object] = {}

    m = df[df.period_kind == "month"]
    checks["n_months"] = len(m)
    assert len(m) == 34, f"月数应为 34，实得 {len(m)}"
    checks["month_first_last"] = (m.period_id.iloc[0], m.period_id.iloc[-1])
    assert m.period_id.iloc[0] == "2024-01" and m.period_id.iloc[-1] == "2026-10"

    q = df[df.period_kind == "quarter"]
    checks["n_quarters"] = len(q)
    assert len(q) == 12, f"季度行应为 12（含 2026Q4 partial），实得 {len(q)}"
    full = q[q.status == "complete"]
    checks["n_full_quarters"] = len(full)
    assert len(full) == 11 and set(full.period_id) == set(QUARTERS_FULL)
    assert set(q[q.status == "partial"].period_id) == {"2026Q4"}

    y = df[df.period_kind == "year"]
    checks["n_years"] = len(y)
    assert len(y) == 3
    for _, r in y.iterrows():
        assert (r.start_date, r.end_date) == year_bounds_jan_oct(int(r.period_id)), "年度口径必须是 1—10 月"
    checks["year_days"] = {r.period_id: int(r.nominal_days) for _, r in y.iterrows()}
    assert max(y.nominal_days) - min(y.nominal_days) <= 1, "各年 1—10 月天数只允许闰年 1 天差"

    # 上下界：无任何日期越过窗口
    lo = min(df.start_date.min(), df.end_date.min())
    hi = max(df.nominal_end.max(), df.end_date.max())
    checks["min_date"] = str(lo)
    checks["max_observed_date"] = str(df.end_date.max())
    assert lo == WINDOW_START, f"左界应为 {WINDOW_START}，实得 {lo}"
    assert df.end_date.max() == WINDOW_END, f"可观测右界应为 {WINDOW_END}，实得 {df.end_date.max()}"
    # nominal_end 允许超出（2026Q4=2026-12-31），但必须被显式标记截尾
    beyond = df[df.nominal_end > WINDOW_END]
    assert set(beyond.period_id) <= {"2026Q4"}, f"越界周期只能是 2026Q4，实得 {set(beyond.period_id)}"
    assert beyond.truncated_by_window_end.all()

    # 月内：status 全 complete（2026-10 恰好是整月）
    assert (m.status == "complete").all()

    # 月度月份连续、无缺口
    assert [r.period_id for r in m.itertuples()] == MONTHS

    checks["ok"] = True
    return checks


def write_calendar(out_dir: Path | None = None) -> tuple[Path, dict]:
    out_dir = out_dir or PANEL_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    df = build_calendar()
    checks = assert_calendar(df)
    path = out_dir / "calendar.parquet"
    df.to_parquet(path, engine="pyarrow", index=False)
    return path, checks


def main(argv: list[str] | None = None) -> int:
    if os.name == "nt":
        os.environ.setdefault("PYTHONUTF8", "1")
    path, checks = write_calendar()
    print(f"[calendar] wrote {path}  rows={checks['n_months'] + checks['n_quarters'] + checks['n_years']}")
    print(json.dumps(checks, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
