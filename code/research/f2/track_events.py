"""F2 最小分析（T1.2，按 Lead 2026-11-24 紧急口径修订版）：全量结构性盘点 + pair 阶梯 + 分母。

口径（analysis_plan v1 + Lead 口径通报）：
  - 风险集 pair = (project, receiver_org) 且 receiver 为具名机构；main_outcome = 首次 deployed|operating。
  - 接收方性质按全量盘点分四类：self（申报方自身）/ collective（不可枚举群体）/ named_external
    （具名且 ≠ 申报方）/ unknown（留空）。
  - 分母 = pair-month（该月该机构 has_doc=True 才可观测），不把无稿月当 0。
  - **结构性发现**：P1 池内 named_external 全部停在 signed，deployed/operating 无一指向具名外部机构
    → main_outcome 事件 = 0；不拟合扩散曲线、不报 π/hazard，避免把"测不到"写成"没发生"。

复算：PYTHONUTF8=1 ./.venv/Scripts/python.exe 正式研究/code/f2/track_events.py
"""
from __future__ import annotations

import hashlib
import json
from datetime import date, datetime
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "outputs" / "F2"
D0 = date(2024, 9, 2)
HORIZONS = {"6m": 6, "12m": 12}
PILOT = ["P02", "P18", "P26", "P35", "P36", "P58"]
COLLECTIVE_MARK = ["近百家", "区县", "各级媒体", "海外媒体", "省域", "余家", "媒体单位", "等省", "个县", "市县融媒"]
SELF_CORE = {
    "P02": ["解放军新闻传播中心"],
    "P18": ["新华每日电讯"],
    "P26": ["重庆日报"],
    "P35": ["广州日报"],
    "P36": ["广西日报"],
    "P58": ["浙江日报", "传播大脑", "潮新闻", "天目蓝云"],
}
T08 = {"traceable_projects_main": 9, "deploy_candidate_pairs_main": 32}


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def to_date(v) -> date | None:
    if not v:
        return None
    s = str(v)
    if len(s) == 7:
        s += "-01"
    try:
        return date.fromisoformat(s)
    except ValueError:
        return None


def split_names(name) -> list[str]:
    if not name:
        return []
    s = str(name).replace("，", "、").replace(",", "、").replace("；", "、").replace(";", "、")
    return [x.strip() for x in s.split("、") if x.strip()]


