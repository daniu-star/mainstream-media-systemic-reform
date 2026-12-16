"""F5 最小分析（T1.2，按 Lead 2026-11-24 紧急口径重写）：可行性判定 + 口径设计。

Lead 口径：现有事件账本不能支撑 I_it（有效创新事件≈0），因此**不硬跑 U/I 双差距**、
**不产出 delta_U / delta_I 数字**；本轮回答三件事：
  1) 功能集固定后可观测性如何（哪些功能在基期就有 ≥30 家可辨机构）→ DG-F5-1 core set；
  2) 按 plan 的功能归属规则，现有 51 条事件能映射到几个功能、不可判比例多少（规则可行性）；
  3) corpus-wide 重建证据层的成本与预期覆盖（用实测单位成本与候选文档量做公式外推，
     不给 U/I/G 任何结果数字）。

复算：PYTHONUTF8=1 ./.venv/Scripts/python.exe 正式研究/code/f5/panel.py
"""
from __future__ import annotations

import hashlib
import json
from datetime import date, datetime
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "outputs" / "F5"
QUARTERS = [f"{y}Q{q}" for y in range(2024, 2027) for q in range(1, 5)][:11]  # 2024Q1—2026Q3 完整季
BASE_Q = ["2024Q1", "2024Q2"]
LATE_Q = ["2026Q2", "2026Q3"]
FUNCTIONS = [("F_EDIT", "智能采编"), ("F_ASSET", "媒资管理"), ("F_OPS", "技术运维"), ("F_CONTENT", "内容供给"), ("F_TRAINING", "培训")]
# T0.8 capability_check_v2 §Q5：2024H1 基期「可辨机构数」（严格词表 + 逐篇判读口径），2025H1 对照
OBS_ORGS_BASE = {"F_EDIT": 4, "F_ASSET": 19, "F_OPS": 33, "F_CONTENT": 32, "F_TRAINING": 74}
OBS_ORGS_2025H1 = {"F_EDIT": 12, "F_ASSET": 15, "F_OPS": 30, "F_CONTENT": 16, "F_TRAINING": 37}
BASE_DOCS = {"2024H1": 1277, "2025H1": 807}  # T0.8 Q5 判读底座文档数
CORE_SET = {"F_OPS", "F_CONTENT", "F_TRAINING"}  # DG-F5-1：2 个功能可辨机构 <30 → 收缩到 3 个
# 01 数据勘察报告的候选底座（全文关键词命中篇数，存在重叠，需去重后才可作抽取分母）
CORPUS_CANDIDATES = {
    "融媒体中心": 15343,
    "技术平台": 3447,
    "中央厨房/融媒体平台/智能采编": 2381,
    "统一/共建/共享平台": 7078,
    "系统性变革": 3102,
    "上线": 87624,
    "接入": 22879,
}
# T1.3 实测：63 篇 / 446,401 字 / 51 条事件；单位成本 0.515 分钟/万字、1.14 条/万字
PILOT = {"docs": 63, "chars": 446401, "events": 51, "min_per_10k_chars": 0.515, "events_per_10k_chars": 1.14}
PROJECT2SUBJECT = {
    "P02": ("RS_a4effbd6cd7f", "解放军新闻传播中心"),
    "P18": ("RS_f4d4b785ee26", "《新华每日电讯》社"),
    "P26": ("RS_01cc58026a87", "重庆日报报业集团"),
    "P35": ("RS_c8d20f706b69", "广州日报报业集团"),
    "P36": ("RS_05189a6e50a7", "广西日报传媒集团"),
    "P58": ("RS_4d29adf1646d", "浙江日报报业集团"),
}
# plan function_set 的优先序（明确系统名 > 动宾结构 > 关键词；仍不可判 → unknown）
FN_RULES = [
    ("F_EDIT", ["智能采编", "智能创作", "写作机器人", "AI写作", "生成式", "采编系统", "大模型"], "系统/产品名"),
    ("F_ASSET", ["媒资", "素材库", "版权库", "图库", "资料库", "媒资管理系统"], "系统/产品名"),
    ("F_OPS", ["技术平台", "技术底座", "省级平台", "云平台", "客户端", "运维", "部署", "上线", "接入", "承建"], "动宾/系统"),
    ("F_CONTENT", ["栏目", "节目", "内容供给", "报道策划", "视频生产", "内容生产"], "动宾结构"),
    ("F_TRAINING", ["培训", "授课", "实训", "教学", "研修班"], "动宾结构"),
]
INNO_EVENTS = {"independent_redevelopment", "original_innovation", "self_configured"}
CAP_EVENTS = {"deployed", "operating"} | INNO_EVENTS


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


