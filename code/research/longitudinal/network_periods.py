"""network_periods.py — 网络快照的期定义（F4 只读本表，不得另建期）。

口径（analysis_plan_v0.yaml findings.F4 snapshots）：
- 11 个完整季度快照：2024Q1—2026Q3（每季末状态作为快照）
- 6 月等长窗口：自然 6 个月为一段（2024H1/2024H2/2025H1/2025H2/2026H1 共 5 段完整），
  另给一段"尾窗"2026-05-01—2026-10-31（同样 6 个月、等长，用于覆盖窗口末端）
- 2026Q4 只有 10 月 → status=partial，不允许当快照，只允许"截至窗口末的观察"
- 2026H2（7—12 月）被右截到 10 月 → 4/6 月，truncated，逐出等长比较

快照表只定义"期"，不含任何网络指标；边由 F4 自己算。
"""
from __future__ import annotations

import datetime as _dt
import os
import sys
from pathlib import Path

import pandas as pd

from .calendar import (
    CALENDAR_VERSION, PANEL_DIR, WINDOW_END, days_inclusive, last_day,
    quarter_bounds, quarter_ids, truncate,
)

# 6 月等长窗口：按自然半年切分 + 末端尾窗（覆盖 2026-05..2026-10）
HALF_YEAR_WINDOWS = (
    ("2024H1", "2024-01-01", "2024-06-30", "calendar_half"),
    ("2024H2", "2024-07-01", "2024-12-31", "calendar_half"),
    ("2025H1", "2025-01-01", "2025-06-30", "calendar_half"),
    ("2025H2", "2025-07-01", "2025-12-31", "calendar_half"),
    ("2026H1", "2026-01-01", "2026-06-30", "calendar_half"),
    ("2026H2", "2026-07-01", "2026-12-31", "calendar_half"),
    ("T2026-05_10", "2026-05-01", "2026-10-31", "tail_6m"),
)


def _row(period_kind: str, period_id: str, start: _dt.date, nominal_end: _dt.date,
         family: str, snapshot_index: int | None, note: str = "") -> dict:
    end, truncated = truncate(start, nominal_end)
    n_months = (nominal_end.year - start.year) * 12 + (nominal_end.month - start.month) + 1
    observed_months = (end.year - start.year) * 12 + (end.month - start.month) + 1
    nominal_days = days_inclusive(start, nominal_end)
    observed_days = days_inclusive(start, end)
    complete = (not truncated) and observed_days == nominal_days
    return dict(
        period_kind=period_kind, period_id=period_id, period_family=family,
        snapshot_index=snapshot_index,
        start_date=start, nominal_end=nominal_end, end_date=end,
        n_months=n_months, observed_months=observed_months,
        nominal_days=nominal_days, observed_days=observed_days,
        status="complete" if complete else "partial",
        truncated=truncated,
        # 只有完整等长窗口才可作快照；截尾窗口只能作"截至窗口末观察"
        is_equal_length=complete,
        is_snapshot=complete and snapshot_index is not None and period_kind == "quarter",
        note=note,
    )


def build_network_periods() -> pd.DataFrame:
    rows: list[dict] = []

    # 季度：11 个完整季为快照；2026Q4 为 partial（非快照）
    for i, qid in enumerate(quarter_ids(), start=1):
        s, e = quarter_bounds(qid)
        note = ("仅观测 2026-10，不足季；不得作季度快照" if qid == "2026Q4" else "")
        rows.append(_row("quarter", qid, s, e, "calendar_quarter",
                         i if qid in quarter_ids()[:11] else None, note))

    # 6 月等长窗口
    for i, (pid, s, e, fam) in enumerate(HALF_YEAR_WINDOWS, start=1):
        note = ""
        if pid == "2026H2":
            note = "7—12 月名义 6 个月，被窗口右截为 7—10 月（4/6），非等长"
        elif fam == "tail_6m":
            note = "尾窗：等长 6 个月，用于覆盖窗口末端（与 2026H1 部分重叠，不得同时作独立快照）"
        # 6 月窗口也可作快照（is_snapshot 允许），索引接在季度之后
        rows.append(_row("half_year", pid, _dt.date.fromisoformat(s),
                         _dt.date.fromisoformat(e), fam, 11 + i, note))

    df = pd.DataFrame(rows)
    # 快照只留完整且等长的期（季度 11 + 半年度 6 = 17）
    df["is_snapshot"] = df["is_snapshot"] | (
        (df.period_kind == "half_year") & df.is_equal_length & df.snapshot_index.notna())
    df["n_period_family"] = df.groupby("period_family")["period_id"].transform("count")
    df["calendar_version"] = CALENDAR_VERSION
    df["generated_at"] = _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    df["n_rows"] = len(df)
    return df


