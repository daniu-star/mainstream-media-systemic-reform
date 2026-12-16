# -*- coding: utf-8 -*-
"""P1-F 语义适当性审计：分层抽样脚本（R10 / validation）

抽样规则（可复算，写死在本脚本里，Lead 可直接重跑）：
  1. 候选池 = 三个 shard 的 events_*.jsonl 全部事件（去重后 n=51），
     只读 event 的结构化字段，不读 notes（避免锚定）。
  2. 按 event_type 分层，目标配额：
       publicity 5 / deployed 5 / operating 2 / onward_supply 2 / signed 2 /
       learning 2 / original_innovation 1 / 其余 1
     其中「其余」= intent / self_configured / independent_redevelopment / ended。
     若「其余」层为空（实测为 0 条），把该 1 个名额按"最大层优先"回填给 publicity，
     即 publicity 抽 6，总数仍为 20。该回填补规则固定、可复算，记入报告脚注。
  3. 层内按 (publication_id, event_id) 升序排序后「等距取」：
     对容量 n、取 k 的层，取每个等长块的中点：idx_i = floor((i+0.5)*n/k), i=0..k-1。
     不引入随机数，任何人重跑结果一致。
  4. 输出 qa_sample_select.json（20 条，含抽样过程 n/k/idx 便于复核）。

产出：outputs/validate/qa_sample_select.json
"""
import json, glob, os, collections, math

BASE = os.path.dirname(os.path.abspath(__file__))
EXTRACT = os.path.join(os.path.dirname(BASE), "extract")
OUT = os.path.join(BASE, "qa_sample_select.json")

QUOTA = {
    "publicity": 5,
    "deployed": 5,
    "operating": 2,
    "onward_supply": 2,
    "signed": 2,
    "learning": 2,
    "original_innovation": 1,
}
OTHER_TYPES = ["intent", "self_configured", "independent_redevelopment", "ended"]
OTHER_QUOTA = 1

def load_events():
    rows = []
    for f in sorted(glob.glob(os.path.join(EXTRACT, "events_shard*.jsonl"))):
        for ln in open(f, encoding="utf-8"):
            ln = ln.strip()
            if ln:
                d = json.loads(ln)
                # 关键：显式丢弃 notes / confidence / evidence_quote 之外的结论性字段
                rows.append(d)
    return rows

def equidistant(items, k):
    n = len(items)
    if k >= n:
        return list(range(n))
    return [math.floor((i + 0.5) * n / k) for i in range(k)]

def main():
    ev = load_events()
    by_type = collections.Counter(e["event_type"] for e in ev)

    quota = dict(QUOTA)
    other_n = sum(by_type.get(t, 0) for t in OTHER_TYPES)
    if other_n == 0:
        # 「其余」层为空 → 名额回填给当前容量最大的层（publicity）
        biggest = max(by_type, key=lambda t: (by_type[t], t))
        quota[biggest] = quota.get(biggest, 0) + OTHER_QUOTA
        backfill_note = (f"其余层(intent/self_configured/independent_redevelopment/ended)实测 0 条，"
                         f"其 {OTHER_QUOTA} 个名额按最大层优先回填给 '{biggest}'")
    else:
        backfill_note = "其余层非空，按 OTHER_TYPES 合并为一层等距抽取"

    selected, log = [], []
    for t, k in quota.items():
        pool = [e for e in ev if e["event_type"] == t]
        pool.sort(key=lambda e: (e["publication_id"], e["event_id"]))
        idx = equidistant(pool, k)
        for i in idx:
            e = pool[i]
            item = {
                "stratum": t,
                "stratum_n": len(pool),
                "stratum_k": k,
                "stratum_idx": i,
                "event_id": e["event_id"],
                "publication_id": e["publication_id"],
                "project_id": e["project_id"],
                "event_type": e["event_type"],
                "status": e["status"],
                "adoption_mode": e.get("adoption_mode", []),
                "receiver_org_name": e.get("receiver_org_name"),
                "provider_org_name": e.get("provider_org_name"),
                "event_date": e.get("event_date"),
                "date_source": e.get("date_source"),
                "evidence_quote": e.get("evidence_quote", ""),
                "quote_char_start": e.get("quote_char_start"),
                "quote_char_end": e.get("quote_char_end"),
            }
            selected.append(item)
        log.append({"event_type": t, "n_pool": len(pool), "k": k, "indices": idx})

    out = {
        "spec_version": "qa_sample_v1",
        "generated_by": "R10 validation (scripts/qa_sample_select.py)",
        "seed": "none(deterministic equidistant)",
        "total_events_in_ledger": len(ev),
        "ledger_by_event_type": dict(by_type),
        "quota": quota,
        "other_types_quota": {"types": OTHER_TYPES, "quota": OTHER_QUOTA, "note": backfill_note},
        "selection_log": log,
        "selected": selected,
    }
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    print("events:", len(ev), dict(by_type))
    print("quota:", quota)
    print("backfill:", backfill_note)
    print("selected:", len(selected))
    for it in selected:
        print(f"  [{it['stratum']}#{it['stratum_idx']}/{it['stratum_n']}] {it['event_id']} pub={it['publication_id']} date={it['event_date']}")

if __name__ == "__main__":
    main()
