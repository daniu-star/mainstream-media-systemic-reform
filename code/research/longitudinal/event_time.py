"""event_time.py — 事件时间：相对锚点天数 → 互斥区间落位。

口径（analysis_plan_v0.yaml time.project_clock）：
- 项目时钟：认可日 D0；组织时钟：部署日
- 互斥区间：0—30 / 31—90 / 91—180 / 181—365 天（含端点、不重叠、无缝隙）
- >365 天：不算"主区间"，单独标记 beyond_365（仍可作敏感性）
- 事件早于锚点（rel_days < 0）：不算任何区间，标记 pre_anchor
- 日期缺失 → bin 一律 null（unknown 不填零、不猜测）

event_time.parquet 是"区间定义 + 落位规则"的参考表（P0 阶段尚无抽取事件，
F1/F2/F4 抽取完成后再按本表 join，不得各自另立区间）。
"""
from __future__ import annotations

import datetime as _dt
import os
import sys
from pathlib import Path

import pandas as pd

from .calendar import CALENDAR_VERSION, PANEL_DIR, WINDOW_END

# (day_start, day_end, bin_id) —— 闭区间、相邻区间差 1，故互斥且完备覆盖 0..365
BINS = (
    (0, 30, "0-30d"),
    (31, 90, "31-90d"),
    (91, 180, "91-180d"),
    (181, 365, "181-365d"),
)
BIN_MONTH_HINT = {0: "约 1 月", 31: "约 1—3 月", 91: "约 3—6 月", 181: "约 6—12 月"}

# 时钟类型：谁作锚点
CLOCK_TYPES = (
    ("project_recognized", "项目认可日（D0）"),
    ("project_deployed", "项目部署日"),
    ("org_deployed", "组织部署日（改革主体）"),
    ("media_first_doc", "媒体首篇观测日（左截断口径）"),
)

FOLLOWUP_MONTHS = (6, 12, 18, 24)


def relative_days(anchor: _dt.date | None, event: _dt.date | None) -> int | None:
    """相对天数；任一缺失 → None（绝不返回 0 冒充"当天"）。"""
    if anchor is None or event is None:
        return None
    return (event - anchor).days


def assign_bin(rel_days: int | None) -> tuple[str | None, str]:
    """返回 (bin_id|None, reason)。reason ∈ ok / missing / pre_anchor / beyond_365。"""
    if rel_days is None:
        return None, "missing"
    if rel_days < 0:
        return None, "pre_anchor"
    for lo, hi, bid in BINS:
        if lo <= rel_days <= hi:
            return bid, "ok"
    return None, "beyond_365"


def bin_day_range(bin_id: str) -> tuple[int, int] | None:
    for lo, hi, bid in BINS:
        if bid == bin_id:
            return lo, hi
    return None


def assign_event(anchor: _dt.date | None, event: _dt.date | None) -> dict:
    rd = relative_days(anchor, event)
    bid, reason = assign_bin(rd)
    return {"rel_days": rd, "bin_id": bid, "bin_reason": reason,
            "bin_day_start": None if bid is None else bin_day_range(bid)[0],
            "bin_day_end": None if bid is None else bin_day_range(bid)[1]}


def _day_bin_rows() -> list[dict]:
    rows = []
    for clock, label in CLOCK_TYPES:
        for i, (lo, hi, bid) in enumerate(BINS, start=1):
            rows.append(dict(
                period_kind="day_bin", clock_type=clock, clock_label=label,
                period_id=f"{clock}:{bid}", bin_id=bid, bin_index=i,
                day_start=lo, day_end=hi, month_start=None, month_end=None,
                label=f"{lo}—{hi} 天", is_main_bin=True,
                is_mutually_exclusive=True, note=BIN_MONTH_HINT[lo],
            ))
        # 边界外但可记录的两种状态（不进主分析）
        rows.append(dict(
            period_kind="day_bin", clock_type=clock, clock_label=label,
            period_id=f"{clock}:pre_anchor", bin_id="pre_anchor", bin_index=0,
            day_start=None, day_end=-1, month_start=None, month_end=None,
            label="锚点之前", is_main_bin=False, is_mutually_exclusive=True,
            note="事件早于锚点，逐出主区间",
        ))
        rows.append(dict(
            period_kind="day_bin", clock_type=clock, clock_label=label,
            period_id=f"{clock}:beyond_365", bin_id="beyond_365", bin_index=5,
            day_start=366, day_end=None, month_start=None, month_end=None,
            label=">365 天", is_main_bin=False, is_mutually_exclusive=True,
            note="超出随访主区间，仅作敏感性",
        ))
        rows.append(dict(
            period_kind="day_bin", clock_type=clock, clock_label=label,
            period_id=f"{clock}:missing", bin_id="missing", bin_index=-1,
            day_start=None, day_end=None, month_start=None, month_end=None,
            label="日期缺失/不可观测", is_main_bin=False, is_mutually_exclusive=True,
            note="null，不是 0",
        ))
    return rows


