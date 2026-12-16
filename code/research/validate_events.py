"""P1 事件抽取质量校验（T1.3 计算部分）。

功能：
1. 硬校验：每条事件的 body_text[start:end] == evidence_quote、枚举合法、event_id 唯一、publication_id 在池内；
2. 计数校验：summary_shard*.json 与 jsonl 实际计数一致；
3. 交叉复核一致率：12 篇双编码文档（review_shard 循环）上，
   - 文档级完全一致率（事件集合 == 空/非空 + event_type 多重集合相同）；
   - 正例一致率（双方都有事件时，event_type 集合的交集/并集，Jaccard）；
   - 阳性一致率（按 event_type 逐类计算的 presence 一致率）；
4. 单位成本：每千字分钟数（用 summary 的 runtime_minutes；缺失记 null）。

输出：outputs/validate/pilot_agreement.json、outputs/validate/pilot_agreement.md
"""
import json
from collections import Counter, defaultdict
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]
EX = ROOT / "outputs" / "extract"
VAL = ROOT / "outputs" / "validate"
VAL.mkdir(parents=True, exist_ok=True)

EVENT_TYPES = {
    "publicity", "learning", "intent", "signed", "deployed", "operating",
    "self_configured", "independent_redevelopment", "original_innovation",
    "onward_supply", "ended",
}
STATUS = {"planned", "reported_occurring", "reported_completed", "explicit_negative", "unknown"}
ADOPTION = {"full_system", "module", "content_cooperation", "training", "consulting", "none"}
REQUIRED = ["event_id", "publication_id", "project_id", "event_type", "status",
            "evidence_quote", "quote_char_start", "quote_char_end", "confidence"]


def load_jsonl(path: Path):
    rows = []
    if not path.exists():
        return rows
    for i, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        rows.append(json.loads(line))
    return rows


con = duckdb.connect()
pool = con.sql(
    f"select publication_id, shard, review_shard, body_text, body_len from "
    f"'{ (EX / 'pilot_shards.parquet').as_posix() }'"
).df()
body = dict(zip(pool.publication_id, pool.body_text))
shard_of = dict(zip(pool.publication_id, pool.shard))
review_of = dict(zip(pool.publication_id, pool.review_shard))
n_pool = len(pool)

files = {}
for s in (1, 2, 3):
    files[f"main{s}"] = EX / f"events_shard{s}.jsonl"
    files[f"review{s}"] = EX / f"review_shard{s}_by_shard{s}.jsonl"

events = {k: load_jsonl(v) for k, v in files.items()}

report = {"pool_docs": n_pool, "files": {}, "errors": [], "counts": {}, "agreement": {}}

# ---------- 1. 硬校验 ----------
seen_ids = Counter()
for key, rows in events.items():
    bad_quote = bad_enum = bad_adopt = missing = 0
    for r in rows:
        for f in REQUIRED:
            if f not in r:
                missing += 1
        seen_ids[r.get("event_id")] += 1
        if r.get("event_type") not in EVENT_TYPES or r.get("status") not in STATUS:
            bad_enum += 1
        am = r.get("adoption_mode") or []
        if not isinstance(am, list) or any(a not in ADOPTION for a in am):
            bad_adopt += 1
        bt = body.get(r.get("publication_id"))
        if bt is None:
            bad_quote += 1
            continue
        s, e = r.get("quote_char_start"), r.get("quote_char_end")
        if not isinstance(s, int) or not isinstance(e, int) or bt[s:e] != r.get("evidence_quote"):
            bad_quote += 1
    n = len(rows)
    report["files"][key] = {
        "n_events": n, "missing_fields": missing, "bad_enum": bad_enum,
        "bad_adoption_mode": bad_adopt, "quote_mismatch": bad_quote,
        "citation_hit_rate": round(1 - (bad_quote / n), 4) if n else None,
        "by_event_type": dict(Counter(r["event_type"] for r in rows)),
        "by_status": dict(Counter(r["status"] for r in rows)),
        "n_docs_with_events": len({r["publication_id"] for r in rows}),
    }
dups = {k: v for k, v in seen_ids.items() if v > 1}
report["duplicate_event_ids"] = dups
if dups:
    report["errors"].append(f"{len(dups)} 个重复 event_id")

