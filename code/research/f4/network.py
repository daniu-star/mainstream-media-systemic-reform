"""F4 最小分析（T1.2）：provider_control_group→receiver_org 有向边、按功能分层，networkx 确定性计算。

按 config/analysis_plan.yaml findings.F4 实现：
  - 边须同时有 provider、receiver、function、时间、证据；方向不明不建边（unknown_direction）；
    群体名 receiver 无法落到单一节点，记 unidentifiable，不进主图。
  - 主口径 = 当期运行边（事件发生日 ≤ 快照期末，且未 ended）；same_group 供给记 own_path，
    不算独立供给方。
  - 指标 C_t / HHI_t / effective_suppliers=1/HHI / k_i（独立供给方数）。
  - min_acceptance 总边 ≥100、≥2 快照各 ≥20 边且 ≥3 供给方 → 本数据远不足，DG-F4-1 触发：
    只报描述性结构，不做置换检验、不报显著性（plan inference 要求 n≥20 边才报）。

复算：PYTHONUTF8=1 ./.venv/Scripts/python.exe 正式研究/code/f4/network.py
"""
from __future__ import annotations

import hashlib
import json
from datetime import date, datetime
from pathlib import Path

import networkx as nx

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "outputs" / "F4"
PILOT = ["P02", "P18", "P26", "P35", "P36", "P58"]
WIN_START = date(2024, 1, 1)
WIN_END = date(2026, 10, 31)
QUARTERS = [f"{y}Q{q}" for y in (2024, 2025, 2026) for q in (1, 2, 3, 4) if not (y == 2026 and q == 4)]

GROUP_RECV = ["潮新闻", "传播大脑", "天目蓝云"]
GROUP_MARK = ["浙江省内", "近百家", "区县", "省市级媒体", "各级媒体", "海外媒体", "等省域"]
# 功能关键词（plan function_set 固定 5 功能，priority F_EDIT,F_ASSET,F_OPS,F_CONTENT,F_TRAINING）
FN_RULES = [
    ("F_EDIT", "智能采编", ["采编", "写作", "生成", "大模型", "AI", "智能创作", "机器人"]),
    ("F_ASSET", "媒资管理", ["媒资", "素材", "版权", "图库", "资料库"]),
    ("F_OPS", "技术运维", ["平台", "系统", "云", "底座", "技术", "运维", "上线", "客户端", "部署", "接入"]),
    ("F_CONTENT", "内容供给", ["栏目", "内容", "报道", "视频", "节目", "传播"]),
    ("F_TRAINING", "培训", ["培训", "授课", "教学", "实训"]),
]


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