def quarter_of(d: date) -> str:
    return f"{d.year}Q{(d.month - 1) // 3 + 1}"


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    ofp = pd.read_parquet(ROOT / "outputs" / "staged" / "panel" / "org_function_period.parquet")
    mm = pd.read_parquet(ROOT / "outputs" / "staged" / "panel" / "media_map.parquet")
    shards = pd.read_parquet(ROOT / "outputs" / "extract" / "pilot_shards.parquet")
    pub2date = {int(r.publication_id): to_date(str(r.publish_date)[:10]) for r in shards.itertuples()}

    events = []
    for p in sorted((ROOT / "outputs" / "extract").glob("events_shard*.jsonl")):
        with open(p, encoding="utf-8") as fh:
            for line in fh:
                if line.strip():
                    events.append(json.loads(line))

    # ---- 1) 功能集可观测性（T0.8 判读数字；不新增数字） ----
    fn_table = []
    for fid, fname in FUNCTIONS:
        n0, n1 = OBS_ORGS_BASE[fid], OBS_ORGS_2025H1[fid]
        fn_table.append({
            "function_id": fid, "function_name": fname,
            "observable_orgs_2024H1": n0, "observable_orgs_2025H1": n1,
            "meets_30_base": n0 >= 30,
            "status": "in_core_set" if fid in CORE_SET else "sensitivity_only_after_DG_F5_1",
            "base_docs_2024H1": BASE_DOCS["2024H1"],
            "judged_rule": "逐篇判读：主体=机构、对象=该功能系统/模块、行为=部署或运行；仅关键词命中不计",
        })
    low = [f for f in OBS_ORGS_BASE if OBS_ORGS_BASE[f] < 30]

    # ---- 2) 规则可行性：51 条事件按 function_set 优先序能否归到唯一功能 ----
    map_rows = []
    for e in events:
        d = to_date(e.get("event_date")) or pub2date.get(int(e["publication_id"]))
        text = " ".join(str(x) for x in (e.get("evidence_quote"), e.get("notes"), e.get("event_type"),
                                         e.get("receiver_org_name"), e.get("adoption_mode")) if x)
        hits = [(fid, why) for fid, kws, why in FN_RULES if any(k in text for k in kws)]
        assigned = hits[0][0] if len(hits) == 1 else ("ambiguous" if hits else "unknown")
        map_rows.append({
            "event_id": e["event_id"], "project_id": e["project_id"], "event_type": e["event_type"],
            "is_capability_event": e["event_type"] in CAP_EVENTS,
            "is_innovation_event": e["event_type"] in INNO_EVENTS,
            "date": d.isoformat() if d else None,
            "quarter": quarter_of(d) if d else None,
            "function_assigned": assigned,
            "candidate_functions": [h[0] for h in hits],
            "hit_rule_class": hits[0][1] if len(hits) == 1 else None,
        })
    mp = pd.DataFrame(map_rows)
    cap = mp[mp.is_capability_event]
    assign_stat = mp.function_assigned.value_counts().to_dict()
    cap_assign_stat = cap.function_assigned.value_counts().to_dict()
    in_core_hits = mp[mp.function_assigned.isin(CORE_SET)]
    unknown_share = round(float((mp.function_assigned == "unknown").sum() / len(mp)), 4) if len(mp) else None

    # ---- 3) 面板骨架与覆盖（结构检查，非结果） ----
    subjects = ofp[ofp.is_f5_subject] if "is_f5_subject" in ofp else ofp
    n_subjects = ofp.reform_subject_id.nunique()
    panel_struct = {
        "org_function_period_rows": int(len(ofp)),
        "subjects_in_universe": int(n_subjects),
        "functions": len(FUNCTIONS),
        "quarters_complete": len(QUARTERS),
        "expected_cells": int(n_subjects * len(FUNCTIONS) * len(QUARTERS)),
        "in_main_analysis_rows": int(ofp.in_main_analysis.sum()) if "in_main_analysis" in ofp else None,
        "evidence_layer_status": str(ofp.evidence_layer_status.iloc[0]),
        "has_evidence_nonnull": int(ofp.has_evidence.notna().sum()) if "has_evidence" in ofp else None,
        "applicable_true": int(ofp.applicable.fillna(False).sum()) if "applicable" in ofp else None,
        "not_applicable_true": int(ofp.not_applicable.fillna(False).sum()) if "not_applicable" in ofp else None,
        "unknown_applicability_true": int(ofp.unknown_applicability.fillna(False).sum()) if "unknown_applicability" in ofp else None,
        "org_observed_quarter_true": int(ofp.org_observed_quarter.fillna(False).sum()) if "org_observed_quarter" in ofp else None,
        "media_id_missing_rows": int(ofp.media_id.isna().sum()) if "media_id" in ofp else None,
        "fixed_panel_orgs_2024h1": int(mm.is_eligible_2024h1.fillna(False).sum()),
        "note": "骨架可跑（58 主体 × 5 功能 × 11 完整季），但证据层全 null：U 的分子要等 T0.9+ 抽取，I 要从抽取事件重构",
    }

    # ---- 4) corpus-wide 重建成本与预期覆盖（公式外推；单位成本实测） ----
    avg_chars = PILOT["chars"] / PILOT["docs"]
    cost_rows = []
    for name, docs in CORPUS_CANDIDATES.items():
        chars = docs * avg_chars
        minutes = chars / 10000 * PILOT["min_per_10k_chars"]
        cost_rows.append({
            "candidate_base": name, "docs": docs,
            "est_chars": int(chars),
            "est_agent_minutes_1_copy": round(minutes, 1),
            "est_agent_hours_1_copy": round(minutes / 60, 2),
            "note": "关键词命中篇数存在重叠且含噪声（上线/接入尤甚），去重后才是抽取分母",
        })
    expected = {
        "base_period_observable_orgs_total": int(sum(OBS_ORGS_BASE.values())),
        "base_period_orgs_per_function": OBS_ORGS_BASE,
        "core_set_orgs_floor": int(min(OBS_ORGS_BASE[f] for f in CORE_SET)),
        "U_denominator": 5,
        "U_denominator_core": 3,
        "plan_requirement_orgs_per_function": 30,
        "plan_requirement_I_events": 50,
        "plan_requirement_panel_orgs": 30,
        "expected_observable_share_note": "以 2024H1 判读底座 1,277 篇中可辨机构占比外推：33/1277、32/1277、74/1277（OPS/CONTENT/TRAINING），未做覆盖漂移校正",
    }

    # ---- 5) 判定 ----
    feas = {
        "function_set_fixed": True,
        "dgf5_1_triggered": True,
        "dgf5_1_low_functions": low,
        "dgf5_1_action": "core set 收缩为 {技术运维, 内容供给, 培训}；功能定义不增不减，其余 2 个转 sensitivity_only",
        "dgf5_3_triggered": True,
        "dgf5_3_reason": "pilot 仅 6 个主体且 lead<10 / follow<20；无法形成事前分组，DG-F5-3 规定降为描述性",
        "u_computable": False,
        "u_reason": "org_function_period 的 has_evidence/evidence_count/U_component 全 null（evidence_layer_status=not_yet_extracted），分子不可得；不得用事件账本代理冒充",
        "i_computable": False,
        "i_reason": f"事件账本 51 条中 is_innovation_event={int(mp.is_innovation_event.sum())} 条，且多无主体自研证据；远低于 I≥50 且不足以构成 I_it",
        "g_computable": False,
        "g_reason": "无 lead/follow 事前分组（需 ≥10/≥20 机构），G_U/G_I 不可估；本轮不出任何 delta 数字",
        "joint_support_testable": False,
        "min_acceptance_met": False,
    }
    min_acc = {
        "lead_gte10_follow_gte20": False,
        "panel_gte30_orgs": False,
        "i_gte50": False,
        "base_late_each_2_observed_quarters": False,
        "function_denominator_gte3": True,
        "met": False,
        "verdict": "descriptive / feasibility_only：F5 在 P1 只能做可行性与口径冻结，不能出 U/I/G 结果",
    }

    result = {
        "finding": "F5",
        "analysis": "minimal_T1.2_feasibility_and_caliber_design",
        "run_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "script": "正式研究/code/f5/panel.py",
        "script_sha256": sha256_file(Path(__file__)),
        "replication_command": "PYTHONUTF8=1 ./.venv/Scripts/python.exe 正式研究/code/f5/panel.py",
        "plan_ref": "config/analysis_plan.yaml#findings.F5（v1）+ Lead 2026-11-24 口径通报",
        "status": "feasibility_only",
        "can_enter_text": "仅可进『功能集可观测性判定 + 口径设计 + 重建成本』；不得进 U/I/G/ΔG 任何结果数字",
        "claim_boundary": "本轮不产出 U_it、I_it、G_U、G_I、ΔG_U、ΔG_I 的估计值；这些字段全为 null 并附原因",
        "headline": {
            "n_functions_fixed": len(FUNCTIONS),
            "core_set": sorted(CORE_SET),
            "sensitivity_only_functions": sorted(set(OBS_ORGS_BASE) - CORE_SET),
            "observable_orgs_base_total": int(sum(OBS_ORGS_BASE.values())),
            "dgf5_1": True, "dgf5_3": True,
            "supports_main_criterion": False,
        },
        "function_set": {
            "fixed": [{"id": f, "name": n} for f, n in FUNCTIONS],
            "priority": [f for f, _ in FUNCTIONS],
            "observability_table": fn_table,
            "core_set_after_DG_F5_1": sorted(CORE_SET),
            "rule": "功能集冻结后不因结果增删；not_applicable 需 ≥2 Agent 一致 + 明示结构性证据，否则 unknown_applicability；每事件只归 1 主功能",
        },
        "rule_feasibility": {
            "events_total": int(len(mp)),
            "capability_events": int(len(cap)),
            "function_assignment_counts_all_events": assign_stat,
            "function_assignment_counts_capability_events": cap_assign_stat,
            "unknown_share": unknown_share,
            "mapped_to_core_set": int(len(in_core_hits)),
            "verdict": "优先序规则可把多数部署/运行类事件归入唯一功能，但仍有一批 unknown/ambiguous；规则按 plan 用『明确系统名 > 动宾结构 > 关键词』三级判定，无法判的记 unknown 不计分子",
            "examples": mp[mp.function_assigned != "unknown"].head(8).to_dict(orient="records"),
        },
        "panel_structure": panel_struct,
        "rebuild_cost": {
            "unit_cost_source": "T1.3 pilot_eval（63 篇 / 446,401 字 / 51 事件；0.515 分钟/万字、1.14 条/万字）",
            "avg_chars_per_doc": round(avg_chars, 1),
            "by_candidate_base": cost_rows,
            "formula": "agent_minutes = docs × avg_chars / 10000 × 0.515；三副本独立抽取按需乘 3（plan D2 只对 10—20% 抽样做复核）",
            "cost_caveat": "T1.3 实测另报『293 篇全量外推约 41 分钟单 Agent』，与单位成本公式外推不一致；两口径差异属批次并行/预热开销，P2 前须用 T0.8 实测校准（pending）",
            "dedupe_required": True,
        },
        "expected_coverage": expected,
        "feasibility": feas,
        "min_acceptance": min_acc,
        "estimates": {
            "U_it": None, "I_it": None, "G_U": None, "G_I": None, "Delta_G_U": None, "Delta_G_I": None,
            "reason_null": "U 缺证据层（has_evidence/U_component 全 null）、I 有效事件≈0、G 缺 lead/follow 分组；按 Lead 口径不硬跑、不出数字",
        },
        "deg_rules_triggered": [
            {"rule": "DG-F5-1", "trigger": "2024H1 可辨机构：智能采编 4、媒资管理 19（<30）", "action": "core set 收缩为 {技术运维,内容供给,培训}", "triggered": True},
            {"rule": "DG-F5-3", "trigger": "lead<10 且 follow<20（pilot 仅 6 主体）", "action": "降为描述性；本轮进一步降为可行性判定", "triggered": True},
            {"rule": "DG-F5-2", "trigger": "覆盖漂移 + 固定面板要求", "action": "主分析限 eligible_org_panel（2024H1 有稿 109 家）", "triggered": False},
        ],
        "competing_explanations_status": {
            "CE-F5-1 覆盖漂移": "reported（固定面板 109 家；本轮只做结构检查）",
            "CE-F5-2 功能集选择": "reported（先定 core set 再看结果，DG-F5-1 由 T0.8 外部判读触发，非结果驱动）",
            "CE-F5-3 规模效应": "not_testable（无机构规模/预算变量）",
            "CE-F5-4 事件可得性": "reported（I 只能来自抽取事件，pilot 覆盖 63/293=21.5%）",
            "CE-F5-5 自述偏差": "not_testable",
        },
        "limitations": [
            "U 的分子需 corpus-wide 证据层（T0.9+），本轮 org_function_period 的 has_evidence 全 null。",
            "I_it 需要按 capability_measures 逐条判读，现有 51 条账本只有 1 条 original_innovation。",
            "58 个主体中仅 6 个有 pilot 事件映射；org_observed_quarter 有 2,460 行缺失。",
            "功能归属目前靠关键词优先序，语义归属需三 Agent 复核（G2 阳性一致率 ≥80%）。",
        ],
        "cannot_enter_paper": [
            "U_it / I_it / G_U / G_I / ΔG 及任何区间（均未估）。",
            "『功能覆盖追赶/趋同/分化』类结论（无结果）。",
            "把 5 个功能的可辨机构数当作功能采用率（那是判读样本内的计数，不是总体比例）。",
        ],
        "next_steps_preconditions": [
            "T0.9+ 抽取 corpus-wide 部署/运行证据，写入 org_function_period.has_evidence/evidence_count。",
            "按 capability_measures 重建 I 事件（自研/独立开发/软著 + 主体证据 + 90 天去重）。",
            "lead/follow 事前分组（行政位置或 2024H1 能力分位）在 G1 前冻结切点，不得用期末结果定义。",
        ],
        "rows": map_rows,
    }
    out = OUT / "minimal.json"
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    print(json.dumps({
        "out": str(out.relative_to(ROOT)),
        "core_set": sorted(CORE_SET),
        "unknown_share": unknown_share,
        "assign": assign_stat,
        "panel_rows": panel_struct["org_function_period_rows"],
        "status": result["status"],
    }, ensure_ascii=False, indent=1, default=str))


if __name__ == "__main__":
    main()