# ---------- 2. 计数校验 ----------
for s in (1, 2, 3):
    sp = EX / f"summary_shard{s}.json"
    if not sp.exists():
        report["errors"].append(f"缺 summary_shard{s}.json")
        continue
    d = json.loads(sp.read_text(encoding="utf-8"))
    main = report["files"][f"main{s}"]
    ok = (d.get("n_events") == main["n_events"]
          and dict(d.get("by_event_type") or {}) == main["by_event_type"]
          and dict(d.get("by_status") or {}) == main["by_status"]
          and d.get("n_docs_read") == n_pool // 3 + (1 if s <= n_pool % 3 else 0))
    report["counts"][f"summary{s}_consistent"] = bool(ok)
    report["counts"][f"runtime_minutes{s}"] = d.get("runtime_minutes")
    report["counts"][f"n_docs_read{s}"] = d.get("n_docs_read")

# ---------- 3. 交叉复核一致率 ----------
# 循环关系：review_shard=k 的文档 = 主场 shard 的文档；复核由 k 号 Agent 做
# 即 review{k}_by_shard{k} 与 main{shard where review_shard==k} 可比
pairs = []
for review_shard in (1, 2, 3):
    primary = {s for s, rv in review_of.items() if rv == review_shard}
    prim_shards = {shard_of[p] for p in primary}
    assert len(prim_shards) == 1, (review_shard, prim_shards)
    prim_shard = prim_shards.pop()
    docs = sorted(primary)
    a = [r for r in events[f"main{prim_shard}"] if r["publication_id"] in set(docs)]
    b = [r for r in events[f"review{review_shard}"]]
    pairs.append((prim_shard, review_shard, docs, a, b))

by_doc = defaultdict(lambda: {"primary": set(), "review": set()})
for _pid, _rv in review_of.items():
    if _rv:
        by_doc[_pid]  # 预置：0 事件的复核文档也必须计入分母
for prim_shard, review_shard, docs, a, b in pairs:
    for r in a:
        by_doc[r["publication_id"]]["primary"].add(r["event_type"])
    for r in b:
        by_doc[r["publication_id"]]["review"].add(r["event_type"])

n_docs = len(by_doc)
exact = sum(1 for v in by_doc.values() if v["primary"] == v["review"])
both = [v for v in by_doc.values() if v["primary"] and v["review"]]
jac = [len(v["primary"] & v["review"]) / len(v["primary"] | v["review"]) for v in both]
presence = [1.0 if (bool(v["primary"]) == bool(v["review"])) else 0.0 for v in by_doc.values()]

report["agreement"] = {
    "n_double_coded_docs": n_docs,
    "doc_exact_match_rate": round(exact / n_docs, 4) if n_docs else None,
    "n_docs_both_positive": len(both),
    "positive_jaccard_mean": round(sum(jac) / len(jac), 4) if jac else None,
    "presence_agreement": round(sum(presence) / len(presence), 4) if presence else None,
    "per_doc": {
        str(pid): {"primary_types": sorted(v["primary"]), "review_types": sorted(v["review"])}
        for pid, v in by_doc.items()
    },
}

# ---------- 4. 单位成本 ----------
chars_total = int(pool.body_len.sum())
main_events = sum(report["files"][f"main{s}"]["n_events"] for s in (1, 2, 3))
rt = [report["counts"].get(f"runtime_minutes{s}") for s in (1, 2, 3)]
rt_ok = [x for x in rt if isinstance(x, (int, float))]
report["cost"] = {
    "pool_chars": chars_total,
    "main_events": main_events,
    "events_per_10k_chars": round(main_events / (chars_total / 10000), 2),
    "runtime_minutes_by_shard": rt,
    "minutes_per_10k_chars": round(sum(rt_ok) / (chars_total / 10000) * (len(rt_ok) / 3), 3) if rt_ok else None,
}

(VAL / "pilot_agreement.json").write_text(
    json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
)

# ---------- markdown ----------
lines = ["# P1 小试：事件抽取质量与一致率报告", "",
         f"- 文档池：{n_pool} 篇 / {chars_total:,} 字",
         f"- 硬错误：{len(report['errors']) or '无'}", ""]
lines += ["## 1. 分文件硬校验", "",
          "| 文件 | 事件数 | 引证命中率 | 枚举错误 | 缺字段 | 有事件文档 |",
          "| --- | --- | --- | --- | --- | --- |"]
for k, v in report["files"].items():
    lines.append(f"| {k} | {v['n_events']} | {v['citation_hit_rate']} | {v['bad_enum']} | {v['missing_fields']} | {v['n_docs_with_events']} |")
lines += ["", "## 2. 交叉复核一致率（12 篇双编码）", "",
          f"- 文档级完全一致率：**{report['agreement']['doc_exact_match_rate']}**",
          f"- 正例 Jaccard 均值：**{report['agreement']['positive_jaccard_mean']}**（双方都抽出事件的 {report['agreement']['n_docs_both_positive']} 篇）",
          f"- 存在性一致率：{report['agreement']['presence_agreement']}", "",
          "| publication_id | 主场 event_type | 复核 event_type |", "| --- | --- | --- |"]
for pid, v in report["agreement"]["per_doc"].items():
    lines.append(f"| {pid} | {', '.join(v['primary_types']) or '—'} | {', '.join(v['review_types']) or '—'} |")
lines += ["", "## 3. 单位成本", "", f"```json\n{json.dumps(report['cost'], ensure_ascii=False, indent=2)}\n```", "",
          "## 4. 结论阈值", "",
          f"- 引证命中率 = 1.0 硬门槛：{'达标' if all(v['citation_hit_rate'] == 1.0 for v in report['files'].values()) else '**未达标**'}",
          f"- 正例一致率 ≥0.80 可用单一主抽取：{'达标' if (report['agreement']['positive_jaccard_mean'] or 0) >= 0.8 else '未达标 → G1 须改三取二口径'}"]
(VAL / "pilot_agreement.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

print(json.dumps({k: report[k] for k in ("errors", "counts", "agreement", "cost")}, ensure_ascii=False, indent=2)[:4000])
print("\n--- files ---")
for k, v in report["files"].items():
    print(k, v["n_events"], "hit", v["citation_hit_rate"], v["by_event_type"])
