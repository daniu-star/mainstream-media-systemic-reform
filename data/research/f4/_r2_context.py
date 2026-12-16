"""Dump context blocks for every R2 pair (all 61) so each edge can be judged by hand.

Run: cd 正式研究 && PYTHONUTF8=1 ../.venv/Scripts/python.exe outputs/F4/_r2_context.py
Writes outputs/F4/_r2_context.txt
"""
from __future__ import annotations

import json
from pathlib import Path

import duckdb
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "outputs" / "F4"
DOCS = ROOT / "outputs" / "staged" / "documents.parquet"

r2 = pd.read_parquet(OUT / "provider_edges_r2.parquet")
pairs = (r2.sort_values(["receiver_granularity", "publish_date"])
         .groupby(["provider_key", "receiver_media_id"], as_index=False).first())
pairs = pairs.sort_values(["provider_key", "receiver_org_name"]).reset_index(drop=True)
ids = pairs.publication_id.tolist()
con = duckdb.connect()
con.execute("SET threads=8; SET memory_limit='6GB'")
docs = con.execute(
    f"SELECT publication_id, title, body_text, media_id FROM '{DOCS}' "
    f"WHERE publication_id IN ({','.join(str(int(i)) for i in ids)})").df()
dmap = {r.publication_id: r for r in docs.itertuples(index=False)}

blocks = []
for i, r in pairs.iterrows():
    d = dmap.get(r.publication_id)
    body = (d.body_text if d is not None else "") or ""
    q = r.evidence_quote or ""
    pos = body.find(q[:60])
    if pos < 0:
        pos = body.find(q[:30])
    if pos < 0:
        pos = 0
    ctx = body[max(0, pos - 260):pos + len(q) + 260].replace("\n", " ")
    blocks.append(
        f"### [{i + 1}] {r.edge_id} | {r.provider_key}/{r.provider_name} | "
        f"recv={r.receiver_org_name} ({r.receiver_granularity}) | {r.event_type}/{r.verb} | "
        f"{r.publish_date} | 发布={r.publisher_org_name}\n"
        f"title: {d.title if d is not None else ''}\n"
        f"quote: {q}\nctx: {ctx}\n")
(OUT / "_r2_context.txt").write_text("\n".join(blocks), encoding="utf-8")
(OUT / "_r2_pairs_index.json").write_text(
    json.dumps([{"idx": i + 1, "provider": r.provider_key, "receiver": r.receiver_org_name,
                 "resolution": r.receiver_granularity, "publication_id": int(r.publication_id),
                 "edge_id": r.edge_id} for i, r in pairs.iterrows()],
               ensure_ascii=False, indent=1), encoding="utf-8")
print("wrote", len(blocks), "blocks ->", OUT / "_r2_context.txt")
