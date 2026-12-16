"""cohort_windows.py — 随访窗口、月末/季末截尾、等长窗口校验。

规则（config/analysis_plan_v0.yaml time 段）：
- 项目时钟：认可日 D0 → 30/90/180/365 天互斥区间；随访 6/12/18/24 月
- 组织时钟：部署日 → 6/12 月；成熟队列 18/24 月
- 截尾：右端一律截到 2026-10-31（WINDOW_END）；首次观测记左截断
- 等长：月度=自然月，季度=3 个自然月，所有窗口按"自然月个数"取等长；
  被截尾的窗口必须显式标记并从等长比较中剔除，不允许静默缩短。

本模块只提供函数与校验，不单独落盘；窗口实例落在
outputs/staged/panel/{project_clock,org_function_period}.parquet。
"""
from __future__ import annotations

import datetime as _dt
from dataclasses import asdict, dataclass

import pandas as pd

from .calendar import (
    CALENDAR_VERSION, WINDOW_END, WINDOW_START, add_months, days_inclusive,
    last_day, truncate, window_end_for,
)

# F2 随访期限；F3 用 6/12，成熟队列加 18/24
FOLLOWUP_MONTHS = (6, 12, 18, 24)
ORG_CLOCK_MONTHS = (6, 12)
MATURE_COHORT_MONTHS = (18, 24)
# 项目时钟的互斥天区间（与 event_time.BINS 同源，此处仅用于窗口长度断言）
DAY_BINS = ((0, 30), (31, 90), (91, 180), (181, 365))


@dataclass(frozen=True)
class FollowupWindow:
    anchor: _dt.date | None
    months: int
    start: _dt.date | None
    nominal_end: _dt.date | None
    end: _dt.date | None
    nominal_days: int | None
    observed_days: int | None
    truncated: bool
    complete: bool
    start_alignment: str | None   # month_end | month_start | day_k
    anchor_kind: str = "project"

    def to_row(self) -> dict:
        d = asdict(self)
        for k in ("anchor", "start", "nominal_end", "end"):
            d[k] = None if d[k] is None else str(d[k])
        return d


def start_alignment(d: _dt.date | None) -> str | None:
    """月末/月初/其它。等长窗口要求同组对齐方式一致（月末锚点保持月末）。"""
    if d is None:
        return None
    if d.day == 1:
        return "month_start"
    if d.day == last_day(d.year, d.month).day:
        return "month_end"
    return f"day_{d.day}"


def followup(anchor: _dt.date | None, months: int,
             anchor_kind: str = "project",
             window_end: _dt.date = WINDOW_END) -> FollowupWindow:
    """构造一个随访窗口；anchor 缺失 → 全 null（绝不填 0 / 绝不假设起点）。"""
    if anchor is None or months <= 0:
        return FollowupWindow(None, months, None, None, None, None, None,
                              False, False, None, anchor_kind)
    if anchor < WINDOW_START or anchor > window_end:
        # 锚点在研究窗口之外 → 不可观测（null，不是 0；也不谎报"被截尾"）
        return FollowupWindow(anchor, months, None, None, None, None, None,
                              False, False, None, anchor_kind)
    start = anchor
    nominal_end = window_end_for(anchor, months)
    end, truncated = truncate(start, nominal_end, window_end)
    nominal_days = days_inclusive(start, nominal_end)
    observed_days = days_inclusive(start, end)
    # 完整 = 名义窗口未被右截尾，且观测天数与名义天数一致
    complete = (not truncated) and observed_days == nominal_days
    return FollowupWindow(anchor, months, start, nominal_end, end,
                          nominal_days, observed_days, truncated, complete,
                          start_alignment(start), anchor_kind)


def followup_set(anchor: _dt.date | None, months_list=FOLLOWUP_MONTHS,
                 anchor_kind: str = "project") -> list[FollowupWindow]:
    return [followup(anchor, m, anchor_kind) for m in months_list]


def mature_cohort(months: int) -> bool:
    """18/24 月为成熟队列；6/12 月为常规队列（F3 需分别报告）。"""
    return months in MATURE_COHORT_MONTHS


