"""F1 最小分析（T1.2）：项目层「提及持久率」探路值，不是 R_t。

为什么不是 R_t：
  analysis_plan.yaml 的 F1 主指标是 D_t = R_成果(t) − R_实施(t)，其配对单元是
  source_knowledge_item × target_report_version，需要知识项级的「成果型/实施型」二分
  与「目标文本是否保留同一实质知识单元」的文本核对。本轮（P1）这条链没有做：
  事件账本只到「项目—文档」层，没有 item_id，也没有 type 标签。因此本脚本只能算
  项目名在后续文档中的持续出现（mention persistence），记作 R_mention_t，状态
  exploratory，不得进摘要，不得冒充 R_t 或 D。

实现（严格按 plan F1 的窗口/分母精神，指标降级）：
  - 源端：事件账本中 event_type=publicity 的披露事件；T0 = 该披露所在文档的
    publish_date（plan F1 window.reference 即「源报道发布日期」）。
  - 目标端：retrieval_log_v2 主口径（in_main_caliber=True）中同一 project_id 的
    alias / project_name 命中文档，publish_date > T0，按 publication_id 去重。
  - 四个 bin 与 plan F1 window.bins 一致：0-30 / 31-90 / 91-180 / 181-365 日历日；
    右截尾 2026-10-31；T0 + bin_end > 2026-10-31 的 bin 记为删失，不进分母
    （对应 plan denominator.excluded 的 not_observable 处理）。
  - 分母 known_disclosed_t = 该 bin 可完整观测的源披露事件数；分子 retained_t =
    其中在 bin 内至少出现 1 篇后续指称文档的源事件数。
  - 项目等权：R_bin = mean_p( retained_p / known_p )，只计 known_p>0 的项目；
    CI 用项目簇 bootstrap（本轮按 T1.2 指令 500 次，plan 冻结值为 2000）。

复算：PYTHONUTF8=1 ./.venv/Scripts/python.exe 正式研究/code/f1/build_pairs.py
"""
from __future__ import annotations

import json
import hashlib
import random
from datetime import date, datetime
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "outputs" / "F1"
WIN_END = date(2026, 10, 31)
BINS = [("0-30d", 0, 30), ("31-90d", 31, 90), ("91-180d", 91, 180), ("181-365d", 181, 365)]
N_BOOT = 500
SEED = 20260902


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def parse_date(v) -> date | None:
    if v is None:
        return None
    if isinstance(v, date) and not isinstance(v, datetime):
        return v
    s = str(v).strip()
    if not s or s in {"None", "NaT", "nan"}:
        return None
    try:
        return datetime.fromisoformat(s).date()
    except ValueError:
        try:
            return datetime.strptime(s[:10], "%Y-%m-%d").date()
        except ValueError:
            return None