def assert_network_periods(df: pd.DataFrame) -> dict:
    checks: dict[str, object] = {}
    q = df[df.period_kind == "quarter"]
    checks["n_quarters"] = len(q)
    assert len(q) == 12
    qs = q[q.is_snapshot]
    checks["n_quarter_snapshots"] = len(qs)
    assert len(qs) == 11, f"季度快照应为 11，实得 {len(qs)}"
    assert set(qs.period_id) == set(quarter_ids()[:11])
    assert (qs.status == "complete").all()
    assert (~q[q.period_id == "2026Q4"].is_snapshot).all(), "2026Q4 不得作快照"

    h = df[df.period_kind == "half_year"]
    checks["n_half_years"] = len(h)
    eq = h[h.is_equal_length]
    checks["n_equal_6m_windows"] = len(eq)
    assert len(eq) == 6, f"等长 6 月窗口应为 6（5 个自然半年 + 1 个尾窗），实得 {len(eq)}"
    assert (eq.n_months == 6).all()
    assert (eq.observed_days == eq.nominal_days).all()
    assert (eq.observed_days.max() - eq.observed_days.min()) <= 3, \
        "6 月窗口天数差只允许日历自然差（28/29/30/31 天月长导致 181—184）"

    tail = h[~h.is_equal_length]
    checks["truncated_6m"] = list(tail.period_id)
    assert set(tail.period_id) == {"2026H2"}
    assert tail.truncated.all() and (tail.observed_months < 6).all()

    checks["n_snapshots_total"] = int(df.is_snapshot.sum())
    assert df.end_date.max() <= WINDOW_END, "任何期终点不得越过 2026-10-31"
    assert df.start_date.min() >= _dt.date(2024, 1, 1)
    checks["ok"] = True
    return checks


def period_lookup(d: _dt.date) -> dict:
    """日期 → 所属季度/半年/月（下游按事件日期归期，统一走这里）。"""
    if not (_dt.date(2024, 1, 1) <= d <= WINDOW_END):
        return {"date": str(d), "in_window": False,
                "quarter_id": None, "half_year_id": None, "month_id": None}
    qid = f"{d.year}Q{(d.month - 1) // 3 + 1}"
    hy = f"{d.year}H{1 if d.month <= 6 else 2}"
    return {"date": str(d), "in_window": True, "quarter_id": qid,
            "half_year_id": hy, "month_id": f"{d.year}-{d.month:02d}"}


def write_network_periods(out_dir: Path | None = None) -> tuple[Path, dict]:
    out_dir = out_dir or PANEL_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    df = build_network_periods()
    checks = assert_network_periods(df)
    path = out_dir / "network_period.parquet"
    df.to_parquet(path, engine="pyarrow", index=False)
    return path, checks


def main(argv: list[str] | None = None) -> int:
    if os.name == "nt":
        os.environ.setdefault("PYTHONUTF8", "1")
    path, checks = write_network_periods()
    print(f"[network_period] wrote {path} rows={checks['n_quarters'] + checks['n_half_years']}")
    print(f"[network_period] quarter_snapshots={checks['n_quarter_snapshots']} "
          f"equal_6m={checks['n_equal_6m_windows']} total_snapshots={checks['n_snapshots_total']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