def assert_equal_length(windows: list[FollowupWindow],
                        require_complete: bool = True,
                        tolerance_days: int = 3) -> dict:
    """同长窗口断言：同组 months 相同、对齐方式相同、未截尾、天数落在自然月合理带。

    tolerance_days 只允许日历自然差（28—31 天月长导致的 ±3 天），不允许人为缩短。
    """
    groups: dict[tuple[str, int, str], list[int]] = {}
    for w in windows:
        if w.start is None:
            continue
        key = (w.anchor_kind, w.months, w.start_alignment)
        groups.setdefault(key, []).append(w.observed_days)
    checks: dict[str, object] = {"n_windows": len(windows), "groups": {}}
    for (kind, months, align), days in groups.items():
        if require_complete:
            bad = [w for w in windows
                   if w.anchor_kind == kind and w.months == months
                   and w.start is not None and not w.complete]
            assert not bad, f"{kind}/{months}m 组存在截尾或不足月窗口，不得参与等长比较"
        lo, hi = 30 * months - tolerance_days, 31 * months + tolerance_days
        assert min(days) >= lo and max(days) <= hi, \
            f"{kind}/{months}m 窗口天数越界：{min(days)}—{max(days)}"
        checks["groups"][f"{kind}/{months}m/{align}"] = {
            "n": len(days), "min_days": min(days), "max_days": max(days),
        }
    checks["ok"] = True
    return checks


def truncation_report(windows: list[FollowupWindow]) -> dict:
    """截尾清单：下游必须在报告里写清哪些队列/期限被右截尾。"""
    truncated = [w for w in windows if w.truncated]
    infeasible = [w for w in windows if w.start is None]
    return {
        "n_windows": len(windows),
        "n_truncated": len(truncated),
        "n_unobservable": len(infeasible),
        "truncated_keys": [
            {"anchor": str(w.anchor), "months": w.months,
             "nominal_end": str(w.nominal_end), "end": str(w.end)}
            for w in truncated if w.anchor is not None
        ],
        "window_end": str(WINDOW_END),
    }


def project_clock_table(projects: pd.DataFrame,
                        id_col: str = "project_id",
                        recognize_col: str = "recognized_date",
                        deploy_col: str = "deployed_date") -> pd.DataFrame:
    """项目×时钟：认定日 D0 与部署日各自一套 6/12/18/24 月窗口 + 4 个天区间终点。

    projects 缺日期时一律 null（unknown 不填零；不拿"今天"兜底）。
    """
    rows: list[dict] = []
    for _, p in projects.iterrows():
        base = {
            "project_id": p[id_col],
            "project_name": p.get("project_name"),
            "recognized_date": p.get(recognize_col) or None,
            "deployed_date": p.get(deploy_col) or None,
        }
        rec = base["recognized_date"]
        dep = base["deployed_date"]
        out = dict(base)
        out["recognized_in_window"] = bool(rec is not None and WINDOW_START <= rec <= WINDOW_END)
        out["deployed_in_window"] = bool(dep is not None and WINDOW_START <= dep <= WINDOW_END)
        out["observed_days_from_recognize"] = (
            days_inclusive(rec, WINDOW_END) if out["recognized_in_window"] else None)
        out["observed_days_from_deploy"] = (
            days_inclusive(dep, WINDOW_END) if out["deployed_in_window"] else None)

        for kind, anchor in (("project_recognized", rec), ("project_deployed", dep)):
            for m in FOLLOWUP_MONTHS:
                w = followup(anchor, m, kind)
                out[f"{kind}_m{m}_start"] = w.start
                out[f"{kind}_m{m}_end"] = w.end
                out[f"{kind}_m{m}_nominal_end"] = w.nominal_end
                out[f"{kind}_m{m}_months_observed"] = (
                    None if w.start is None else
                    (m if w.complete else max(0, (w.end.year - w.start.year) * 12
                                              + (w.end.month - w.start.month))))
                out[f"{kind}_m{m}_days_observed"] = w.observed_days
                out[f"{kind}_m{m}_truncated"] = w.truncated
                out[f"{kind}_m{m}_estimable"] = w.complete
            # 天区间终点（用于 F1/F2 事件落位，起点即锚点）
            for lo, hi in DAY_BINS:
                out[f"{kind}_d{lo}_{hi}_nominal_end"] = (
                    None if anchor is None else anchor + _dt.timedelta(days=hi))
                out[f"{kind}_d{lo}_{hi}_end"] = (
                    None if anchor is None else
                    truncate(anchor + _dt.timedelta(days=lo),
                             anchor + _dt.timedelta(days=hi))[0])
                out[f"{kind}_d{lo}_{hi}_truncated"] = (
                    None if anchor is None or anchor > WINDOW_END else
                    truncate(anchor + _dt.timedelta(days=lo),
                             anchor + _dt.timedelta(days=hi))[1])
        rows.append(out)

    df = pd.DataFrame(rows)
    df["anchor_date_source"] = "projects registry（不得用运行日兜底）"
    df["calendar_version"] = CALENDAR_VERSION
    df["generated_at"] = _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    df["n_rows"] = len(df)
    return df
