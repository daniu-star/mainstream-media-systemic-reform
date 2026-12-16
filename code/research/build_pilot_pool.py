"""P1 小试池 v2：按"精选别名"口径（project_name 全称 或 risk_final 非 high 的别名）重建项目级可观测性，
并选取可做语义抽取小试的项目与文档池。

口径来源：outputs/staged/aliases.parquet 的 risk_final（R1 的别名风险分级）。
排除锚点名单 publication_id=1951603。
"""
import json
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs" / "extract"
OUT.mkdir(parents=True, exist_ok=True)

rel = (ROOT / "outputs/staged/retrieval_log.parquet").as_posix()
docs = (ROOT / "outputs/staged/documents.parquet").as_posix()
ali = (ROOT / "outputs/staged/aliases.parquet").as_posix()
proj = (ROOT / "outputs/staged/projects.parquet").as_posix()

con = duckdb.connect()
con.execute("SET threads=8")
con.execute("SET memory_limit='6GB'")

# 1) 口径 v2 的匹配表
con.execute(f"""
create or replace temp table m as
select r.project_id, r.publication_id, r.media_id, r.match_type, r.matched_term, r.field,
       coalesce(a.risk_final, 'unknown') as alias_risk
from read_parquet('{rel}') r
left join read_parquet('{ali}') a
  on a.project_id = r.project_id and a.alias = r.matched_term
where r.cooccur_ok and r.publication_id <> 1951603
""")

con.execute("""
create or replace temp table mv as
select * from m
where match_type = 'project_name'
   or (match_type = 'alias' and alias_risk in ('low', 'medium'))
""")

tiers = con.sql(f"""
with h as (select distinct project_id, publication_id, media_id from mv),
per as (select project_id, count(*) n_docs, count(distinct media_id) n_media from h group by 1),
allp as (select project_id, project_name, applicant, category_short from read_parquet('{proj}'))
select count(*) as n_projects,
       sum(case when per.n_docs is null then 1 else 0 end) as zero_docs,
       sum(case when per.n_docs >= 1 and per.n_docs <= 2 then 1 else 0 end) as thin_1_2,
       sum(case when per.n_docs between 3 and 9 then 1 else 0 end) as semi_3_9,
       sum(case when per.n_docs >= 10 then 1 else 0 end) as ge10_docs,
       sum(case when per.n_docs >= 10 and per.n_media >= 3 then 1 else 0 end) as traceable,
       sum(coalesce(per.n_docs,0)) as total_docs
from allp left join per using (project_id)
""").df().to_dict("records")[0]

ranking = con.sql(f"""
with h as (select distinct project_id, publication_id, media_id from mv),
per as (select project_id, count(*) n_docs, count(distinct media_id) n_media from h group by 1),
allp as (select project_id, project_name, applicant, category_short, observability from read_parquet('{proj}'))
select allp.*, coalesce(per.n_docs,0) n_docs, coalesce(per.n_media,0) n_media
from allp left join per using (project_id)
order by n_docs desc, n_media desc
""").df()

(OUT / "p1_project_tiers.json").write_text(
    json.dumps({"rule": "project_name OR alias(risk_final in low/medium), exclude 1951603",
                "tiers": {k: int(v) for k, v in tiers.items()},
                "ranking_top20": ranking.head(20).to_dict("records")},
               ensure_ascii=False, indent=2, default=str), encoding="utf-8")
ranking.to_csv(OUT / "p1_project_ranking.csv", index=False, encoding="utf-8-sig")

# 2) 选小试项目：n_docs>=8 且 name 具区分度（人工白名单，避免"看见/学习时间"这类通用词）
SELECTED = ["P02", "P26", "P58", "P18", "P36", "P35"]
sel = ranking[ranking.project_id.isin(SELECTED)][["project_id", "project_name", "n_docs", "n_media"]]
sel_list = ",".join(f"'{p}'" for p in SELECTED)

con.execute(f"""
create or replace temp table cand as
select project_id, publication_id, max(match_type) as best_match,
       string_agg(distinct matched_term, ' | ') as terms,
       any_value(media_id) as media_id
from mv where project_id in ({sel_list}) group by 1, 2
""")
con.execute("create or replace temp table ids as select distinct publication_id from cand")

con.execute(f"""
create or replace temp table pool as
select d.publication_id, d.media_id, d.publish_date, d.title, d.body_text,
       length(d.body_text) as body_len,
       (select string_agg(distinct c.project_id, ',') from cand c where c.publication_id = d.publication_id) as projects,
       (select count(*) from cand c where c.publication_id = d.publication_id) as n_projects,
       (select any_value(c.terms) from cand c where c.publication_id = d.publication_id) as match_terms,
       (select any_value(c.best_match) from cand c where c.publication_id = d.publication_id) as best_match
from read_parquet('{docs}') d join ids using (publication_id)
""")

# 每项目最多 12 篇（按发布日期升序，确定性）
con.execute("""
create or replace temp table capped as
select * from (
  select p.*, row_number() over (partition by split_part(projects, ',', 1) order by publish_date, publication_id) as rk
  from pool p
) where rk <= 12
""")
con.execute("""
create or replace temp table pool2 as
select publication_id, media_id, publish_date, title, body_text, body_len, projects, n_projects, match_terms, best_match
from capped
""")

con.execute(f"copy (select *, left(body_text,6000) as body_excerpt, (length(body_text)>6000) as truncated from pool2 order by publication_id) to '{ (OUT/'pilot_pool.parquet').as_posix() }' (format parquet)")
con.execute("""
create or replace temp table p2 as
select *, (row_number() over (order by publication_id) - 1) % 3 + 1 as shard from pool2
""")
con.execute("""
create or replace temp table ranked as
select *, row_number() over (partition by shard order by publication_id) as within_shard from p2
""")
con.execute("""
create or replace temp table ov as
select publication_id, shard as primary_shard, shard % 3 + 1 as review_shard, within_shard
from ranked where within_shard in (1, 3, 5, 7)
""")
con.execute(f"""
create or replace temp table out as
select p.publication_id, p.shard, p.media_id, p.publish_date, p.title, p.body_text, left(p.body_text,6000) as body_excerpt, (length(p.body_text)>6000) as truncated, p.body_len,
       p.projects, p.n_projects, p.match_terms, p.best_match,
       coalesce(o.review_shard, 0) as review_shard
from p2 p left join ov o using (publication_id) order by p.publication_id
""")
con.execute(f"copy (select * from out) to '{ (OUT/'pilot_shards.parquet').as_posix() }' (format parquet)")

shards = con.sql("""
select shard, count(*) n_docs, sum(body_len) chars, sum(case when review_shard>0 then 1 else 0 end) n_review,
       count(distinct media_id) n_media from out group by 1 order by 1
""").df().to_dict("records")

stats = {
    "rule": "project_name OR alias(risk_final in low/medium); pilot projects = P02,P26,P58,P18,P36,P35,P12",
    "tiers_all60": {k: int(v) for k, v in tiers.items()},
    "selected_projects": sel.to_dict("records"),
    "pool": {"n_docs": int(con.sql("select count(*) from out").fetchall()[0][0]),
             "total_chars": int(con.sql("select sum(body_len) from out").fetchall()[0][0]),
             "chars_p50": float(con.sql("select median(body_len) from out").fetchall()[0][0]),
             "n_multi_project_docs": int(con.sql("select count(*) from out where n_projects>1").fetchall()[0][0])},
    "shards": shards,
}
(OUT / "pilot_pool_stats.json").write_text(json.dumps(stats, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
print(json.dumps(stats, ensure_ascii=False, indent=2, default=str))
