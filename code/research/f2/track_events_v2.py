# -*- coding: utf-8 -*-
"""F2 v2 复算：按统一事实账本重算「可报项」（task-22 第 3 项）。

**只报构成、分布、分母与覆盖，不写 hazard、不写扩散率。**
依据 gate_G1 C4：F2 定级 descriptive、main_outcome = null、禁 hazard；
      CE-F2-1/CE-F2-4：不得以 199 家媒体或 60×199 作分母；unknown 不得当 0；
      C6：F2 按 fact_key 去重（一行一事实），事件行仅用于审计。

输出：
    outputs/F2/events_v2_summary.json
    outputs/F2/events_by_month.csv
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date, datetime, timezone
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # 正式研究/code
import ledger_schema as S  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
STAGED = ROOT / "outputs" / "staged"
VAL = ROOT / "outputs" / "validate"
F2 = ROOT / "outputs" / "F2"

D0 = date(2024, 9, 2)          # F2 观察起点
PRE_START = date(2024, 3, 2)   # pre_window 起点
FOLLOWUP_END = S.END_OF_OBSERVATION
FORBIDDEN = ("hazard", "hazard_ratio", "diffusion", "diffusion_rate",
             "conversion_rate", "survival", "adoption_rate")
LADDER = ("awareness", "learning", "intent", "signed", "deployed", "operating")


# ---------------------------------------------------------------- 输入
def _num(facts, col):
    """取数值列；列缺失/空表时返回全 NaN Series（避免 pd.to_numeric(None) 返回标量导致 .fillna 崩）。"""
    if col not in facts.columns:
        return pd.Series([float("nan")] * len(facts), index=facts.index, dtype="float64")
    return pd.to_numeric(facts[col], errors="coerce")


def _has_resolved_external(facts) -> pd.Series:
    return _num(facts, "n_receiver_resolved_external").fillna(0) > 0


def _has_adoption_type(facts) -> pd.Series:
    if "event_types" not in facts.columns:
        return pd.Series([False] * len(facts), index=facts.index)
    return facts["event_types"].map(lambda ts: bool(set(_lst(ts)) & {"deployed", "operating"}))


def _lst(v) -> list:
    """parquet 的 list 列读回可能是 ndarray；`x or []` 会因真值歧义报错，统一走这里。"""
    if v is None:
        return []
    if isinstance(v, float) and pd.isna(v):
        return []
    return list(v)


def _read(path: Path) -> pd.DataFrame:
    return pd.read_parquet(path) if Path(path).exists() else pd.DataFrame()


def months_between(start: date, end: date) -> list[str]:
    out, y, m = [], start.year, start.month
    while (y, m) <= (end.year, end.month):
        out.append(f"{y:04d}-{m:02d}")
        m += 1
        if m > 12:
            y, m = y + 1, 1
    return out


def _explode_unique(df: pd.DataFrame, col: str) -> list[str]:
    if not len(df) or col not in df:
        return []
    vals = []
    for x in df[col]:
        if isinstance(x, (list, tuple)):
            vals.extend([str(v) for v in x if v is not None])
        elif x is not None and not (isinstance(x, float) and pd.isna(x)):
            vals.append(str(x))
    return vals



def _pair_months_from_first_event(pair_rows: list[dict], pairs: set, months: list[str]) -> int:
    """敏感性口径：pair-month 从该 pair 首个事件月份开始计（无日期事件视为 D0）。"""
    starts: dict = {}
    for r in pair_rows:
        key = (r["project_id"], r["media_id"])
        if key not in pairs:
            continue
        starts[key] = S.to_date(r.get("first_event_date"))
    total = 0
    for _key, d in starts.items():
        start = D0 if d is None else max(D0, d)
        month0 = f"{start.year:04d}-{start.month:02d}"
        total += sum(1 for mo in months if mo >= month0)
    return total


# ---------------------------------------------------------------- 核心
def _conclusion(composition: dict, denominator: dict, ladder: dict,
                gaps: dict, n_rows: int) -> dict:
    """把"能不能报 F2"写成一句可引用的话，避免下游只看 main_outcome=null 自行揣测原因。"""
    n_adopt = int(composition.get("n_facts_named_external_adoption") or 0)
    n_pairs = int(denominator.get("n_pairs_event_derived_all") or 0)
    n_adopt_pairs = int(denominator.get("n_pairs_with_adoption_event") or 0)
    shards = list(gaps.get("events_shards_found") or [])
    complete = len(shards) == 6
    head = "全 6 shard 口径" if complete else f"部分口径（仅 shard {shards}）"
    if n_adopt == 0 and n_adopt_pairs == 0:
        statement = (
            f"{head}（{n_rows} 条事件）下仍无具名外部机构的 deployed|operating 事实："
            f"n_facts_named_external_adoption=0、n_pairs_with_adoption_event=0；"
            f"可建 {n_pairs} 个 project×外部媒体 pair，但全部止步于 signed 级，"
            f"故 main_outcome 只能为 null（signed 单独不计采用）。"
        )
    else:
        statement = (
            f"{head}（{n_rows} 条事件）下具名外部机构的 deployed|operating 事实 = {n_adopt}，"
            f"涉及 {n_adopt_pairs}/{n_pairs} 个 pair；可报首次采用构成，"
            f"但 receiver 为近似映射的 pair 仍需人工复核后方可进入主口径。"
        )
    return {
        "main_outcome": ladder.get("main_outcome"),
        "n_facts_named_external_adoption": n_adopt,
        "n_pairs_with_adoption_event": n_adopt_pairs,
        "n_pairs": n_pairs,
        "is_full_panel": bool(complete),
        "shards_found": shards,
        "statement": statement,
        "next_step": ("F2 仅能作描述性报告：当前具名外部采用事实远低于 min_acceptance（N≥30 且 ≥5 项目），"
                      "不具备估 hazard / 扩散率的样本条件；不得用 199 家或 60×199 当分母。"),
    }


def build(staged_dir: Path = STAGED, f2_dir: Path = F2, validate_dir: Path = VAL) -> dict:
    staged_dir, f2_dir, validate_dir = Path(staged_dir), Path(f2_dir), Path(validate_dir)
    f2_dir.mkdir(parents=True, exist_ok=True)

    events = _read(staged_dir / "events.parquet")
    facts = _read(staged_dir / "fact_ledger.parquet")
    doc_level = _read(staged_dir / "doc_level.parquet")
    media_map = _read(staged_dir / "panel" / "media_map.parquet")
    pub_month = _read(staged_dir / "panel" / "publisher_month.parquet")
    projects = _read(staged_dir / "projects.parquet")

    ev = events[events["excluded_reason"].fillna("") == ""] if len(events) else events
    n_rows_all = int(len(events))
    n_rows = int(len(ev))
    n_facts = int(len(facts))

    # ---- 1. 事件构成（行级 + 事实级）
    composition = {
        "rows_by_event_type": ev["event_type"].value_counts().to_dict() if n_rows else {},
        "facts_by_event_type_primary": facts["event_type_primary"].value_counts().to_dict() if n_facts else {},
        "rows_by_subject_role": ev["subject_role"].value_counts(dropna=False).to_dict() if n_rows else {},
        "rows_by_receiver_granularity": ev["receiver_granularity"].value_counts(dropna=False).to_dict() if n_rows else {},
        "rows_by_reception_class": ev["reception_class"].value_counts().to_dict() if n_rows else {},
        "facts_by_subject_role": pd.Series(_explode_unique(facts, "subject_roles")).value_counts().to_dict() if n_facts else {},
        "facts_by_receiver_granularity": pd.Series(_explode_unique(facts, "receiver_granularities")).value_counts().to_dict() if n_facts else {},
        "n_facts_with_adoption": int(facts["has_adoption"].fillna(False).astype(bool).sum()) if n_facts else 0,
        # 「具名外部采用」必须同时满足：接收方解析到 media_map 外部媒体 + 事件是采用类（deployed/operating）。
        # 旧口径只按 reception_class=named 计，会把「接收方是申报方集团」的行误算成外部采用（P35-466529-E2 即此类）。
        "n_facts_named_external_adoption": int((_has_resolved_external(facts) & _has_adoption_type(facts)).sum()) if n_facts else 0,
        "n_facts_named_external_adoption_by_name_only": int((_num(facts, "n_named_external_adoption_evidence").fillna(0) > 0).sum()) if n_facts else 0,
        "n_rows_named_external_adoption": int(((ev["reception_class"] == "named") & (ev["subject_role"] == "adopter")).sum()) if n_rows else 0,
        "n_rows_named_external_adoption_resolved": int(
            ((ev.get("receiver_pair_class", pd.Series(dtype=object)) == "external")
             & (ev["event_type"].isin(["deployed", "operating"]))).sum()) if n_rows else 0,
        "n_rows_self_reception": int((ev["reception_class"] == "self").sum()) if n_rows else 0,
        "n_rows_collective_reception": int((ev["reception_class"] == "collective").sum()) if n_rows else 0,
        "n_rows_publicity": int((ev["event_type"] == "publicity").sum()) if n_rows else 0,
        "n_rows_external_resolved": int((ev.get("receiver_pair_class", pd.Series(dtype=object)) == "external").sum()) if n_rows else 0,
        "n_rows_self": int((ev.get("receiver_pair_class", pd.Series(dtype=object)) == "self").sum()) if n_rows else 0,
        "n_rows_same_group": int((ev.get("receiver_pair_class", pd.Series(dtype=object)) == "same_group").sum()) if n_rows else 0,
        "n_rows_unresolved_receiver": int((ev.get("receiver_pair_class", pd.Series(dtype=object)) == "unresolved").sum()) if n_rows else 0,
        "n_facts_with_external_resolved_receiver": int(_has_resolved_external(facts).sum()) if n_facts else 0,
        "n_facts_adoption_with_external_receiver": int((_has_resolved_external(facts) & _has_adoption_type(facts)).sum()) if n_facts else 0,
        "receiver_mapping_source": "code/resolve_receivers.py（aorg→media_map，人工逐条判定；unmapped 单列不填 0）",
        "note": "publicity 只是'被告知'，不并入 adopted；self/same_group/collective 不建跨机构 pair（CE-F2-4 / R12）",
    }

    # ---- 2. 按月分布（事实级；无日期的单列，不当 0）
    facts_dated = facts.copy()
    facts_dated["d_key"] = facts_dated.get("first_event_date", pd.Series(dtype=object)).map(S.to_date) if n_facts else pd.Series(dtype=object)
    facts_dated["month_key"] = facts_dated["d_key"].map(lambda d: f"{d.year:04d}-{d.month:02d}" if d else None) if n_facts else None
    undated = int(facts_dated["month_key"].isna().sum()) if n_facts else 0
    by_month = (facts_dated["month_key"].dropna().value_counts().sort_index().to_dict() if n_facts else {})
    adoption_facts = facts_dated[facts_dated["has_adoption"].fillna(False).astype(bool)] if n_facts else facts_dated
    by_month_adoption = adoption_facts["month_key"].dropna().value_counts().sort_index().to_dict() if len(adoption_facts) else {}

    # ---- 3. pair-month 分母（事件派生 pair；只认可观测月份；unobservable 单列，不记 0）
    # pair 定义：project × 已解析的外部媒体（任一事件类型建立关系即进入观察集）；
    # self / same_group 不建 pair（CE-F2-4）；collective / unknown / 未映射不建 pair（R12），单列计数。
    pair_rows: list[dict] = []
    if n_rows and "receiver_pair_class" in ev.columns:
        ext = ev[ev["receiver_pair_class"] == "external"].copy()
        for (pid, mid), g in ext.groupby(["project_id", "receiver_media_id_resolved"], dropna=False):
            if not isinstance(mid, str):
                continue
            dates = [d for d in g["event_date"].map(S.to_date).tolist() if d]
            pair_rows.append({
                "project_id": str(pid),
                "media_id": str(mid),
                "n_events": int(len(g)),
                "event_types": sorted({str(x) for x in g["event_type"].dropna().tolist()}),
                "has_adoption": bool(g["event_type"].isin(["deployed", "operating"]).any()),
                "has_signed": bool((g["event_type"] == "signed").any()),
                "has_learning": bool((g["event_type"] == "learning").any()),
                "first_event_date": min(dates).isoformat() if dates else None,
                "receiver_names": sorted({str(x) for x in g["receiver_org_name"].dropna().tolist()}),
                "needs_review_approximation": bool(
                    g.get("receiver_match_needs_review", pd.Series(False, index=g.index))
                    .fillna(False).astype(bool).any()),
            })

    # 只把 traceable 项目计入主分母（observability 高/中）；其余单列，不静默丢弃
    obs_by_pid = {}
    if len(projects) and "observability" in projects:
        obs_by_pid = dict(zip(projects["project_id"].astype(str), projects["observability"]))
    pairs_all = {(r["project_id"], r["media_id"]) for r in pair_rows}
    pairs = {(pid, mid) for (pid, mid) in pairs_all if obs_by_pid.get(pid) in ("高", "中")}
    n_pairs_nontraceable = len(pairs_all) - len(pairs)

    months = months_between(D0, FOLLOWUP_END)
    pm_index = {}
    if len(pub_month):
        pm_index = {(str(r.media_id), str(r.month_id)): (r.has_doc, r.coverage_flag)
                    for r in pub_month.itertuples(index=False)}

    n_obs_doc = n_obs_nodoc = n_unobs = n_no_row = 0
    for project, mid in sorted(pairs):
        for mo in months:
            if (mid, mo) not in pm_index:
                n_no_row += 1
                continue
            has_doc, flag = pm_index[(mid, mo)]
            if flag == "out_of_library":
                n_unobs += 1
            elif has_doc is True:
                n_obs_doc += 1
            elif has_doc is False:
                n_obs_nodoc += 1
            else:
                n_unobs += 1
    n_pm_total = len(pairs) * len(months)

    def _count_class(name: str) -> int:
        if not n_rows or "receiver_pair_class" not in ev.columns:
            return 0
        return int((ev["receiver_pair_class"] == name).sum())

    denominator = {
        "pair_definition": "project × 已解析外部媒体（self/same_group/collective/未映射均不建 pair）",
        "n_pairs_event_derived_all": len(pairs_all),
        "n_pairs_event_derived_traceable": len(pairs),
        "n_pairs_excluded_nontraceable_project": n_pairs_nontraceable,
        "n_pairs_with_adoption_event": sum(1 for r in pair_rows if r["has_adoption"] and obs_by_pid.get(r["project_id"]) in ("高", "中")),
        "n_pairs_signed_only": sum(1 for r in pair_rows if r["has_signed"] and not r["has_adoption"]),
        "n_months": len(months),
        "month_range": [months[0], months[-1]] if months else [],
        "n_pair_months": n_pm_total,
        "n_pair_months_observable_with_doc": n_obs_doc,
        "n_pair_months_observable_no_doc": n_obs_nodoc,
        "n_pair_months_unobservable_out_of_library": n_unobs,
        "n_pair_months_missing_calendar_row": n_no_row,
        "observable_share": round((n_obs_doc + n_obs_nodoc) / n_pm_total, 4) if n_pm_total else None,
        "receiver_resolution": {
            "n_rows_external": _count_class("external"),
            "n_rows_self_excluded": _count_class("self"),
            "n_rows_same_group_excluded": _count_class("same_group"),
            "n_rows_unresolved_excluded": _count_class("unresolved"),
            "n_rows_no_name_excluded": int((ev["receiver_org_name"].fillna("").astype(str).str.strip() == "").sum()) if n_rows else 0,
            "n_external_media_distinct": len({mid for _, mid in pairs_all}),
            "note": "unmapped / 无名 / collective 全部单列，不填入分母；不为对不上 media_map 的机构造代理",
        },
        "n_pair_months_if_risk_starts_at_first_event": _pair_months_from_first_event(pair_rows, pairs, months),
        "risk_start_rule": "主口径：pair 自 D0 起算（事件只用于识别关系，不改变风险起点）；"
                           "敏感性口径：pair 自首个事件月份起算（仅参考，不作主分母）",
        "pair_detail": sorted(pair_rows, key=lambda r: (r["project_id"], r["media_id"])),
        "policy": "分母只取事件派生 pair 的可观测 pair-month；out_of_library / 缺日历行单列，绝不填 0；"
                  "不以 199 家媒体或 60×199 为分母（CE-F2-1）；self/same_group 不进风险集（CE-F2-4）",
        "pre_window": [PRE_START.isoformat(), "2024-09-01"],
        "followup_end": FOLLOWUP_END.isoformat(),
    }

    # ---- 4. 阶梯（signed 只算签约，不算采用；同项目同机构取首次）
    first_by_rung: dict[str, int] = {}
    fact_types = [set(_lst(t)) for t in facts["event_types"]] if n_facts else []
    for rung, tset in (("publicity", {"publicity"}), ("learning", {"learning"}),
                       ("intent", {"intent"}), ("signed", {"signed"}),
                       ("deployed", {"deployed"}), ("operating", {"operating"}),
                       ("onward_supply", {"onward_supply"}),
                       ("product_launch", {"product_launch"}),
                       ("institutional_establishment", {"institutional_establishment"})):
        first_by_rung[rung] = sum(1 for ts in fact_types if ts & tset)
    signed_only = sum(1 for ts in fact_types if "signed" in ts and not (ts & {"deployed", "operating"}))
    adopted = sum(1 for ts in fact_types if ts & {"deployed", "operating"})
    ladder = {
        "rung_counts": first_by_rung,
        "n_facts_adopted_deployed_or_operating": adopted,
        "n_facts_signed_only": signed_only,
        "main_outcome": None,
        "note": "main_outcome 置 null：具名外部接收机构的 deployed/operating 事实不足（见 n_facts_named_external_adoption），"
                "不足以定义'首次采用'事件；signed 单独不计入采用",
    }

    # ---- 5. 项目层覆盖（traceable = projects.observability 高/中）
    project_rows = []
    if n_facts:
        for pid, g in facts.groupby("project_id"):
            project_rows.append({
                "project_id": str(pid),
                "n_facts": int(len(g)),
                "n_docs": int(g["n_docs"].fillna(0).sum()),
                "event_types": sorted({t for ts in g["event_types"] for t in _lst(ts)}),
                "has_named_external_adoption": bool(
                    (pd.to_numeric(g["n_named_external_adoption_evidence"], errors="coerce").fillna(0) > 0).any()),
            })
    if len(projects) and "observability" in projects and project_rows:
        obs = dict(zip(projects["project_id"].astype(str), projects["observability"]))
        for r in project_rows:
            r["observability"] = obs.get(r["project_id"])
            r["traceable"] = r["observability"] in ("高", "中")
    traceable = [r["project_id"] for r in project_rows if r.get("traceable")]
    project_level = {
        "n_projects_with_facts": len(project_rows),
        "n_traceable_projects": len(traceable),
        "traceable_projects": traceable,
        "projects": sorted(project_rows, key=lambda r: -r["n_facts"])[:60],
        "note": "traceable 取 projects.observability ∈ {高,中}，不是'有事件就算可追踪'",
    }

    # ---- 6. 数据缺口（shard 未齐/文档级不一致）
    ledger_report = {}
    lp = validate_dir / "ledger_build_report.json"
    if lp.exists():
        try:
            ledger_report = json.loads(lp.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            ledger_report = {}
    gaps = {
        "events_shards_found": (ledger_report.get("events") or {}).get("shards_found"),
        "skipped_legacy_files": (ledger_report.get("events") or {}).get("skipped_files"),
        "n_rows_excluded": n_rows_all - n_rows,
        "n_doc_rows": int(len(doc_level)),
        "n_docs_event_without_doc_level": (ledger_report.get("doc_level") or {}).get("n_event_docs_without_doc_level"),
        "n_events_count_mismatch": (ledger_report.get("doc_level") or {}).get("n_events_count_mismatch"),
        "n_facts_undated": undated,
        "note": ("全 6 shard 已到齐，上述为完整口径（可一键复跑核对）"
                 if len((ledger_report.get("events") or {}).get("shards_found") or []) == 6
                 else "shard 未到位时上述为部分口径；本文件可一键复跑，不得在 shard 未齐时下结论"),
    }

    # ---- 7. 组装（并自检禁用字段）
    summary = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "spec_version": S.SPEC_VERSION,
        "f2_status": "descriptive_only",
        "forbidden_outputs": list(FORBIDDEN),
        "not_reported": {
            "hazard": "gate_G1 C4 明令禁止；本脚本不产出任何风险比/瞬时发生率",
            "diffusion_rate": "同上：不产出扩散率/采用率点估计",
            "reason": "F2 定级 descriptive；具名外部接收机构的采用事实不足，main_outcome=null（详见 conclusion.statement）",
        },
        "inputs": {
            "n_event_rows_raw": n_rows_all,
            "n_event_rows_in_ledger": n_rows,
            "n_facts": n_facts,
            "n_doc_level_rows": int(len(doc_level)),
            "n_media_in_calendar": int(len(media_map)),
            "n_media_months_rows": int(len(pub_month)),
        },
        "composition": composition,
        "conclusion": _conclusion(composition, denominator, ladder, gaps, n_rows),
        "monthly": {
            "facts_by_month_first_event_date": by_month,
            "adoption_facts_by_month": by_month_adoption,
            "n_facts_undated": undated,
            "note": "无 event_date 的事实单列计数，不按 0 或发布月强行回填（R15）",
        },
        "dedupe": {
            # gate_G1 C6：账本按 fact_group_key 去重；这里同时给"若按人读 fact_key 去重"的对照，
            # 两个数不一致说明同一事实被写成多个 fact_key（QA 项 same_key_diff_quote）。
            "rule": "事实级计数一律取 fact_ledger（主键 fact_group_key = 归一化引证哈希）",
            "n_facts_by_fact_group_key": n_facts,
            "n_facts_if_group_by_fact_key": int(facts["fact_key"].nunique()) if n_facts and "fact_key" in facts else 0,
            "n_facts_raw_event_rows": n_rows,
            "n_facts_with_multiple_event_rows": int((pd.to_numeric(facts["n_evidence"], errors="coerce").fillna(0) > 1).sum()) if n_facts and "n_evidence" in facts else 0,
        },
        "denominator": denominator,
        "ladder": ladder,
        "project_level": project_level,
        "data_gaps": gaps,
    }
    _assert_no_forbidden(summary)

    (f2_dir / "events_v2_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    # ---- 8. 按月 CSV（事实级 + 采用类）
    rows = []
    for mo in months:
        row = {"month": mo,
               "n_facts": int(by_month.get(mo, 0)),
               "n_facts_adoption": int(by_month_adoption.get(mo, 0))}
        for rung in LADDER:
            row[f"n_facts_{rung}"] = 0
        rows.append(row)
    if n_facts:
        sub = facts_dated[facts_dated["month_key"].notna()]
        for rec in sub.itertuples(index=False):
            idx = months.index(rec.month_key) if rec.month_key in months else None
            if idx is None:
                continue
            ts = set(_lst(getattr(rec, "event_types", None)))
            for rung in LADDER:
                if rung == "awareness":
                    if "publicity" in ts:
                        rows[idx]["n_facts_awareness"] += 1
                elif rung in ts:
                    rows[idx][f"n_facts_{rung}"] += 1
    csv = pd.DataFrame(rows)
    csv.to_csv(f2_dir / "events_by_month.csv", index=False, encoding="utf-8", lineterminator="\n")

    summary["_written"] = {"summary": str(f2_dir / "events_v2_summary.json"),
                           "by_month": str(f2_dir / "events_by_month.csv")}
    return summary


def _assert_no_forbidden(obj, path: str = "") -> None:
    """自检：输出里不得出现 hazard / diffusion 等**数值型**被禁字段（gate_G1 C4）。

    说明文字里提到 hazard 是允许的（`not_reported` 就是给审稿人看的声明）；
    但任何以 hazard/diffusion 结尾的数值、列表或子表都是违规产出。
    """
    if isinstance(obj, dict):
        for k, v in obj.items():
            kl = str(k).lower()
            if any(f in kl for f in ("hazard", "diffusion")):
                assert isinstance(v, str), f"输出含被禁数值字段 {path}.{k}（gate_G1 C4）"
            _assert_no_forbidden(v, f"{path}.{k}")
    elif isinstance(obj, (list, tuple)):
        for i, v in enumerate(obj):
            _assert_no_forbidden(v, f"{path}[{i}]")


def main() -> None:
    ap = argparse.ArgumentParser(description="F2 v2 可报项复算（禁 hazard/扩散率）")
    ap.add_argument("--staged-dir", default=str(STAGED))
    ap.add_argument("--f2-dir", default=str(F2))
    ap.add_argument("--validate-dir", default=str(VAL))
    a = ap.parse_args()
    s = build(Path(a.staged_dir), Path(a.f2_dir), Path(a.validate_dir))
    print(json.dumps({
        "f2_status": s["f2_status"],
        "n_facts": s["inputs"]["n_facts"],
        "n_pairs_event_derived_all": s["denominator"]["n_pairs_event_derived_all"],
        "n_pairs_event_derived_traceable": s["denominator"]["n_pairs_event_derived_traceable"],
        "n_pair_months": s["denominator"]["n_pair_months"],
        "observable_share": s["denominator"]["observable_share"],
        "n_pairs_with_adoption_event": s["denominator"]["n_pairs_with_adoption_event"],
        "ladder": s["ladder"]["rung_counts"],
        "n_facts_named_external_adoption": s["composition"]["n_facts_named_external_adoption"],
        "main_outcome": s["ladder"]["main_outcome"],
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
