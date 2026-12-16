"""F4 边精度抽样（task-19 步骤 2 的抽样框）：从规则层"方向已定 + 去噪"的边里按供方分层抽 100 条。

- 抽样单位 = **去重后的 (供方, 接收机构) 对**（同一对的多篇报道只判一次，避免重复报道虚增样本）；
- 分层 = 每家供方 ≥5 条（不足 5 条的供方取全部，并在报告里注明）；
- 对每条抽中的边，取该对下"证据最好"的一行（confidence 高优先、receiver_distance 小优先），
  再回 documents.parquet 取该段所在整段（±300 字上下文）供逐条判读。

产出：`outputs/F4/edge_precision_sample.csv` + `outputs/F4/_edge_sample_context.txt`
"""
from __future__ import annotations

import json
from pathlib import Path

import duckdb
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "outputs" / "F4"
DOCS = ROOT / "outputs" / "staged" / "documents.parquet"
TARGET = 100
MIN_PER_PROVIDER = 5
SEED = 20261124


def clean_pool() -> pd.DataFrame:
    df = pd.read_parquet(OUT / "provider_edges_rules.parquet")
    k = df[(df.direction == "provider_to_receiver") & (df.noise_flag == "ok")].copy()
    return k


def pick_row_per_pair(k: pd.DataFrame) -> pd.DataFrame:
    conf_rank = {"high": 0, "medium": 1, "low": 2}
    k = k.assign(_conf=k.confidence.map(conf_rank).fillna(3),
                 _rd=k.receiver_distance.fillna(999))
    k = k.sort_values(["provider_key", "receiver_media_id", "_conf", "_rd", "publish_date", "publication_id"])
    return k.groupby(["provider_key", "receiver_media_id"], as_index=False).first()


def allocate(pairs_by_provider: dict[str, int], target: int, minimum: int) -> dict[str, int]:
    """按供方分层配额：每家先给 min(可抽数, minimum)，余额按可抽数比例最大余数分配。"""
    provs = sorted(pairs_by_provider)
    caps = {p: pairs_by_provider[p] for p in provs}
    alloc = {p: min(caps[p], minimum) for p in provs}
    remain = target - sum(alloc.values())
    if remain <= 0:
        # 超出目标时按配额比例削减（仅保留 ≥1）
        total = sum(alloc.values())
        return {p: max(1, int(alloc[p] * target / total)) for p in provs}
    open_caps = {p: caps[p] - alloc[p] for p in provs}
    while remain > 0 and any(v > 0 for v in open_caps.values()):
        base = sum(open_caps.values())
        granted = 0
        for p in provs:
            if open_caps[p] <= 0:
                continue
            want = remain * open_caps[p] / base
            take = min(int(want), open_caps[p])
            alloc[p] += take
            open_caps[p] -= take
            granted += take
        remain -= granted
        if granted == 0:
            # 最大余数补齐
            frac = sorted(((remain * open_caps[p] / max(1, sum(open_caps.values())), p)
                           for p in provs if open_caps[p] > 0), reverse=True)
            for _, p in frac[:remain]:
                alloc[p] += 1
                open_caps[p] -= 1
            remain = 0
    return alloc


def main() -> pd.DataFrame:
    k = clean_pool()
    picks = pick_row_per_pair(k)
    by_prov = picks.provider_key.value_counts().to_dict()
    alloc = allocate(by_prov, TARGET, MIN_PER_PROVIDER)
    samples = []
    for p, n in alloc.items():
        if n <= 0:
            continue
        g = picks[picks.provider_key == p].sort_values(["publish_date", "publication_id"])
        samples.append(g.sample(n=min(n, len(g)), random_state=SEED + hash(p) % 1000))
    s = pd.concat(samples, ignore_index=True)
    # 补足/裁剪到 TARGET（若配额因 caps 不足少于 100，从剩余对大池里随机补）
    if len(s) < TARGET:
        rest = picks[~picks.edge_id.isin(s.edge_id)]
        s = pd.concat([s, rest.sample(n=min(TARGET - len(s), len(rest)), random_state=SEED)], ignore_index=True)
    s = s.sort_values(["provider_key", "receiver_media_id"]).reset_index(drop=True)
    s["sample_idx"] = range(1, len(s) + 1)
    s["judged_correct"] = ""
    s["reason"] = ""
    s["judge_notes"] = ""

    # 取回整段上下文
    con = duckdb.connect()
    con.execute("SET threads=8; SET memory_limit='6GB'")
    ids = s.publication_id.astype("int64").tolist()
    docs = con.execute(
        f"SELECT publication_id, body_text FROM '{DOCS}' WHERE publication_id IN ({','.join(map(str, ids))})"
    ).df().set_index("publication_id")
    lines = []
    for r in s.itertuples():
        text = docs.body_text.get(r.publication_id) or ""
        cs, ce = int(r.quote_char_start), int(r.quote_char_end)
        ctx = text[max(0, cs - 140): min(len(text), ce + 180)].replace("\n", " ")
        lines.append(
            f"### [{r.sample_idx}] {r.edge_id} | {r.provider_name} | recv={r.receiver_org_name} "
            f"({r.receiver_resolution}) | {r.event_type}/{r.verb} | {r.publish_date} | {r.publisher_org_name}\n"
            f"title: {r.doc_title}\nquote: {r.evidence_quote}\nctx: {ctx}\n")
    (OUT / "_edge_sample_context.txt").write_text("\n".join(lines), encoding="utf-8")
    cand = s[["sample_idx", "edge_id", "provider_key", "provider_name", "receiver_media_id",
              "receiver_org_name", "receiver_resolution", "event_type", "verb", "publish_date",
              "publication_id", "publisher_org_name", "evidence_quote", "confidence",
              "judged_correct", "reason", "judge_notes"]]
    cand.to_csv(OUT / "edge_precision_sample.csv", index=False, encoding="utf-8-sig")
    stats = {
        "n_clean_rows": int(len(k)),
        "n_distinct_pairs": int(len(picks)),
        "n_sampled": int(len(s)),
        "sampled_by_provider": s.provider_key.value_counts().to_dict(),
        "pool_by_provider": by_prov,
        "sampled_pairs_unique": int(s[["provider_key", "receiver_media_id"]].drop_duplicates().shape[0]),
    }
    (OUT / "_edge_sample_stats.json").write_text(json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(stats, ensure_ascii=False, indent=2))
    return s


if __name__ == "__main__":
    main()