def load_events() -> list[dict]:
    rows = []
    for p in sorted((ROOT / "outputs" / "extract").glob("events_shard*.jsonl")):
        with open(p, encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if line:
                    rows.append(json.loads(line))
    return rows


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    shards = pd.read_parquet(ROOT / "outputs" / "extract" / "pilot_shards.parquet")
    pub2date = {
        int(r.publication_id): parse_date(r.publish_date) for r in shards.itertuples()
    }
    pub2dup = {}
    log = pd.read_parquet(ROOT / "outputs" / "staged" / "retrieval_log_v2.parquet")
    for r in log.itertuples():
        if pd.notna(r.dup_cluster):
            pub2dup[int(r.publication_id)] = str(r.dup_cluster)

    events = load_events()
    for e in events:
        e["_pub"] = int(e["publication_id"])

    # ---- 源端：publicity 披露事件，T0 = 披露文档 publish_date
    sources = [e for e in events if e["event_type"] == "publicity"]
    src_rows = []
    for e in sources:
        t0 = pub2date.get(e["_pub"])
        if t0 is None:
            t0 = parse_date(e.get("event_date"))
        if t0 is None:
            continue
        src_rows.append(
            {
                "event_id": e["event_id"],
                "project_id": e["project_id"],
                "publication_id": e["_pub"],
                "t0": t0,
                "dup_cluster": pub2dup.get(e["_pub"]),
            }
        )
    src_df = pd.DataFrame(src_rows)

    # 去重口径：同 content 近重复簇内取最早披露（plan F1 copy_rule 精神：转载不重复计源）
    src_df["source_key"] = src_df.apply(
        lambda r: (r.project_id, r.dup_cluster or f"pub{r.publication_id}"), axis=1
    )
    src_dedup = (
        src_df.sort_values("t0").drop_duplicates(subset=["source_key"], keep="first").copy()
    )

    # ---- 目标端：主口径 alias/project_name 命中文档
    tgt = log[(log.in_main_caliber) & (log.match_type.isin(["alias", "project_name"]))].copy()
    tgt["publish_date"] = pd.to_datetime(tgt["publish_date"]).dt.date
    tgt = tgt[["publication_id", "project_id", "publish_date", "match_type"]].drop_duplicates()

    per_project = {}
    all_bins = {}
    for pid, g in src_dedup.groupby("project_id"):
        t = tgt[tgt.project_id == pid]
        rows = {"project_id": pid, "n_sources": int(len(g)), "bins": {}}
        for label, a, b in BINS:
            known = g[g.t0.apply(lambda d: d.toordinal() + b <= WIN_END.toordinal())]
            retained = 0
            n_target_docs = 0
            for r in known.itertuples():
                lo = r.t0.toordinal() + a
                hi = r.t0.toordinal() + b
                docs = t[
                    (t.publish_date.apply(lambda d: lo <= d.toordinal() <= hi))
                    & (t.publication_id != r.publication_id)
                ]
                if len(docs):
                    retained += 1
                    n_target_docs += int(docs.publication_id.nunique())
            rows["bins"][label] = {
                "known_disclosed": int(len(known)),
                "retained": int(retained),
                "n_target_docs": int(n_target_docs),
                "R": (retained / len(known)) if len(known) else None,
            }
            all_bins.setdefault(label, []).append(
                (int(len(known)), int(retained))
            )
        # 0-365 累计（只计 365 天窗口完整可观测的源）
        known365 = g[g.t0.apply(lambda d: d.toordinal() + 365 <= WIN_END.toordinal())]
        ret365 = 0
        for r in known365.itertuples():
            docs = t[
                (t.publish_date.apply(lambda d: r.t0.toordinal() < d.toordinal() <= r.t0.toordinal() + 365))
                & (t.publication_id != r.publication_id)
            ]
            if len(docs):
                ret365 += 1
        rows["R_0_365"] = {
            "known_disclosed": int(len(known365)),
            "retained": int(ret365),
            "R": (ret365 / len(known365)) if len(known365) else None,
        }
        per_project[pid] = rows

    def pooled(values: dict[str, dict]) -> dict:
        out = {}
        for label in [b[0] for b in BINS]:
            pairs = [(v["bins"][label]["known_disclosed"], v["bins"][label]["retained"]) for v in values.values()]
            pairs = [(k, r) for k, r in pairs if k > 0]
            if not pairs:
                out[label] = {"N": 0, "n_projects": 0, "R": None, "ci95": None}
                continue
            r = sum(rr / k for k, rr in pairs) / len(pairs)
            rng = random.Random(SEED)
            boot = []
            for _ in range(N_BOOT):
                sample = [pairs[rng.randrange(len(pairs))] for _ in pairs]
                boot.append(sum(rr / k for k, rr in sample) / len(sample))
            boot.sort()
            out[label] = {
                "N": sum(k for k, _ in pairs),
                "n_projects": len(pairs),
                "R": round(r, 6),
                "ci95": [round(boot[int(0.025 * N_BOOT)], 6), round(boot[int(0.975 * N_BOOT) - 1], 6)],
            }
        pairs = [(v["R_0_365"]["known_disclosed"], v["R_0_365"]["retained"]) for v in values.values()]
        pairs = [(k, r) for k, r in pairs if k > 0]
        if pairs:
            r = sum(rr / k for k, rr in pairs) / len(pairs)
            out["0-365d"] = {"N": sum(k for k, _ in pairs), "n_projects": len(pairs), "R": round(r, 6)}
        else:
            out["0-365d"] = {"N": 0, "n_projects": 0, "R": None}
        return out

    pooled_bins = pooled(per_project)

    # ---- 门禁：DG-F1-1（任一 bin N_t < 30 或项目 < 5）
    dg = []
    for label in [b[0] for b in BINS]:
        v = pooled_bins[label]
        if v["N"] < 30 or v["n_projects"] < 5:
            dg.append(
                {
                    "rule": "DG-F1-1",
                    "bin": label,
                    "trigger": f"N_t={v['N']}<30 或 n_projects={v['n_projects']}<5",
                    "action": "该 bin 不估 D；只报 R_mention 与分母",
                }
            )

    result = {
        "finding": "F1",
        "analysis": "minimal_T1.2",
        "run_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "script": "正式研究/code/f1/build_pairs.py",
        "script_sha256": sha256_file(Path(__file__)),
        "replication_command": "PYTHONUTF8=1 ./.venv/Scripts/python.exe 正式研究/code/f1/build_pairs.py",
        "plan_ref": "config/analysis_plan.yaml#findings.F1 (plan_version v1, sha256 9af556e9…b39de6)",
        "status": "exploratory",
        "can_enter_text": False,
        "why_not_canonical": [
            "知识项在数据中不存在 item_id：事件账本只到「项目—文档」层，plan F1 unit 的 source_knowledge_item × target_report_version 未建立。",
            "成果型/实施型二分未做：plan F1 pairing_rules.type_rule 需要知识项级 type 标签，本轮没有任何 type 字段，因此 D_t 与 R_成果/R_实施 都不可估。",
            "「保留同一实质知识单元」需要逐字/可核对改写的文本核对；本轮只观测到『项目名在后续文档中出现』，属提及持久（mention persistence），不是知识保留（retention）。",
        ],
        "metric_note": {
            "reported_estimand": "R_mention_t（项目名提及持久率，项目等权）",
            "canonical_estimand": "R_t = retained_t / known_disclosed_t（知识单元保留率）与 D_t = R_成果(t) − R_实施(t)",
            "relation": "R_mention 是 R_t 的弱代理（仅有指称、无知识内容核对），只可用于判断『配对链是否跑得通』，不可作证据。",
        },
        "input": {
            "events": sorted(str(p.relative_to(ROOT)) for p in (ROOT / "outputs" / "extract").glob("events_shard*.jsonl")),
            "events_sha256": {p.name: sha256_file(p) for p in sorted((ROOT / "outputs" / "extract").glob("events_shard*.jsonl"))},
            "pilot_shards": "outputs/extract/pilot_shards.parquet",
            "retrieval_log": "outputs/staged/retrieval_log_v2.parquet",
            "caliber": "in_main_caliber=True（精选别名+排除锚点自证 1951603）",
        },
        "n": {
            "publicity_events_raw": int(len(src_df)),
            "publicity_events_source_dedup": int(len(src_dedup)),
            "projects_with_source": int(src_dedup.project_id.nunique()),
            "source_doc_dedup_rule": "同 project 内按 retrieval_log dup_cluster 取最早披露，避免同内容转载重复计源",
        },
        "sources_per_project": {
            pid: int(len(g)) for pid, g in src_dedup.groupby("project_id")
        },
        "bins": {label: pooled_bins[label] for label in [b[0] for b in BINS]},
        "R_0_365": pooled_bins["0-365d"],
        "per_project": {
            pid: {
                "n_sources": v["n_sources"],
                "bins": v["bins"],
                "R_0_365": v["R_0_365"],
            }
            for pid, v in per_project.items()
        },
        "D_t": {
            "value": None,
            "reason": "成果型/实施型二分未做（无 item 级 type 标签），D_t 不可识别；本轮报 null 而非 0。",
            "bootstrap": f"项目簇 {N_BOOT} 次仅用于 R_mention 的 CI；plan 冻结值 2000 次，本轮按 T1.2 指令 500 次。",
        },
        "deg_rules_triggered": dg,
        "min_acceptance": {
            "plan": "N_t ≥30 且 ≥5 项目、成果/实施两型各 ≥10 三元组、≥2 bin 可估 D",
            "met": False,
            "why": "无 type 标签 → 两型三元组数为 0；D 不可估。只剩 R_mention 的通道检查。",
        },
        "competing_explanations_status": {
            "CE-F1-1 篇幅压缩": "not_testable（无目标/源长度比与匹配样本）",
            "CE-F1-2 时效衰减": "partially_controlled（每个 bin 内比较，跨 bin 不比较）",
            "CE-F1-3 选择性披露": "reported（每项目披露数见 sources_per_project）",
            "CE-F1-4 同文转载": "partially_controlled（源端按 dup_cluster 去重；目标端未去重，见 limitations）",
            "CE-F1-5 主题池偏差": "not_testable（本轮只用主口径 alias/项目名命中，未做全库配对敏感性）",
            "CE-F1-6 抽取语义误差": "reported（引证命中率 1.0，但无 item 级复核）",
        },
        "limitations": [
            "样本仅 6 项目 / 63 篇；源披露事件 21 条，去重后更少，N 远低于 plan 的 30/项目 5 门槛。",
            "目标文档只统计主口径 alias/project_name 命中，未做全库知识主题配对（plan CE-F1-5 的敏感性未做）。",
            "目标文档未按 dup_cluster 去重：retention 是 bin 内二值，重复转载影响有限，但 n_target_docs 偏高。",
            "T0 一律取披露文档 publish_date；事件账本 event_date 为更细的文中日期时未采用（避免与文档级窗口错位）。",
        ],
        "cannot_enter_paper": [
            "R_mention_t 的任一数值（含 CI）不得作为 F1 证据或进摘要。",
            "不得报告 D_t、不得称『成果型知识保留率更高』。",
        ],
    }
    out = OUT / "minimal.json"
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    print(json.dumps({"out": str(out.relative_to(ROOT)), "bins": result["bins"], "n_sources": result["n"], "deg": result["deg_rules_triggered"]}, ensure_ascii=False, indent=1, default=str))


if __name__ == "__main__":
    main()
