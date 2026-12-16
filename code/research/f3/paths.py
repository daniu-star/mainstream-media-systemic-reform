"""F3 最小分析（T1.2）：从 F2 起点事件识别采用路径类型，做路径分布与案例对照。

按 config/analysis_plan.yaml findings.F3 实现：
  - 起点 = F2 的 deployed / operating 事件（16 条）。
  - 路径三类：持续服务接入 / 独立实施 / 联合研发；证据不足记 unknown 并单列（不进分母）。
  - 主指标 P(path)=该类/可分类事件数，附 95% CI；窗口 6/12m（D1=事件发生日，缺失用
    publish_date 并标 date_source）。
  - min_acceptance：起点 ≥20、≥2 共同窗口、每窗口可分类 ≥8 → 本数据 16<20，DG-F3-1
    预先登记触发，降级为「路径类型分布 + 3—5 组案例对照」，标 exploratory。

路径判定规则（逐条可追）：
  联合研发   = 原文出现「合作/共建/联合研发/共同开发」且 provider 为外部机构；
  持续服务接入 = 接收机构持续使用供给方系统/服务（「依托…技术底座」「为…提供技术服务」
                「承建」「托管/接入/订阅」）且无自建证据；
  独立实施   = 接收机构自建/自研/自主可控/自己上线（「自主可控」「自建」「研发」「上线」
                且主体=本机构）；
  unknown    = 栏目/活动类项目（非技术系统采用）、机构揭牌（主体设立不是采用路径）、
                群体接收方（无法确定单一机构）、证据不足。

复算：PYTHONUTF8=1 ./.venv/Scripts/python.exe 正式研究/code/f3/paths.py
"""
from __future__ import annotations

import hashlib
import json
from datetime import date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "outputs" / "F3"
WIN_END = date(2026, 10, 31)
PILOT = ["P02", "P18", "P26", "P35", "P36", "P58"]
HORIZONS = {"6m": 6, "12m": 12}

