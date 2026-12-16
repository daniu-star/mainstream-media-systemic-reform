# -*- coding: utf-8 -*-
"""P2 Track A 抽取池与分片：主口径 614 篇 → 6 个 shard。

口径（冻结）：retrieval_log_v2.in_main_caliber == True（exact + alias risk∈{low,medium}，排除锚点 1951603）。
不改任何 staged 产物；只读 documents.parquet / retrieval_log_v2.parquet / projects.parquet。
"""
import json
from pathlib import Path

import duckdb
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
STAGED = ROOT / "outputs/staged"
OUT = ROOT / "outputs/extract"
N_SHARD = 6
EXCERPT = 6000

SUFFIX = ("报业传媒集团", "报业集团", "传媒集团", "广电传媒集团", "出版传媒集团", "传媒有限公司",
          "股份有限公司", "有限公司", "报社", "报业", "集团", "中心", "出版社", "电视台", "广播电视台")
ADOPT = "接入|上线|投入使用|正式运行|部署|启用|开通|采购|采用|签约|合作|共建|建成|挂牌|揭牌"


def unit_core(name):
    n = str(name).strip()
    for s in SUFFIX:
        if n.endswith(s) and len(n) - len(s) >= 4:
            return n[: -len(s)]
    return n


def main():
    con = duckdb.connect()
    con.execute("SET threads=8")
    con.execute("SET memory_limit='6GB'")

    proj = pd.read_parquet(STAGED / "projects.parquet")
    proj["unit_core"] = proj.applicant.map(unit_core)
    pmap = proj.set_index("project_id")[["project_name", "unit_core"]].to_dict("index")

    log = con.sql("""
        SELECT publication_id, project_id, media_id, official_name, match_type, alias_type,
               alias_risk, field, cooccur_ok, cluster_size, dup_cluster
        FROM 'outputs/staged/retrieval_log_v2.parquet'
        WHERE in_main_caliber
    """).df()

    docs = con.sql("""
        SELECT publication_id, media_id, title, publish_date, body_text, content_sha256,
               content_kind, text_kind
        FROM 'outputs/staged/documents.parquet'
        WHERE publication_id IN (SELECT DISTINCT publication_id
                                 FROM 'outputs/staged/retrieval_log_v2.parquet'
                                 WHERE in_main_caliber)
    """).df()
    con.close()

    docs["body_len"] = docs.body_text.fillna("").str.len()
    txt = docs.title.fillna("") + " " + docs.body_text.fillna("")

    # 项目聚合
    agg = log.groupby("publication_id").agg(
        official_name=("official_name", "first"),
        projects=("project_id", lambda s: sorted(set(s))),
        match_types=("match_type", lambda s: sorted(set(s))),
        alias_types=("alias_type", lambda s: sorted({x for x in s if isinstance(x, str)})),
        cooccur=("cooccur_ok", "max"),
        cluster_size=("cluster_size", "max"),
        dup_cluster=("dup_cluster", "first"),
    ).reset_index()

    tbl = docs.merge(agg, on="publication_id", how="left")
    tbl["n_projects"] = tbl.projects.map(len)
    tbl["dup_group_id"] = tbl.content_sha256.fillna("").str[:12]
    tbl["has_adoption_language"] = txt.str.contains(ADOPT, regex=True)
    tbl["body_excerpt"] = tbl.body_text.fillna("").str[:EXCERPT]
    tbl["truncated"] = tbl.body_len > EXCERPT

    # R2 口径标记（与 _alias_rules.py 同一 unit_core 逻辑）
    def r2_flag(row):
        t = (row.title or "") + " " + (row.body_text or "")
        return any(str(pmap.get(p, {}).get("unit_core", "")) in t for p in row.projects)

    tbl["in_r2"] = tbl.apply(r2_flag, axis=1)
    tbl["applicant_units"] = tbl.projects.map(
        lambda ps: sorted({str(pmap.get(p, {}).get("unit_core", "")) for p in ps} - {"", "nan"}))

    # 分片：按 publication_id 排序后轮转，附带按字数均衡的第二轮交换
    tbl = tbl.sort_values(["body_len"], ascending=False).reset_index(drop=True)
    tbl["shard"] = 0
    load = [0] * N_SHARD
    for i, r in tbl.iterrows():
        k = min(range(N_SHARD), key=lambda j: load[j])
        tbl.at[i, "shard"] = k + 1
        load[k] += int(r.body_len)

    cols = ["publication_id", "shard", "media_id", "official_name", "title", "publish_date",
            "body_len", "body_excerpt", "truncated", "projects", "n_projects", "applicant_units",
            "in_r2", "match_types", "alias_types", "cooccur", "has_adoption_language",
            "dup_group_id", "cluster_size", "content_kind", "text_kind"]
    out = tbl[cols].copy()
    for c in ("projects", "applicant_units", "match_types", "alias_types"):
        out[c] = out[c].map(lambda v: json.dumps(list(v) if isinstance(v, (list, set)) else v, ensure_ascii=False))
    out.to_parquet(OUT / "p2_pool.parquet", index=False)

    # 每个 shard 单独落一份，便于 Agent 直接读
    stats = []
    for k in range(1, N_SHARD + 1):
        sub = out[out.shard == k].drop(columns=["shard"])
        sub.to_parquet(OUT / f"p2_shard{k}.parquet", index=False)
        stats.append({
            "shard": k, "docs": int(len(sub)), "chars": int(sub.body_len.sum()),
            "truncated": int(sub.truncated.sum()), "in_r2": int(sub.in_r2.sum()),
            "adoption_lang": int(sub.has_adoption_language.sum()),
            "media": int(sub.media_id.nunique()),
            "projects": int(len({p for js in sub.projects for p in json.loads(js)})),
        })

    meta = {
        "caliber": "in_main_caliber (exact + alias low/medium, exclude anchor 1951603)",
        "n_docs": int(len(out)), "n_shards": N_SHARD, "excerpt_chars": EXCERPT,
        "total_chars": int(out.body_len.sum()),
        "in_r2": int(out.in_r2.sum()), "truncated": int(out.truncated.sum()),
        "adoption_language": int(out.has_adoption_language.sum()),
        "shards": stats,
    }
    (OUT / "p2_pool_meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(meta, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