def assign_function(text: str) -> list[str]:
    hits = []
    for fid, fname, kws in FN_RULES:
        if any(k in text for k in kws):
            hits.append(fid)
    return hits


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    events = []
    for p in sorted((ROOT / "outputs" / "extract").glob("events_shard*.jsonl")):
        with open(p, encoding="utf-8") as fh:
            for line in fh:
                if line.strip():
                    events.append(json.loads(line))
    import pandas as pd

    shards = pd.read_parquet(ROOT / "outputs" / "extract" / "pilot_shards.parquet")
    pub2date = {int(r.publication_id): to_date(str(r.publish_date)[:10]) for r in shards.itertuples()}

    edges = []
    for e in events:
        if e["project_id"] not in PILOT:
            continue
        prov = e.get("provider_org_name")
        recv = e.get("receiver_org_name")
        if not prov or not recv:
            continue
        d = to_date(e.get("event_date")) or pub2date.get(int(e["publication_id"]))
        text = " ".join(str(x) for x in (e.get("receiver_org_name"), e.get("evidence_quote"), e.get("notes"), e.get("event_type")) if x)
        fns = assign_function(text) or ["F_UNKNOWN"]
        group_recv = any(g in recv for g in GROUP_RECV)
        edges.append(
            {
                "event_id": e["event_id"],
                "project_id": e["project_id"],
                "provider": prov,
                "receiver": recv,
                "event_type": e["event_type"],
                "date": d.isoformat() if d else None,
                "in_window": bool(d and WIN_START <= d <= WIN_END),
                "groups": fns,
                "function_primary": fns[0],
                "receiver_unidentifiable": any(m in recv for m in GROUP_MARK),
                "same_group_own_path": group_recv,
            }
        )
    candidates = len(edges)
    # 可入主图的边：receiver 可落到单一机构（非群体名）
    main_edges = [e for e in edges if not e["receiver_unidentifiable"] and e["date"]]
    in_window = [e for e in main_edges if e["in_window"]]
    # 同集团（传播大脑→潮新闻）计 own_path，不算独立供给
    own_path = [e for e in in_window if e["same_group_own_path"]]
    independent = [e for e in in_window if not e["same_group_own_path"]]

    G = nx.MultiDiGraph()
    for e in main_edges:
        G.add_edge(e["provider"], e["receiver"], key=e["event_id"], function=e["function_primary"], date=e["date"], event_type=e["event_type"])

    # 快照指标：当期运行边（stock，日期 ≤ 快照期末）按功能分层
    snapshots = []
    for q in QUARTERS:
        if q in ("2026Q4",):
            continue
        y, qq = int(q[:4]), int(q[-1])
        qend = date(y, 3, 31) if qq == 1 else date(y, 6, 30) if qq == 2 else date(y, 9, 30) if qq == 3 else date(y, 12, 31)
        act = [e for e in main_edges if to_date(e["date"]) and to_date(e["date"]) <= qend]
        act_in_win = [e for e in act if e["in_window"]]
        providers = {}
        for e in act_in_win:
            providers[e["provider"]] = providers.get(e["provider"], 0) + 1
        n_edges = len(act_in_win)
        hhi = None
        if n_edges:
            hhi = round(sum((c / n_edges) ** 2 for c in providers.values()), 6)
        snapshots.append(
            {
                "quarter": q,
                "n_edges_stock": n_edges,
                "n_providers": len(providers),
                "provider_shares": {k: round(v / n_edges, 6) for k, v in providers.items()} if n_edges else {},
                "C_max_share": round(max(providers.values()) / n_edges, 6) if n_edges else None,
                "HHI": hhi,
                "effective_suppliers": round(1 / hhi, 4) if hhi else None,
                "k_i_independent": len({e["provider"] for e in act_in_win if not e["same_group_own_path"]}),
                "k_self_path": len({e["provider"] for e in act_in_win if e["same_group_own_path"]}),
                "n_edges_gte20": n_edges >= 20,
                "inference_allowed": n_edges >= 20 and len(providers) >= 3,
            }
        )

    dg = []
    if len(main_edges) < 100:
        dg.append({"rule": "DG-F4-1", "trigger": f"证据完整边 {len(main_edges)} < 100", "action": "网络指标只作描述不做显著性；置换检验不执行", "triggered": True})
    if all(not s["inference_allowed"] for s in snapshots):
        dg.append({"rule": "DG-F4-1b", "trigger": "无任何快照达到 n≥20 边且 ≥3 供给方", "action": "HHI/effective 只描述、不报趋势斜率、不做置换", "triggered": True})

    result = {
        "finding": "F4",
        "analysis": "minimal_T1.2",
        "run_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "script": "正式研究/code/f4/network.py",
        "script_sha256": sha256_file(Path(__file__)),
        "replication_command": "PYTHONUTF8=1 ./.venv/Scripts/python.exe 正式研究/code/f4/network.py",
        "plan_ref": "config/analysis_plan.yaml#findings.F4（plan_version v1）",
        "status": "descriptive",
        "can_enter_text": "partial（只可进『可辨供受结构描述』与案例；HHI/effective 数值不得作趋势结论）",
        "status_reason": "DG-F4-1：证据完整边远 <100，且每个快照边数 <20；按 plan 只做描述性，不执行 5000 次置换、不报显著性。",
        "graph": {
            "nodes": int(G.number_of_nodes()),
            "edges_multidigraph": int(G.number_of_edges()),
            "n_providers": len({e["provider"] for e in main_edges}),
            "n_receivers": len({e["receiver"] for e in main_edges}),
            "provider_list": sorted({e["provider"] for e in main_edges}),
            "receiver_list": sorted({e["receiver"] for e in main_edges}),
        },
        "edge_build": {
            "candidate_pairs_with_both_sides": candidates,
            "main_edges_receiver_identifiable": len(main_edges),
            "edges_in_window": len(in_window),
            "own_path_edges_same_group": len(own_path),
            "independent_edges_in_window": len(independent),
            "unknown_direction_pairs": int(sum(1 for e in events if e["project_id"] in PILOT and bool(e.get("provider_org_name")) != bool(e.get("receiver_org_name")))),
            "receiver_unidentifiable_pairs": int(sum(1 for e in edges if e["receiver_unidentifiable"])),
            "before_window_edges": [e["event_id"] for e in main_edges if not e["in_window"]],
        },
        "functions": {
            "edge_function_primary_counts": {f: sum(1 for e in main_edges if e["function_primary"] == f) for f in ["F_EDIT", "F_ASSET", "F_OPS", "F_CONTENT", "F_TRAINING", "F_UNKNOWN"]},
            "note": "功能由引句+notes+event_type 关键词按 plan priority 顺序唯一归属；无法判定的记 F_UNKNOWN 并单列",
        },
        "snapshots": snapshots,
        "snapshots_note": "11 个完整季（2024Q1—2026Q3）；n_edges_stock 为当期运行边存量；每季边数均 <20，故 HHI/effective 只列数值不作解释",
        "estimates": {
            "HHI_2026Q3": next((s["HHI"] for s in snapshots if s["quarter"] == "2026Q3"), None),
            "effective_suppliers_2026Q3": next((s["effective_suppliers"] for s in snapshots if s["quarter"] == "2026Q3"), None),
            "C_trend": None,
            "C_trend_reason": "DG-F4-1b：无快照达推断门槛，按要求不报趋势斜率（C-F4-1 不成立）",
            "permutation_test": None,
            "permutation_reason": "plan inference 要求快照级 n≥20 边才报；本数据全部 <20，置换检验未执行（不是执行后无结果）",
        },
        "min_acceptance": {
            "total_edges_gte100": False,
            "two_snapshots_gte20_edges_gte3_providers": False,
            "fixed_nodes_gte20": False,
            "met": False,
        },
        "deg_rules_triggered": dg,
        "competing_explanations_status": {
            "CE-F4-1 自述偏差": "reported（边全部来自媒体自述，无采购/合同/工商证据）",
            "CE-F4-2 集团内供给": "reported（own_path 单列，不计独立供给）",
            "CE-F4-3 群体接收方": "reported（不可辨识对单列，不进主图）",
            "CE-F4-4 覆盖漂移": "reported（分母应为当期可观测供给方，本轮无供给方覆盖数据，未校正）",
        },
        "limitations": [
            "小试 63 篇只覆盖 6 项目，跨机构供受边几乎不可见：可辨识边全部为传播大脑同集团内（潮新闻）或 2023 年窗口外的百度→广州日报。",
            "67 个媒体供应商/集团无法从 media 表恢复控制关系（Q4 已知），所以『独立供给方』只能按字面名称计数。",
            "HHI 等指标在 1—3 条边时无统计意义，本轮只验证管线可算。",
        ],
        "cannot_enter_paper": [
            "HHI / effective_suppliers / k_i 的任何趋势或比较结论不得进正文。",
            "不得声称『供给集中于少数技术公司』或『网络收缩』。",
            "不得报告置换检验 p 值（未执行）。",
        ],
        "edges": edges,
    }
    out = OUT / "minimal.json"
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    print(json.dumps({"out": str(out.relative_to(ROOT)), "nodes": result["graph"]["nodes"], "edges": result["graph"]["edges_multidigraph"], "main_edges": len(main_edges), "in_window": len(in_window), "dg": [d["rule"] for d in dg]}, ensure_ascii=False, indent=1, default=str))


if __name__ == "__main__":
    main()