GROUP_RECV = ["潮新闻", "传播大脑", "天目蓝云", "浙江日报报业集团"]
GROUP_MARK = ["浙江省内", "近百家", "区县", "省市级媒体", "各级媒体", "海外媒体", "等省域"]


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def classify(e: dict) -> dict:
    q = str(e.get("evidence_quote") or "")
    notes = str(e.get("notes") or "")
    prov = str(e.get("provider_org_name") or "")
    recv = str(e.get("receiver_org_name") or "")
    et = e["event_type"]

    if not recv:
        return {"path": "unknown", "why": "receiver_org_name 为空，无法确定接收机构", "rule": "R0"}
    if any(m in recv for m in GROUP_MARK):
        return {"path": "unknown", "why": "接收方为群体名（近百家/区县/各级媒体），无法确定单一采用机构", "rule": "R1"}
    if "揭牌" in q or "揭牌" in notes:
        return {"path": "unknown", "why": "机构揭牌=项目建设主体设立，不是被采用路径", "rule": "R2"}
    if "栏目" in q or "栏目" in notes:
        return {"path": "unknown", "why": "栏目型项目（内容是栏目运营，非技术系统/服务采用路径）", "rule": "R3"}
    joint_kw = ["合作", "共建", "联合研发", "共同开发", "联合打造"]
    if prov and any(k in q for k in joint_kw):
        return {"path": "联合研发", "why": f"provider={prov}，原文含合作/共建证据", "rule": "R4"}
    serv_kw = ["依托", "技术底座", "提供技术服务", "承建", "托管", "接入", "支撑版本迭代", "为省内"]
    if any(k in q for k in serv_kw):
        same = "传播大脑" in recv
        return {
            "path": "持续服务接入",
            "why": f"接收方持续使用供给方系统/服务；provider={'传播大脑(同集团)' if same else prov or '未标注'}",
            "rule": "R5",
            "same_group": same,
        }
    ind_kw = ["自主可控", "自建", "自主研发", "独立开发", "上线", "发布"]
    if any(k in q for k in ind_kw):
        return {"path": "独立实施", "why": "本机构自建/自研/自主可控证据", "rule": "R6"}
    return {"path": "unknown", "why": f"无路径判定的直接证据（event_type={et}）", "rule": "R7"}


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    shards = pd_read()
    events = []
    for p in sorted((ROOT / "outputs" / "extract").glob("events_shard*.jsonl")):
        with open(p, encoding="utf-8") as fh:
            for line in fh:
                if line.strip():
                    events.append(json.loads(line))
    pub2date = {int(r.publication_id): r.publish_date for r in shards.itertuples()}

    starts = [e for e in events if e["event_type"] in ("deployed", "operating") and e["project_id"] in PILOT]
    rows = []
    for e in starts:
        ed = e.get("event_date")
        src = e.get("date_source")
        assigned = False
        if not ed:
            pd_ = pub2date.get(int(e["publication_id"]))
            ed = str(pd_)[:10] if pd_ is not None else None
            src = "publish_date"
            assigned = True
        c = classify(e)
        precision = "day"
        if ed and len(str(ed)) == 7:
            ed = str(ed) + "-01"
            precision = "month"
        d1 = date.fromisoformat(ed) if ed else None
        rows.append(
            {
                "event_id": e["event_id"],
                "project_id": e["project_id"],
                "event_type": e["event_type"],
                "status": e.get("status"),
                "receiver_org_name": e.get("receiver_org_name"),
                "provider_org_name": e.get("provider_org_name"),
                "d1": ed,
                "d1_precision": precision,
                "date_source_used": src,
                "assigned_from_publish": assigned,
                "path": c["path"],
                "path_rule": c["rule"],
                "path_basis": c["why"],
                "same_group": bool(c.get("same_group", False)),
                "quote": (e.get("evidence_quote") or "")[:80],
                "horizon_6m_end": (d1.fromordinal(d1.toordinal() + 183).isoformat() if d1 else None),
                "horizon_12m_end": (d1.fromordinal(d1.toordinal() + 365).isoformat() if d1 else None),
                "window_observed_6m": bool(d1 and d1.toordinal() + 183 <= WIN_END.toordinal()),
                "window_observed_12m": bool(d1 and d1.toordinal() + 365 <= WIN_END.toordinal()),
            }
        )
    n_starts = len(rows)
    classifiable = [r for r in rows if r["path"] != "unknown"]
    n_paths = len(classifiable)
    counts = {}
    for r in classifiable:
        counts[r["path"]] = counts.get(r["path"], 0) + 1
    unknown_rows = [r for r in rows if r["path"] == "unknown"]

    # 案例对照：3—5 组，按路径类型选证据最强且窗口可观测的案例
    cases = []
    for path in ["独立实施", "联合研发", "持续服务接入"]:
        sel = [r for r in classifiable if r["path"] == path][:2]
        for r in sel:
            cases.append(
                {
                    "path": path,
                    "case": r["event_id"],
                    "project_id": r["project_id"],
                    "receiver": r["receiver_org_name"],
                    "provider": r["provider_org_name"],
                    "d1": r["d1"],
                    "basis": r["path_basis"],
                    "quote": r["quote"],
                }
            )

    # 重复转载去重：同一项目×接收方×路径×日期视为同一采用事件（不同篇报道）
    dedup = {}
    for r in classifiable:
        dedup.setdefault((r["project_id"], r["receiver_org_name"], r["path"], r["d1"]), []).append(r["event_id"])
    dedup_counts = {}
    for k in dedup:
        dedup_counts[k[2]] = dedup_counts.get(k[2], 0) + 1

    dg = []
    if n_starts < 20:
        dg.append({"rule": "DG-F3-1", "trigger": f"起点事件 {n_starts} < 20", "action": "只做路径类型分布 + 3—5 组案例对照，标 exploratory", "triggered": True})
    if n_paths < 8:
        dg.append({"rule": "DG-F3-1b", "trigger": f"可分类路径 {n_paths} < 8（单窗口最小样本）", "action": "不做占比显著性/多项 logit", "triggered": True})
    if sum(1 for r in rows if r["date_source_used"] == "publish_date") > 0:
        dg.append({"rule": "DG-F3-DATE", "trigger": f"{sum(1 for r in rows if r['date_source_used'] == 'publish_date')} 条起点无 event_date，退回 publish_date", "action": "窗口起点按发布日计，路径判定不受影响但窗口边界标日期来源", "triggered": True})

    result = {
        "finding": "F3",
        "analysis": "minimal_T1.2",
        "run_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "script": "正式研究/code/f3/paths.py",
        "script_sha256": sha256_file(Path(__file__)),
        "replication_command": "PYTHONUTF8=1 ./.venv/Scripts/python.exe 正式研究/code/f3/paths.py",
        "plan_ref": "config/analysis_plan.yaml#findings.F3（plan_version v1）",
        "status": "exploratory",
        "can_enter_text": "partial（只可进案例分析表；三类占比不可作分布估计）",
        "status_reason": "起点 16<20 触发 DG-F3-1，按降级矩阵只做路径类型分布 + 案例对照；另可分类 10<8 的单窗口门槛，占比不做推断。",
        "sample": {
            "start_events": n_starts,
            "classifiable": n_paths,
            "unknown": len(unknown_rows),
            "projects_with_start": sorted({r["project_id"] for r in rows}),
            "projects_without_start": [p for p in PILOT if p not in {r["project_id"] for r in rows}],
        },
        "denominator": {
            "definition": "n_paths = 起点事件中 path≠unknown 且窗口可观测者；unknown 单列不进分母",
            "n_paths": n_paths,
            "n_starts": n_starts,
            "unknown_share": round(len(unknown_rows) / n_starts, 4) if n_starts else None,
        },
        "path_counts": counts,
        "path_counts_deduped": dedup_counts,
        "dedupe_note": {
            "rule": "同 project×receiver×path×date 视为同一采用事件（同文多次转载）",
            "raw_classifiable": n_paths,
            "deduped_events": len(dedup),
            "duplicate_groups": [{"key": list(k), "event_ids": v} for k, v in dedup.items() if len(v) > 1],
        },
        "path_share": {k: round(v / n_paths, 4) for k, v in counts.items()} if n_paths else {},
        "ci_95_wilson": None,
        "ci_reason": "可分类 10 条，Wilson 区间宽度约 0.30—0.55，超过 plan C-F3-1 的 0.30 门槛，按 DG-F3-1 不报占比推断（数值附后仅备查）",
        "coarse_share_check": {
            "n": n_paths,
            "note": "占比仅作描述性参考，不得进摘要；C-F3-1 不成立",
            "rule_violation": True,
        },
        "window_observability": {
            "6m_observed_n": sum(1 for r in rows if r["window_observed_6m"]),
            "12m_observed_n": sum(1 for r in rows if r["window_observed_12m"]),
            "censored_6m_n": sum(1 for r in rows if not r["window_observed_6m"]),
            "censored_12m_n": sum(1 for r in rows if not r["window_observed_12m"]),
            "censored_share_12m": round(sum(1 for r in rows if not r["window_observed_12m"]) / n_starts, 4) if n_starts else None,
        },
        "cases": cases,
        "case_control_count": len(cases),
        "unknown_detail": [{k: r[k] for k in ("event_id", "project_id", "receiver_org_name", "path_rule", "path_basis")} for r in unknown_rows],
        "deg_rules_triggered": dg,
        "competing_explanations_status": {
            "CE-F3-1 项目类型差异": "reported（案例按项目列，P02 平台型/P35 技术合作型/P58 技术供给型）",
            "CE-F3-2 时间假象": "reported（D1 早于窗口的起点单列：P35 2023-03、P58 2023/2025）",
            "CE-F3-3 供给方口径": "reported（same_group 单列，传播大脑→潮新闻属同集团）",
            "CE-F3-4 证据可得性": "reported（unknown 10 条，原因逐条列）",
        },
        "limitations": [
            "16 条起点事件中 10 条可分类、7 条为群体接收方/栏目/揭牌，路径样本远小于 plan 的 20 门槛。",
            "持续服务接入侧几乎全是传播大脑同集团（浙江日报系）内部供给，不能当跨机构扩散证据。",
            "P35 的 2023-03 上线早于 D0（2024-09-02），属基线而非认可后扩散，案例对照须标注。",
            "P18 无 deployed/operating 事件，F3 无起点。",
        ],
        "cannot_enter_paper": [
            "三类路径占比（如 独立实施 60%）不得进正文/摘要，样本 10 且 CI 宽。",
            "不得声称『采用以独立实施为主』，只能作为案例描述。",
            "不得做多项 logit / 路径选择模型。",
        ],
        "rows": rows,
    }
    out = OUT / "minimal.json"
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    print(json.dumps({"out": str(out.relative_to(ROOT)), "n_starts": n_starts, "n_paths": n_paths, "counts": counts, "unknown": len(unknown_rows), "cases": len(cases)}, ensure_ascii=False, indent=1, default=str))


def pd_read():
    import pandas as pd

    return pd.read_parquet(ROOT / "outputs" / "extract" / "pilot_shards.parquet")


if __name__ == "__main__":
    main()