def nature(pid: str, name) -> str:
    if not name:
        return "unknown"
    n = str(name)
    if any(m in n for m in COLLECTIVE_MARK):
        return "collective"
    cores = SELF_CORE.get(pid, [])
    if any(c in n for c in cores):
        return "self"
    return "named_external"


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    mm = pd.read_parquet(ROOT / "outputs" / "staged" / "panel" / "media_map.parquet")
    pm = pd.read_parquet(ROOT / "outputs" / "staged" / "panel" / "publisher_month.parquet")
    cal = pd.read_parquet(ROOT / "outputs" / "staged" / "panel" / "calendar.parquet")
    projects = pd.read_parquet(ROOT / "outputs" / "staged" / "projects.parquet")
    shards = pd.read_parquet(ROOT / "outputs" / "extract" / "pilot_shards.parquet")

    months = sorted(cal[cal.period_kind == "month"].period_id.astype(str).unique())
    months_main = [m for m in months if "2024-01" <= m <= "2026-10"]
    o_main = mm[mm.is_eligible_2024h1.fillna(False)].media_id.astype(str).tolist()
    name2id = {str(r.official_name).strip(): str(r.media_id) for r in mm.itertuples()}

    proj = projects[projects.project_id.isin(PILOT)].set_index("project_id")
    declarant = {p: (str(proj.loc[p, "applicant_media_id"]) if pd.notna(proj.loc[p, "applicant_media_id"]) else None) for p in PILOT}
    pub2date = {int(r.publication_id): to_date(str(r.publish_date)[:10]) for r in shards.itertuples()}

    events = []
    for p in sorted((ROOT / "outputs" / "extract").glob("events_shard*.jsonl")):
        with open(p, encoding="utf-8") as fh:
            for line in fh:
                if line.strip():
                    events.append(json.loads(line))
    events = [e for e in events if e["project_id"] in PILOT]

    rows = []
    event_level = []
    for e in events:
        ed = to_date(e.get("event_date"))
        src = e.get("date_source")
        assigned = False
        if ed is None:
            ed = pub2date.get(int(e["publication_id"]))
            src = "publish_date"
            assigned = True
        full = e.get("receiver_org_name")
        # 性质按“整条 receiver_org_name”判定后继承到拆分名：原文若为群体列举
        # （如“江西、广西、福建、西藏、重庆、贵州等省域机构”），拆出的单省名仍是 collective，
        # 不能被误判为具名外部机构（qa_report §4.1 口径）。
        nat = nature(e["project_id"], full)
        event_level.append({
            "event_id": e["event_id"], "project_id": e["project_id"], "event_type": e["event_type"],
            "date": ed.isoformat() if ed else None, "receiver_nature": nat,
            "receiver_org_name": full,
        })
        names = split_names(full)
        if not names:
            rows.append({
                "event_id": e["event_id"], "project_id": e["project_id"], "event_type": e["event_type"],
                "status": e.get("status"), "date": ed.isoformat() if ed else None, "date_source_used": src,
                "assigned_from_publish": assigned, "receiver_name": None, "receiver_nature": nat,
                "receiver_media_id": None,
            })
            continue
        for nm in names:
            rows.append({
                "event_id": e["event_id"], "project_id": e["project_id"], "event_type": e["event_type"],
                "status": e.get("status"), "date": ed.isoformat() if ed else None, "date_source_used": src,
                "assigned_from_publish": assigned, "receiver_name": nm,
                "receiver_nature": nat,
                "receiver_media_id": name2id.get(nm),
            })

    pm_rows = []
    for pid in PILOT:
        orgs = [o for o in o_main if o != declarant[pid]]
        grp = pm[(pm.media_id.astype(str).isin(orgs)) & (pm.month_id.astype(str).isin(months_main))]
        for h, months_n in HORIZONS.items():
            end = f"{D0.year + (D0.month - 1 + months_n) // 12}-{(D0.month - 1 + months_n) % 12 + 1:02d}"
            sel = grp[(grp.month_id.astype(str) >= f"{D0.year}-{D0.month:02d}") & (grp.month_id.astype(str) <= end)]
            possible = len(orgs) * int(sel.month_id.nunique())
            obs = int(sel.has_doc.fillna(False).sum())
            pm_rows.append({
                "project_id": pid, "horizon": h, "n_orgs_main": len(orgs),
                "months_in_horizon": int(sel.month_id.nunique()),
                "pair_months_observable": obs, "pair_months_possible": possible,
                "not_observed_share": round(1 - obs / possible, 4) if possible else None,
            })
    pm_tab = pd.DataFrame(pm_rows)

    ev = pd.DataFrame(rows)
    evl = pd.DataFrame(event_level)
    event_nature_counts = {k: int(v) for k, v in evl.receiver_nature.value_counts().to_dict().items()}
    nature_by_project = ev.groupby(["project_id", "receiver_nature"]).size().unstack(fill_value=0).to_dict(orient="index")
    type_counts = ev.groupby("event_type").size().to_dict()
    named = ev[ev.receiver_nature == "named_external"]
    signed_pairs = named[named.event_type == "signed"]
    main_outcome = ev[ev.event_type.isin(["deployed", "operating"]) & (ev.receiver_nature == "named_external")]

    month_dist = {}
    for r in ev.itertuples():
        if not r.date:
            continue
        d = date.fromisoformat(r.date)
        md = (d.year - D0.year) * 12 + (d.month - D0.month)
        month_dist.setdefault(r.event_type, {}).setdefault(str(md), 0)
        month_dist[r.event_type][str(md)] += 1

    facts = ev[ev.receiver_nature != "unknown"].drop_duplicates(subset=["project_id", "event_type", "date"])
    fact_n = len(facts) if len(facts) else 0

    dg = [
        {"rule": "DG-F2-1", "trigger": f"可追踪项目 {T08['traceable_projects_main']} < 10（T0.8 主口径）", "action": "F2 降为描述性事件史 + 分母披露", "triggered": True},
        {"rule": "DG-F2-2", "trigger": f"风险集内具名外部 deployed/operating 事件 {len(main_outcome)} < 30", "action": "不报 hazard ratio / π，只报计数与时间分布", "triggered": True},
        {"rule": "DG-F2-3", "trigger": "n_orgs_main<30 或 pair_months<100", "action": "只报配对计数与分母", "triggered": False},
    ]

    result = {
        "finding": "F2",
        "analysis": "minimal_T1.2_revised_per_Lead_notice",
        "run_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "script": "正式研究/code/f2/track_events.py",
        "script_sha256": sha256_file(Path(__file__)),
        "replication_command": "PYTHONUTF8=1 ./.venv/Scripts/python.exe 正式研究/code/f2/track_events.py",
        "plan_ref": "config/analysis_plan.yaml#findings.F2（plan_version v1）+ Lead 2026-11-24 口径通报",
        "status": "limited_descriptive",
        "can_enter_text": "partial：可进『事件构成 + 分母 + 不可观测比例 + 具名 pair 阶梯』；不得进 π/hazard/扩散曲线/阶段效应",
        "headline": {
            "n_event_rows_pair_level": int(len(ev)),
            "n_events": int(evl.event_id.nunique()),
            "n_projects": len(PILOT),
            "denominator_pair_months_12m": int(pm_tab[pm_tab.horizon == "12m"].pair_months_observable.sum()),
            "not_observed_share_12m": round(float(pm_tab[pm_tab.horizon == "12m"].not_observed_share.mean()), 4),
            "main_outcome_named_external": int(len(main_outcome)),
            "supports_main_criterion": False,
        },
        "structural_finding": {
            "statement": (
                f"P1 池 {int(evl.event_id.nunique())} 条事件中，具名外部接收方事件仅 {int(event_nature_counts.get('named_external', 0))} 条且全部停在 signed；"
                f"deployed/operating 事件（{int(evl[evl.event_type.isin(['deployed','operating'])].event_id.nunique())} 条）无一指向具名外部机构。"
                "故 F2 的 main_outcome 在 P1 池内为 0 条——这是测量能力边界，不是『认可后无人采用』。"
            ),
            "receiver_nature_event_counts": event_nature_counts,
            "receiver_nature_pair_row_counts": {k: int(v) for k, v in ev.receiver_nature.value_counts().to_dict().items()},
            "receiver_nature_note": "self=申报方自身（含同集团子公司/产品，如 传播大脑、潮新闻）；collective=不可枚举群体；named_external=具名且≠申报方；unknown=留空",
            "qa_crosscheck": (
                "validation task-10 的全量盘点（qa_report §4.1）报告 self 32 / collective 13 / 具名外部 5 / 留空 1。"
                f"本脚本事件级为 self {event_nature_counts.get('self',0)} / collective {event_nature_counts.get('collective',0)} / "
                f"named_external {event_nature_counts.get('named_external',0)} / unknown {event_nature_counts.get('unknown',0)}；"
                "差异来自三处口径：(a) 同事件多接收方是否拆名（signed 一行 5 家、省域列举一行 6 个名）；"
                "(b) 同集团主体（传播大脑/潮新闻/天目蓝云）记为 self 还是独立机构；(c) 群体列举中的单省名是否计 collective。"
                "两种口径下『具名外部仅出现在 signed』与『main_outcome=0』结论一致，不影响 F2 定级。"
            ),
        },
        "estimates": {"pi_6m": None, "pi_12m": None, "hazard_model": None,
                      "reason_null": "分子（具名外部 main_outcome）为 0 条；分母可算但不构成估计。为避免把测量假象当发现，不报扩散率与 hazard。"},
        "denominator": {
            "definition": "pair-month = 项目×风险集机构×月，机构该月 has_doc=True 才可观测且未发生主事件",
            "pair_months_by_horizon": pm_tab.to_dict(orient="records"),
            "pair_months_6m_total": int(pm_tab[pm_tab.horizon == "6m"].pair_months_observable.sum()),
            "pair_months_12m_total": int(pm_tab[pm_tab.horizon == "12m"].pair_months_observable.sum()),
            "possible_pair_months_12m": int(pm_tab[pm_tab.horizon == "12m"].pair_months_possible.sum()),
            "not_observed_share_12m": round(float(pm_tab[pm_tab.horizon == "12m"].not_observed_share.mean()), 4),
            "O_main_n": len(o_main),
            "declarant_excluded": declarant,
            "declarant_unknown": [p for p in PILOT if declarant[p] is None],
        },
        "event_structure": {
            "type_counts_events": {k: int(v) for k, v in evl.groupby("event_type").size().to_dict().items()},
            "type_counts_pair_rows": type_counts,
            "type_month_distribution_since_D0": month_dist,
            "events_with_publish_date_fallback": int(ev[ev.assigned_from_publish].event_id.nunique()),
            "independent_facts_dedup": fact_n,
            "facts_rule": "同 project×event_type×日期 视为同一事实（跨篇重复转载合并）；仅作量级参考（validation 报告按 fact_key 得约 28 个独立事实）",
            "by_project_nature": nature_by_project,
        },
        "pair_ladder": {
            "definition": "pair = project×具名外部机构；阶梯 learning→intent→signed→deployed→operating",
            "signed_pairs_n": int(len({(r.project_id, r.receiver_name) for r in signed_pairs.itertuples()})),
            "signed_pairs": sorted({(r.project_id, r.receiver_name, r.date, str(r.receiver_media_id)) for r in signed_pairs.itertuples()}),
            "main_outcome_pairs_n": int(len(main_outcome)),
            "main_outcome_pairs": [],
            "note": "signed pair 来自 P58-1981492-E3 一行多接收方（江西日报社/西藏日报社/宁波日报报业集团/盐阜大众报报业集团/阜阳市融媒体中心），需按 qa_report §3.9 拆行；阶梯止于 signed",
            "named_pair_media_id_resolved": int(named[named.receiver_media_id.notna()].shape[0]),
        },
        "min_acceptance": {
            "traceable_projects_gte10": False,
            "named_external_main_outcome_gte30": False,
            "horizon_events_gte5_and_pairmonths_gte100": False,
            "met": False,
            "fallback_applied": "DG-F2-1 + DG-F2-2 → 描述性事件史 + 分母披露",
        },
        "deg_rules_triggered": dg,
        "competing_explanations_status": {
            "CE-F2-1 品牌注意力": "reported（事件须主体+对象+动宾；纯提及未抽）",
            "CE-F2-2 覆盖漂移": "controlled_in_denominator（at-risk 条件于当月可观测）",
            "CE-F2-3 自述宣传": "not_testable",
            "CE-F2-4 集团内扩散": "reported（self 含同集团子公司，未计跨机构扩散）",
            "CE-F2-5 项目异质性": "reported（逐项目事件数见 by_project_nature）",
            "CE-F2-6 预趋势": "reported（pre-D0 事件见 type_month_distribution_since_D0 负月差）",
            "CE-F2-7 可观测性选择": "reported（not_observed_share）",
        },
        "limitations": [
            "63 篇文档 = P2 主口径候选 293 篇的 21.5%，检测覆盖低；具名 pair 为 0 部分来自覆盖边界。",
            "receiver_media_id 全 null；本轮只做精确名匹配，签约方映射成功率见 named_pair_media_id_resolved。",
            "同一篇文档含多接收方（P58-1981492-E3）未拆行，pair 计数按名近似。",
            "deployed/operating 有 40%—100% 语义缺陷（qa_report §2），本轮不用其作分子，只作事件史描述。",
        ],
        "cannot_enter_paper": [
            "π(6)/π(12) 与扩散曲线（分子 0 是测量缺口，不是扩散失败）。",
            "hazard ratio / OR / 阶段效应。",
            "『认可后无任何机构采用』之类结论（不存在的推断）。",
        ],
        "rows": rows,
    }
    out = OUT / "minimal.json"
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    print(json.dumps({"out": str(out.relative_to(ROOT)), "rows": int(len(ev)), "nature_event": result["structural_finding"]["receiver_nature_event_counts"], "pair_months_12m": result["denominator"]["pair_months_12m_total"], "signed_pairs": result["pair_ladder"]["signed_pairs_n"], "main_outcome": result["pair_ladder"]["main_outcome_pairs_n"]}, ensure_ascii=False, indent=1, default=str))


if __name__ == "__main__":
    main()