def _month_window_rows() -> list[dict]:
    rows = []
    for clock in ("project_recognized", "project_deployed", "org_deployed"):
        for i, m in enumerate(FOLLOWUP_MONTHS, start=1):
            rows.append(dict(
                period_kind="month_window", clock_type=clock, clock_label=dict(CLOCK_TYPES)[clock],
                period_id=f"{clock}:m{m}", bin_id=f"{m}m", bin_index=i,
                day_start=None, day_end=None,
                month_start=0, month_end=m,
                label=f"{m} 个月随访窗口",
                is_main_bin=(m in (6, 12)), is_mutually_exclusive=False,
                note="18/24 月属成熟队列，需更长观测" if m in (18, 24) else "",
            ))
    return rows


def build_event_time_table() -> pd.DataFrame:
    df = pd.DataFrame(_day_bin_rows() + _month_window_rows())
    df["window_end"] = str(WINDOW_END)
    df["calendar_version"] = CALENDAR_VERSION
    df["generated_at"] = _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    df["n_rows"] = len(df)
    return df


def assert_bins(df: pd.DataFrame) -> dict:
    """互斥 + 完备：0..365 每天恰好落一个主区间；边界 0/30/31/90/91/180/181/365 正确。"""
    main = df[(df.period_kind == "day_bin") & (df.is_main_bin)]
    checks = {"n_main_bins_per_clock": {}, "ok": True}
    for clock, g in main.groupby("clock_type"):
        assert len(g) == 4, f"{clock} 主区间应为 4 个"
        checks["n_main_bins_per_clock"][clock] = len(g)
        for d in range(0, 366):
            hits = [r.bin_id for r in g.itertuples() if r.day_start <= d <= r.day_end]
            assert len(hits) == 1, f"rel_days={d} 落 {len(hits)} 个区间（必须恰好 1 个）"
        assert g.day_start.min() == 0 and g.day_end.max() == 365
    # 边界取值
    edges = {d: assign_bin(d)[0] for d in (-1, 0, 30, 31, 90, 91, 180, 181, 365, 366)}
    checks["edges"] = {str(k): v for k, v in edges.items()}
    assert edges[-1] is None and edges[0] == "0-30d" and edges[30] == "0-30d"
    assert edges[31] == "31-90d" and edges[90] == "31-90d"
    assert edges[91] == "91-180d" and edges[180] == "91-180d"
    assert edges[181] == "181-365d" and edges[365] == "181-365d"
    assert edges[366] is None
    assert assign_bin(None) == (None, "missing")
    return checks


def write_event_time(out_dir: Path | None = None) -> tuple[Path, dict]:
    out_dir = out_dir or PANEL_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    df = build_event_time_table()
    checks = assert_bins(df)
    path = out_dir / "event_time.parquet"
    df.to_parquet(path, engine="pyarrow", index=False)
    return path, checks


def main(argv: list[str] | None = None) -> int:
    if os.name == "nt":
        os.environ.setdefault("PYTHONUTF8", "1")
    path, checks = write_event_time()
    print(f"[event_time] wrote {path}  rows={checks['n_main_bins_per_clock']}")
    print(f"[event_time] edges={checks['edges']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
