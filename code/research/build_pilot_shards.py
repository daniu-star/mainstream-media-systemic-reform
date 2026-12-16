"""为 P1 小试池加 shard 与双编码 overlap 标记，并导出项目信息表。

shard 规则：按 publication_id 升序取模 3（shard=1/2/3），保证稳定可复算。
overlap 规则：每个 shard 取 4 篇（行号递增区间内等距），交给下一个 shard 的 Agent 重编码，
用于计算机器一致率（每个 Agent 共 11 篇主场 + 4 篇复核）。
"""
import json
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs" / "extract"
con = duckdb.connect()
pool = (OUT / "pilot_pool.parquet").as_posix()
proj = (ROOT / "outputs/staged/projects.parquet").as_posix()

con.execute(f"""
create or replace temp table p as
select *, (row_number() over (order by publication_id) - 1) % 3 + 1 as shard,
       row_number() over (order by publication_id) as rn
from read_parquet('{pool}')
""")

# overlap: for shard s, pick 4 docs from shard s (by rn rank) to be reviewed by shard s+1's agent
con.execute("""
create or replace temp table ranked as
select *, row_number() over (partition by shard order by publication_id) as within_shard
from p
""")
con.execute("""
create or replace temp table ov as
select publication_id,
       shard as primary_shard,
       shard % 3 + 1 as review_shard,
       within_shard
from ranked
where within_shard in (1, 3, 5, 7)
""")

con.execute(f"""
create or replace temp table out as
select p.publication_id, p.shard, p.rn, p.media_id, p.official_name, p.publish_date, p.title,
       p.body_text, p.body_len, p.projects, p.n_projects, p.match_terms, p.best_match,
       coalesce(o.review_shard, 0) as review_shard
from p left join ov o using (publication_id)
order by p.publication_id
""")
con.execute(f"copy (select * from out) to '{ (OUT / 'pilot_shards.parquet').as_posix() }' (format parquet)")

counts = con.sql("""
select shard, count(*) n_docs, sum(body_len) chars,
       sum(case when review_shard>0 then 1 else 0 end) n_review,
       count(distinct media_id) n_media
from out group by 1 order by 1
""").df().to_dict("records")

pinfo = con.sql(f"""
select project_id, project_name, applicant, category_short, observability
from read_parquet('{proj}') where project_id in ('P02','P26','P58','P18','P36','P35') order by project_id
""").df()
pinfo.to_csv(OUT / "pilot_projects.csv", index=False, encoding="utf-8-sig")

stats = {"n_docs": int(con.sql("select count(*) from out").fetchall()[0][0]), "shards": counts,
         "projects": pinfo.to_dict("records")}
(OUT / "pilot_shards_stats.json").write_text(json.dumps(stats, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
print(json.dumps(stats, ensure_ascii=False, indent=2, default=str))
