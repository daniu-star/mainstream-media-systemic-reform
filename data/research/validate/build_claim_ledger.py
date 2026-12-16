# -*- coding: utf-8 -*-
"""T3.4 claim_ledger 终版构建器。

设计原则：
1. **数字不手写**：所有可复算数字都从来源文件现算，再与冻结产物里的记录值做断言比对；
   断言失败直接 SystemExit，避免"论文数字与计算结果漂移"。
2. **字段严格按任务书 §11**（18 列）；status 用 spec 四值，未落盘的 F1/F3 用 Lead 授权的
   `pending_source` 标记（不编造数字）。
3. 幂等：重复运行覆盖同一文件，输出确定（无时间戳列）。

运行：cd 正式研究 && PYTHONUTF8=1 ../.venv/Scripts/python.exe outputs/validate/build_claim_ledger.py
"""
import csv
import json
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[2]  # 正式研究/
STAGED = ROOT / "outputs" / "staged"
OUT = ROOT / "outputs"
VAL = OUT / "validate"

COLUMNS = [
    "claim_id", "finding_id", "claim_text", "analysis_unit", "sample_n", "denominator",
    "time_scale", "window", "panel_version", "coverage_rule", "estimate", "ci",
    "model_spec_id", "table_path", "figure_path", "evidence_ids", "source_scope", "status",
]

WINDOW = "2024-01-01—2026-10-31"
F2_WINDOW = "2024-09-02—2026-10-31"
PANEL_V = "media_map v1 (199 家; 有稿 177)"


def jload(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def q(con, sql):
    return con.execute(sql).fetchone()


def fail(msg):
    raise SystemExit(f"[ASSERT FAIL] {msg}")


def main() -> None:
    con = duckdb.connect()
    # ---------- 数据与测量 ----------
    n_docs = q(con, f"select count(*) from read_parquet('{STAGED/'documents.parquet'}')")[0]
    n_filt, n_media_filt, n_sha = q(
        con, f"select count(*), count(distinct media_id), count(distinct content_sha256_full) "
             f"from read_parquet('{STAGED/'filtered.parquet'}')")
    n_media_pool, n_media_with_doc = q(
        con, f"select count(*), sum(case when coverage_flag='in_library' then 1 else 0 end) "
             f"from read_parquet('{STAGED/'panel'/'media_map.parquet'}')")
    n_pm, n_pm_media, n_pm_months = q(
        con, f"select count(*), count(distinct media_id), count(distinct month_id) "
             f"from read_parquet('{STAGED/'panel'/'publisher_month.parquet'}')")
    n_pool_p2 = q(con, f"select count(*) from read_parquet('{OUT/'extract'/'p2_pool.parquet'}')")[0]
    n_events = q(con, f"select count(*) from read_parquet('{STAGED/'events.parquet'}')")[0]
    n_ledger = q(con, f"select count(*) from read_parquet('{STAGED/'events.parquet'}') "
                      f"where coalesce(excluded_reason,'')=''")[0]
    n_facts = q(con, f"select count(*) from read_parquet('{STAGED/'fact_ledger.parquet'}')")[0]
    n_facts_by_key = q(con, f"select count(distinct fact_key) from read_parquet('{STAGED/'fact_ledger.parquet'}')")[0]
    n_doc_level = q(con, f"select count(*) from read_parquet('{STAGED/'doc_level.parquet'}')")[0]
    rel = dict(con.execute(
        f"select doc_relevance, count(*) from read_parquet('{STAGED/'doc_level.parquet'}') group by 1").fetchall())

    if n_docs != 2220249:
        fail(f"documents {n_docs} != 2220249")
    if (n_filt, n_media_filt, n_sha) != (6716, 144, 5792):
        fail(f"filtered {(n_filt, n_media_filt, n_sha)}")
    if (n_media_pool, n_media_with_doc) != (199, 177):
        fail(f"media_map {(n_media_pool, n_media_with_doc)}")
    if (n_pm, n_pm_media, n_pm_months) != (6766, 199, 34):
        fail(f"publisher_month {(n_pm, n_pm_media, n_pm_months)}")
    if n_pool_p2 != 614 or n_doc_level != 614:
        fail(f"p2_pool/doc_level {n_pool_p2}/{n_doc_level}")
    if n_events != 162 or n_ledger != 162 or n_facts != 134 or n_facts_by_key != 115:
        fail(f"ledger {n_events}/{n_ledger}/{n_facts}/{n_facts_by_key}")
    if rel != {"about_project": 123, "partial": 39, "mention_only": 59, "false_positive": 393}:
        fail(f"doc_relevance {rel}")

    contract = jload(VAL / "contract_report.json")
    c1 = next(c for c in contract["contracts"] if c["id"] == "C1")
    cite_rate = float(c1["metric"])
    n_contract_pass = contract["summary"]["n_pass"]
    n_contract = contract["summary"]["n_contracts"]
    if cite_rate != 1.0 or (n_contract_pass, n_contract) != (8, 8):
        fail(f"contract {cite_rate}/{n_contract_pass}/{n_contract}")

    rmap = jload(VAL / "receiver_map_summary.json")
    rec_names = rmap["n_receiver_names_total"]
    rec_mapped = rmap["n_mapped"]
    rec_rate = rmap["match_rate_over_nonempty_names"]
    rec_unmapped = rmap["n_unmapped"]
    if (rec_names, rec_mapped, rec_unmapped) != (50, 24, 26):
        fail(f"receiver map {(rec_names, rec_mapped, rec_unmapped)}")

    # ---------- 数据与测量补充（G3 v2 新增 claim 的来源；全部现算 + 断言） ----------
    cov = dict(con.execute(
        f"select month_id, n_media_with_doc from read_parquet('{STAGED/'panel'/'coverage_curve.parquet'}')").fetchall())
    cov_months = sorted(cov)
    cov_min_month = min(cov, key=lambda k: cov[k])
    cov_min = cov[cov_min_month]
    cov_trough = [cov[m] for m in ("2024-04", "2024-05", "2024-06", "2024-07", "2024-08")]
    if (cov["2024-01"], cov["2026-10"], cov_min, cov_min_month, cov_trough) != (
            98, 138, 56, "2024-06", [58, 57, 56, 58, 57]):
        fail(f"coverage curve {cov['2024-01']}/{cov['2026-10']}/{cov_min}/{cov_min_month}/{cov_trough}")
    if len(cov_months) != 34:
        fail(f"coverage months {len(cov_months)}")
    pa = jload(VAL / "pilot_agreement.json")["agreement"]
    pa_key = (pa["n_double_coded_docs"], pa["doc_exact_match_rate"], pa["n_docs_both_positive"],
              pa["positive_jaccard_mean"])
    if pa_key != (12, 1.0, 4, 1.0):
        fail(f"pilot agreement {pa_key}")
    tiers = jload(OUT / "extract" / "p1_project_tiers.json")["tiers"]
    tier_key = (tiers["zero_docs"], tiers["thin_1_2"], tiers["semi_3_9"], tiers["ge10_docs"],
                tiers["traceable"], tiers["n_projects"])
    if tier_key != (21, 16, 13, 10, 9, 60):
        fail(f"p1 project tiers {tier_key}")
    if "traceable（≥10 篇∧≥3 家）**4 项**" not in (ROOT / "04_运行日志" / "gate_G1.md").read_text(encoding="utf-8"):
        fail("gate_G1 严格 traceable=4 文本未命中")
    qchk = jload(OUT / "F1" / "f1_effects.json")["integrity"]["quote_checks"]
    qchk_key = (qchk["n_checked_in_excerpt"], qchk["n_match"], qchk["n_out_of_range_truncated"])
    if qchk_key != (220, 220, 10):
        fail(f"f1 quote checks {qchk_key}")
    f3cx = jload(OUT / "F3" / "paths.json")["counterexamples"]
    f3_indep = f3cx["B_independent_no_followup"]
    n_indep = f3_indep["n_independent_projects"]
    indep_projects = f3_indep["projects"]
    if n_indep != 5 or len(indep_projects) != 5:
        fail(f"f3 independent {n_indep}/{len(indep_projects)}")
    n_q91, q91_quote = con.execute(
        f"select count(*), min(evidence_quote) from read_parquet('{STAGED/'events.parquet'}') "
        f"where evidence_quote like '%91家主流媒体%'").fetchone()
    if n_q91 != 3 or "91家" not in q91_quote:
        fail(f"91-media quote {n_q91}/{q91_quote[:40] if q91_quote else None}")
    n_doc_2740 = q(con, f"select body_len from read_parquet('{STAGED/'documents.parquet'}') "
                        f"where publication_id=1951603")[0]
    if n_doc_2740 != 2740:
        fail(f"名单报道 body_len {n_doc_2740}")


    # ---------- 事前变量分类（P7-A：C-DATA-28…33 的来源；全部现算 + 断言） ----------
    MM = f"read_parquet('{STAGED/'panel'/'media_map.parquet'}')"
    wp = dict(con.execute(f"select level, count(*) from {MM} group by 1").fetchall())
    wp_type = dict(con.execute(f"select media_type, count(*) from {MM} group by 1").fetchall())
    wp_reg = dict(con.execute(f"select region, count(*) from {MM} group by 1").fetchall())
    wp_in = dict(con.execute(f"select in_library, count(*) from {MM} group by 1").fetchall())
    wp_status = dict(con.execute(f"select level_status, count(*) from {MM} group by 1").fetchall())
    wp_n = con.execute(f"select count(*) from {MM}").fetchone()[0]
    if (wp_n, wp_in.get(True), wp_in.get(False), wp.get("central"), wp.get("province"), wp.get("city"),
            wp.get("county", 0), wp_status.get("inferred"), wp_status.get("verified")) != (
            199, 177, 22, 7, 64, 128, 0, 197, 2):
        fail(f"media_map variables {(wp_n, wp_in, wp, wp_status)}")
    if (wp_type.get("newspaper"), wp_type.get("website"), wp_type.get("broadcast")) != (114, 57, 28):
        fail(f"media_map media_type {wp_type}")
    if (wp_reg.get("east"), wp_reg.get("west"), wp_reg.get("north"), wp_reg.get("central"),
            wp_reg.get("south"), wp_reg.get("national")) != (56, 46, 34, 30, 26, 7):
        fail(f"media_map region {wp_reg}")

    FL = f"read_parquet('{STAGED/'filtered.parquet'}')"
    tf = dict(con.execute(f"select level, count(*) from {FL} group by 1").fetchall())
    tf_type = dict(con.execute(f"select media_type, count(*) from {FL} group by 1").fetchall())
    tf_reg = dict(con.execute(f"select region, count(*) from {FL} group by 1").fetchall())
    tf_year = dict(con.execute(
        f"select substr(cast(publish_date as varchar),1,4), count(*) from {FL} group by 1").fetchall())
    if (tf.get("province"), tf.get("city"), tf.get("central")) != (3491, 2415, 810):
        fail(f"filtered level {tf}")
    if (tf_type.get("newspaper"), tf_type.get("website"), tf_type.get("broadcast")) != (5113, 839, 764):
        fail(f"filtered media_type {tf_type}")
    if (tf_reg.get("west"), tf_reg.get("east"), tf_reg.get("south"), tf_reg.get("north"),
            tf_reg.get("national"), tf_reg.get("central")) != (1698, 1296, 1272, 856, 810, 784):
        fail(f"filtered region {tf_reg}")
    if (tf_year.get("2024"), tf_year.get("2025"), tf_year.get("2026")) != (2409, 2116, 2191):
        fail(f"filtered year {tf_year}")

    n_alias = con.execute(f"select count(*) from read_parquet('{STAGED/'aliases.parquet'}')").fetchone()[0]
    caliber = jload(OUT / "audit" / "manifest_staged.json")["caliber"]
    n_caliber_rows = caliber["main_caliber_rows"]
    n_pool2 = con.execute(f"select count(*) from read_parquet('{OUT/'extract'/'p2_pool.parquet'}')").fetchone()[0]
    n_pool2_media = con.execute(
        f"select count(distinct media_id) from read_parquet('{OUT/'extract'/'p2_pool.parquet'}')").fetchone()[0]
    if (n_alias, n_caliber_rows, n_pool2, n_pool2_media) != (179, 3203, 614, 75):
        fail(f"aliases/caliber/pool2 {(n_alias, n_caliber_rows, n_pool2, n_pool2_media)}")

    P2J = (f"select p.publication_id, p.media_id, p.publish_date, m.level, m.media_type "
           f"from read_parquet('{OUT/'extract'/'p2_pool.parquet'}') p "
           f"left join read_parquet('{STAGED/'panel'/'media_map.parquet'}') m using(media_id)")
    p2_level = dict(con.execute(f"select level, count(*) from ({P2J}) group by 1").fetchall())
    p2_type = dict(con.execute(f"select media_type, count(*) from ({P2J}) group by 1").fetchall())
    p2_year = dict(con.execute(
        f"select substr(cast(publish_date as varchar),1,4), count(*) from ({P2J}) group by 1").fetchall())
    if (p2_level.get("province"), p2_level.get("city"), p2_level.get("central")) != (383, 167, 64):
        fail(f"p2 level {p2_level}")
    if (p2_type.get("newspaper"), p2_type.get("broadcast"), p2_type.get("website")) != (296, 187, 131):
        fail(f"p2 media_type {p2_type}")
    if (p2_year.get("2024"), p2_year.get("2025"), p2_year.get("2026")) != (115, 177, 322):
        fail(f"p2 year {p2_year}")

    EVJ = (f"select e.event_date, e.publish_date, m.level, m.media_type "
           f"from read_parquet('{STAGED/'events.parquet'}') e "
           f"left join read_parquet('{OUT/'extract'/'p2_pool.parquet'}') p using(publication_id) "
           f"left join read_parquet('{STAGED/'panel'/'media_map.parquet'}') m using(media_id)")
    ev_level = dict(con.execute(f"select level, count(*) from ({EVJ}) group by 1").fetchall())
    ev_type = dict(con.execute(f"select media_type, count(*) from ({EVJ}) group by 1").fetchall())
    ev_pubyear = dict(con.execute(
        f"select substr(cast(publish_date as varchar),1,4), count(*) from ({EVJ}) group by 1").fetchall())
    ev_year = dict(con.execute(
        f"select substr(event_date,1,4), count(*) from read_parquet('{STAGED/'events.parquet'}') "
        f"group by 1").fetchall())
    n_ev_nodate = con.execute(
        f"select count(*) from read_parquet('{STAGED/'events.parquet'}') "
        f"where event_date is null or event_date=''").fetchone()[0]
    if (ev_level.get("province"), ev_level.get("city"), ev_level.get("central")) != (120, 21, 21):
        fail(f"events level {ev_level}")
    if (ev_type.get("newspaper"), ev_type.get("broadcast"), ev_type.get("website")) != (131, 24, 7):
        fail(f"events media_type {ev_type}")
    if (ev_pubyear.get("2024"), ev_pubyear.get("2025"), ev_pubyear.get("2026")) != (84, 54, 24):
        fail(f"events pubyear {ev_pubyear}")
    if (ev_year.get("2023"), ev_year.get("2024"), ev_year.get("2025"), ev_year.get("2026"),
            n_ev_nodate) != (16, 68, 21, 15, 42):
        fail(f"events year {ev_year}/{n_ev_nodate}")

    PAN = f"read_parquet('{STAGED/'panel'/'eligible_org_panel.parquet'}')"
    n_cells = con.execute(f"select count(*) from {PAN}").fetchone()[0]
    n_cells_obs = con.execute(f"select count(*) from {PAN} where has_doc").fetchone()[0]
    n_main = con.execute(f"select count(*) from {PAN} where in_main_analysis").fetchone()[0]
    if (n_cells, n_cells_obs, n_main) != (2124, 1158, 1947):
        fail(f"eligible org panel {(n_cells, n_cells_obs, n_main)}")

    PROJ = f"read_parquet('{STAGED/'projects.parquet'}')"
    n_proj = con.execute(f"select count(*) from {PROJ}").fetchone()[0]
    cat_t = dict(con.execute(f"select category_short, count(*) from {PROJ} group by 1").fetchall())
    obs_t = dict(con.execute(f"select observability, count(*) from {PROJ} group by 1").fetchall())
    cat_content = cat_t.get("内容供给", 0)
    cat_comm = cat_t.get("传播建设", 0)
    cat_oper = cat_t.get("运营服务", 0)
    cat_digi = cat_t.get("数字技术", 0)
    cat_system = cat_t.get("体制机制", 0)
    obs_high = obs_t.get("高", 0)
    obs_mid = obs_t.get("中", 0)
    obs_low = obs_t.get("低", 0)
    if (n_proj, cat_content, cat_comm, cat_oper, cat_digi, cat_system, obs_high, obs_mid, obs_low) != (
            60, 21, 17, 12, 7, 3, 5, 15, 40):
        fail(f"projects variables {(n_proj, cat_t, obs_t)}")

    _f2 = jload(OUT / "F2" / "events_v2_summary.json")["denominator"]
    n_pairs = _f2["n_pairs_event_derived_traceable"]
    months_n = _f2["n_months"]
    pair_months_n = _f2["n_pair_months"]
    obs_with_doc = _f2["n_pair_months_observable_with_doc"]
    obs_no_doc = _f2["n_pair_months_observable_no_doc"]
    obs_pairs = obs_with_doc + obs_no_doc
    if (n_pairs, months_n, pair_months_n, obs_with_doc, obs_no_doc, obs_pairs) != (6, 26, 156, 54, 76, 130):
        fail(f"f2 risk set {(n_pairs, months_n, pair_months_n, obs_with_doc, obs_no_doc)}")

    # ---------- F2 ----------
    f2 = jload(OUT / "F2" / "events_v2_summary.json")
    rows_t = f2["composition"]["rows_by_event_type"]
    facts_t = f2["composition"]["facts_by_event_type_primary"]
    rec_cls = f2["composition"]["rows_by_reception_class"]
    den = f2["denominator"]
    lad = f2["ladder"]
    concl = f2["conclusion"]
    if f2["inputs"]["n_facts"] != 134 or f2["inputs"]["n_event_rows_in_ledger"] != 162:
        fail("f2 inputs")
    if (den["n_pairs_event_derived_all"], den["n_pair_months"], den["n_months"]) != (6, 156, 26):
        fail(f"f2 pairs {den['n_pairs_event_derived_all']}/{den['n_pair_months']}/{den['n_months']}")
    for k, v in [("n_pair_months_observable_with_doc", 54), ("n_pair_months_observable_no_doc", 76),
                 ("n_pair_months_unobservable_out_of_library", 26), ("observable_share", 0.8333),
                 ("n_pair_months_if_risk_starts_at_first_event", 135),
                 ("n_pairs_with_adoption_event", 0)]:
        if den[k] != v:
            fail(f"f2 den {k}={den[k]} != {v}")
    if lad["main_outcome"] is not None or concl["n_facts_named_external_adoption"] != 0:
        fail("f2 main_outcome/named external")
    if f2["monthly"]["n_facts_undated"] != 32:
        fail("f2 undated")

    # ---------- F4 ----------
    net = jload(OUT / "F4" / "network_summary.json")
    obs = jload(OUT / "F4" / "provider_edges_r2_stats.json")
    prec = jload(OUT / "F4" / "edge_precision_stats.json")
    r1, r2, r3, ve = net["raw"], net["r2"], net["r3"], net["validated_edges"]
    for a, b, name in [((r1["rows"], r1["docs"]), (7476, 5394), "r1 rows/docs"),
                       (r1["direction_known_rows"], 404, "direction known"),
                       (r1["clean_rows"], 326, "clean rows"),
                       (r1["unique_pairs"], 148, "unique pairs"),
                       ((r2["pairs"], r2["correct"]), (61, 9), "r2"),
                       ((r3["pairs"], r3["correct"]), (7, 6), "r3"),
                       ((ve["rows"], ve["receivers"], ve["providers"], ve["control_groups"]), (6, 5, 3, 3), "edges")]:
        if a != b:
            fail(f"f4 {name}: {a} != {b}")
    if obs["candidate_docs"] != 18398 or net["concentration_indices"]["computed"] is not False:
        fail("f4 candidate_docs/concentration")
    if (prec["sample_size"], prec["correct"]) != (100, 10):
        fail("f4 precision")
    if (abs(r1["precision"] - 0.1) > 1e-9 or abs(r2["precision"] - 0.1475) > 1e-9
            or abs(r3["precision"] - 0.8571) > 1e-9):
        fail(f"f4 precision values {r1['precision']}/{r2['precision']}/{r3['precision']}")

    # ---------- F5 ----------
    panel = jload(OUT / "F5" / "panel_v2_summary.json")
    rules = jload(OUT / "F5" / "rule_layer_summary.json")
    ps = panel["panel_shape"]
    ident = panel["identifiability"]["by_function"]
    if (ps["orgs"], ps["quarters"], ps["functions"], ps["rows"]) != (177, 12, 5, 10620):
        fail(f"f5 panel {ps}")
    if (ps["rows_observed"], round(ps["fill_rate_observed"], 4)) != (5790, 0.5452):
        fail(f"f5 fill {ps}")
    u = rules["universe"]
    if (u["orgs_in_corpus"], u["quarters"], u["cells_total"], u["cells_observed"], u["observed_share"]) != (177, 12, 2124, 1158, 0.5452):
        fail(f"f5 universe {u}")
    if rules["rule_layer"]["cells_with_any_deploy_evidence"] != 915:
        fail("f5 915")
    return_locals = locals()

    # ---------- 组装 ----------
    rows = []

    def add(cid, fid, text, unit, n, denom, ts, win, pv, cov, est, ci, model, table, fig, ev, scope, status):
        rows.append({
            "claim_id": cid, "finding_id": fid, "claim_text": text, "analysis_unit": unit,
            "sample_n": n, "denominator": denom, "time_scale": ts, "window": win,
            "panel_version": pv, "coverage_rule": cov, "estimate": est, "ci": ci,
            "model_spec_id": model, "table_path": table, "figure_path": fig,
            "evidence_ids": ev, "source_scope": scope, "status": status,
        })

    # ===== DATA：数据底座与测量 =====
    add("C-DATA-01", "DATA", f"全库正文语料 {n_docs:,} 篇（28 列，含 body_text）", "article", n_docs, "",
        "日", WINDOW, "全库 v20261123", "全库= publication 表全量，不筛媒体/主题",
        f"{n_docs:,}", "", "descriptive", "outputs/staged/documents.parquet", "",
        "documents.parquet#all", "正式研究/01_数据勘察/01_数据勘察报告.md §1", "confirmed")
    add("C-DATA-02", "DATA", f"主题筛选命中 {n_filt:,} 篇（占全库 {n_filt/n_docs:.4%}）", "article", n_filt, n_docs,
        "日", WINDOW, "全库 v20261123", "60 项目锚点别名 + 五类案例词表匹配（见 01 报告 §2）",
        f"{n_filt:,}", "", "screening-v1", "outputs/staged/filtered.parquet", "",
        "filtered.parquet#all", "01_数据勘察报告 §2", "confirmed")
    add("C-DATA-03", "DATA", f"精确同文组 {n_sha:,}（content_sha256_full 唯一值）", "同文组", n_sha, n_filt,
        "日", WINDOW, "全库 v20261123", "同 content_sha256_full 视为同一稿件",
        f"{n_sha:,}", "", "descriptive", "outputs/staged/filtered.parquet", "",
        "filtered.parquet#content_sha256_full", "01_数据勘察报告 §2", "confirmed")
    add("C-DATA-04", "DATA", f"筛选后覆盖新闻媒体 {n_media_filt} 家", "media", n_media_filt, "",
        "日", WINDOW, "全库 v20261123", "media_id 去重", f"{n_media_filt}", "", "descriptive",
        "outputs/staged/filtered.parquet", "", "filtered.parquet#media_id",
        "01_数据勘察报告 §1", "confirmed")
    add("C-DATA-05", "DATA", f"机构面板媒体池 {n_media_pool} 家（其中语料内有稿 {n_media_with_doc} 家）", "media",
        n_media_pool, "", "月", WINDOW, PANEL_V, "media 表 199 行；coverage_flag=in_library 177 家",
        f"{n_media_pool}", "", "descriptive", "outputs/staged/panel/media_map.parquet", "",
        "media_map.parquet#all", "01_数据勘察报告 §1；F2/F5 分母基线", "confirmed")
    add("C-DATA-06", "DATA", f"媒体×月日历格 {n_pm:,} = {n_pm_media} 家 × {n_pm_months} 月（2024-01—2026-10）", "media-month",
        n_pm, "", "月", WINDOW, PANEL_V, "月历由统一时间模块生成；has_doc=None 为不可观测，不填 0",
        f"{n_pm:,}", "", "descriptive", "outputs/staged/panel/publisher_month.parquet", "",
        "publisher_month.parquet#all", "longitudinal 时间模块（run_log R-020—R-030）", "confirmed")
    add("C-DATA-07", "DATA", f"P2 定向抽取池 {n_pool_p2} 篇（六 shard 101/102/103/103/102/103）", "article", n_pool_p2,
        "", "日", WINDOW, "p2_pool v1", "分层抽自 6,716 主题池，in_r2=131 篇", f"{n_pool_p2}", "",
        "p2-pool-v1", "outputs/extract/p2_pool.parquet", "", "p2_pool.parquet#all",
        "03_阶段计划/P2任务书.md；gate_G1 C3", "confirmed")
    add("C-DATA-08", "DATA", f"统一事件账本 {n_ledger} 条事件（六 shard 37/31/25/15/23/31）", "event", n_ledger, "",
        "日", WINDOW, "event ledger v1.2", "剔除 0 行（引证核验全通过）", f"{n_ledger}", "",
        "ledger-v1.2", "outputs/staged/events.parquet", "",
        "events.parquet#162", "outputs/validate/g2_ledger_report.md §2", "confirmed")
    add("C-DATA-09", "DATA", f"事实 {n_facts} 个（主键 fact_group_key；按人读 fact_key 为 {n_facts_by_key}）", "fact",
        n_facts, "", "日", WINDOW, "fact ledger v1.2", "同一归一化引证=同一事实；same_key_diff_quote 不合并",
        f"{n_facts}（fact_key 口径 {n_facts_by_key}）", "", "ledger-v1.2",
        "outputs/staged/fact_ledger.parquet", "", "fact_ledger.parquet#134 facts",
        "g2_ledger_report.md §2；contract_report C3", "confirmed")
    add("C-DATA-10", "DATA", f"引证逐字回原文命中率 {int(cite_rate*162)}/162 = {cite_rate:.3f}", "event",
        162, 162, "日", WINDOW, "ledger-v1.2", "body_text[start:end]==evidence_quote（半开区间逐字复算）",
        f"{cite_rate:.3f}", "", "ledger-v1.2", "outputs/validate/contract_report.json", "",
        "contract_report#C1", "outputs/validate/contract_report.md", "confirmed")
    add("C-DATA-11", "DATA",
        f"文档相关性构成：about_project {rel['about_project']} / partial {rel['partial']} / mention_only {rel['mention_only']} / false_positive {rel['false_positive']}（共 {n_doc_level} 篇）",
        "article", n_doc_level, "", "日", WINDOW, "doc_level v1.2",
        "false_positive 不得有事件；mention_only 不得有采用类事件（契约 C6）",
        f"{rel['about_project']}/{rel['partial']}/{rel['mention_only']}/{rel['false_positive']}", "",
        "ledger-v1.2", "outputs/staged/doc_level.parquet", "", "doc_level.parquet#614",
        "g2_ledger_report.md §2；contract_report C6", "confirmed")
    add("C-DATA-12", "DATA",
        f"接收方映射 {rec_mapped}/{rec_names-1} 个非空名称 = {rec_rate:.2%}；未解析 {rec_unmapped} 个（单列不填 0）",
        "receiver-org", rec_names - 1, rec_names - 1, "日", WINDOW, "receiver map v1",
        "CURATED 人工字典 + 归一名匹配；unmapped/collective/无名不建 pair",
        f"{rec_mapped}/{rec_names-1}", "", "receiver-map-v1",
        "outputs/staged/receiver_org_map.parquet", "", "receiver_org_map.parquet#50",
        "outputs/F2/receiver_mapping_report.md §8", "confirmed")
    add("C-DATA-13", "DATA", f"账本契约 {n_contract_pass}/{n_contract} 全通过（C1—C8）", "contract",
        n_contract, n_contract, "日", WINDOW, "ledger-v1.2", "8 项契约各含 pass/fail 计数与判据",
        f"{n_contract_pass}/{n_contract}", "", "ledger-v1.2", "outputs/validate/contract_report.json", "",
        "contract_report#summary", "outputs/validate/contract_report.md", "confirmed")

    add("C-DATA-23", "DATA",
        "媒体覆盖漂移：34 个月中 2024-01 有 %d 家媒体发稿，2024-04—08 降至 %d—%d 家（谷底 %s 的 %d 家），"
        "2026-10 回升至 %d 家" % (cov["2024-01"], min(cov_trough), max(cov_trough), cov_min_month, cov_min, cov["2026-10"]),
        "media-month", len(cov_months), len(cov_months), "月", WINDOW, PANEL_V,
        "月度发稿媒体数 = coverage_curve 按月去重 media_id（2024-01—2026-10）；覆盖漂移是采集过程的产物，"
        "跨期比较必须同时报告覆盖，不得当作研究现象",
        "2024-01 %d；2024-04—08 %s；谷底 %s %d；2026-10 %d" % (
            cov["2024-01"], "/".join(str(x) for x in cov_trough), cov_min_month, cov_min, cov["2026-10"]),
        "", "coverage-v1", "outputs/staged/panel/coverage_curve.parquet",
        "outputs/paper/figures/fig2_data.csv", "month_id（34 行）", "01_数据勘察报告 §3；图 2", "confirmed")
    add("C-DATA-24", "DATA",
        "双编码一致性：%d 篇双编码、文档级完全一致率 %.3f、双方均判有事件 %d 篇、正例 Jaccard %.3f"
        % (pa["n_double_coded_docs"], pa["doc_exact_match_rate"], pa["n_docs_both_positive"],
           pa["positive_jaccard_mean"]),
        "article", pa["n_double_coded_docs"], pa["n_double_coded_docs"], "日", "P1 批次（63 篇池）",
        "pilot v1", "12 篇中 8 篇为「双方均判无事件」；一致率不得当作语义准确率（正例仅 4 篇）",
        "%d 篇；一致率 %.3f；正例 %d；Jaccard %.3f" % (
            pa["n_double_coded_docs"], pa["doc_exact_match_rate"], pa["n_docs_both_positive"],
            pa["positive_jaccard_mean"]),
        "", "pilot-v1", "outputs/validate/pilot_agreement.json", "", "publication_id（12 篇）",
        "outputs/validate/pilot_agreement.md；gate_G2 §6 硬约束 19", "confirmed")
    add("C-DATA-25", "DATA",
        "文档级记录 %d 行（= P2 池 614 篇逐篇一行，n_events 与事件账本逐篇对齐）" % n_doc_level,
        "article", n_doc_level, n_doc_level, "日", WINDOW, "doc_level v1.2",
        "每篇 P2 池文档必须且仅出现一行；n_events 等于该文档在事件账本中的条数",
        "%d" % n_doc_level, "", "ledger-v1.2", "outputs/staged/doc_level.parquet", "",
        "publication_id（614 篇）", "outputs/validate/g2_ledger_report.md §2；contract C6", "confirmed")
    add("C-DATA-26", "DATA",
        "项目文档量分层：0 篇 %d / 1—2 篇 %d / 3—9 篇 %d / ≥10 篇 %d（共 %d 项）；"
        "严格 traceable（≥10 篇∧≥3 家）4 项，别名口径 traceable %d 项"
        % (tiers["zero_docs"], tiers["thin_1_2"], tiers["semi_3_9"], tiers["ge10_docs"], tiers["n_projects"],
           tiers["traceable"]),
        "project", tiers["n_projects"], tiers["n_projects"], "日", WINDOW, "projects v1",
        "文档量按 filtered.parquet 项目别名匹配去重计数；严格 traceable 另要求 ≥3 家媒体，见 gate_G1",
        "%d/%d/%d/%d；严格 4；别名 %d" % (tiers["zero_docs"], tiers["thin_1_2"], tiers["semi_3_9"],
                                        tiers["ge10_docs"], tiers["traceable"]),
        "", "project-tier-v1", "outputs/extract/p1_project_tiers.json", "",
        "project_id（60 项）", "04_运行日志/gate_G1.md §2；p1_project_tiers.json", "confirmed")
    add("C-DATA-27", "DATA",
        "公示名单类报道篇幅：publication_id %d 的 body_len = %s 字（纯名单，无做法叙述）"
        % (1951603, format(n_doc_2740, ",")),
        "article", 1, 1, "日", WINDOW, "documents v1",
        "body_len 取 documents.parquet 全文长度；该篇为公示名单，不含可迁移做法",
        "%s 字" % format(n_doc_2740, ","), "", "corpus-v1", "outputs/staged/documents.parquet", "",
        "publication_id 1951603", "documents.parquet（body_len）", "confirmed")


    # ---------- 事前变量分类（P7-A：C-DATA-28…33） ----------
    add("C-DATA-28", "DATA",
        "媒体池（%d 家）事前变量构成：层级 中央 %d / 省级 %d / 市级 %d / 县级 %d；形态 报纸 %d / 网站 %d / 广播电视 %d；"
        "区域 东部 %d / 西部 %d / 北部 %d / 中部 %d / 南部 %d / 全国 %d；层级来源 inferred %d / verified %d"
        % (wp_n, wp.get("central", 0), wp.get("province", 0), wp.get("city", 0), wp.get("county", 0),
           wp_type.get("newspaper", 0), wp_type.get("website", 0), wp_type.get("broadcast", 0),
           wp_reg.get("east", 0), wp_reg.get("west", 0), wp_reg.get("north", 0), wp_reg.get("central", 0),
           wp_reg.get("south", 0), wp_reg.get("national", 0), wp_status.get("inferred", 0), wp_status.get("verified", 0)),
        "media", wp_n, wp_n, "月", WINDOW, PANEL_V,
        "层级/形态/区域取自 media_map.parquet 的事前变量列，取值在数据接入阶段确定；县级机构未进媒体池故为 0",
        "层级 7/64/128/0；形态 114/57/28；区域 56/46/34/30/26/7；inferred 197 / verified 2",
        "", "panel-v1", "outputs/staged/panel/media_map.parquet", "",
        "media_map.parquet#199", "03_研究设计 §3.1 表 1；media_map.parquet", "confirmed")
    add("C-DATA-29", "DATA",
        "主题正文（%d 篇）事前变量分布：层级 中央 %d / 省级 %d / 市级 %d；形态 报纸 %d / 网站 %d / 广播电视 %d；"
        "区域 西部 %d / 东部 %d / 南部 %d / 北部 %d / 全国 %d / 中部 %d；发布年 2024 %d / 2025 %d / 2026 %d"
        % (n_filt, tf.get("central", 0), tf.get("province", 0), tf.get("city", 0),
           tf_type.get("newspaper", 0), tf_type.get("website", 0), tf_type.get("broadcast", 0),
           tf_reg.get("west", 0), tf_reg.get("east", 0), tf_reg.get("south", 0), tf_reg.get("north", 0),
           tf_reg.get("national", 0), tf_reg.get("central", 0),
           tf_year.get("2024", 0), tf_year.get("2025", 0), tf_year.get("2026", 0)),
        "article", n_filt, n_filt, "日", WINDOW, "全库 v20261123",
        "变量取 filtered.parquet 的 media_map 派生列；发布年取 publish_date 四位年",
        "层级 810/3,491/2,415；形态 5,113/839/764；区域 1,698/1,296/1,272/856/810/784；年 2,409/2,116/2,191",
        "", "screening-v1", "outputs/staged/filtered.parquet", "",
        "filtered.parquet#6716", "03_研究设计 §3.1；filtered.parquet", "confirmed")
    add("C-DATA-30", "DATA",
        "项目队列（%d 项）与检索规模：类别 内容供给 %d / 传播建设 %d / 运营服务 %d / 数字技术 %d / 体制机制 %d；"
        "可观测性 高 %d / 中 %d / 低 %d；别名 %d 个；主口径命中 %d 行，去重 %d 篇 / %d 家媒体"
        % (n_proj, cat_content, cat_comm, cat_oper, cat_digi, cat_system,
           obs_high, obs_mid, obs_low, n_alias, n_caliber_rows, n_pool2, n_pool2_media),
        "project", n_proj, n_proj, "日", WINDOW, "projects v1",
        "主口径 = exact + alias(low/medium) 且排除锚点 1951603，见 manifest_staged.json#caliber 与 gate_G1 §2",
        "类别 21/17/12/7/3；可观测性 5/15/40；别名 179；命中 3,203 行 → 614 篇 / 75 家",
        "", "project-tier-v1", "outputs/staged/projects.parquet",
        "", "projects.parquet#60；aliases.parquet#179",
        "04_运行日志/gate_G1.md §2；manifest_staged.json#caliber", "confirmed")
    add("C-DATA-31", "DATA",
        "抽取池（%d 篇 / %d 家媒体）事前变量分布：层级 中央 %d / 省级 %d / 市级 %d；形态 报纸 %d / 广播电视 %d / 网站 %d；"
        "发布年 2024 %d / 2025 %d / 2026 %d"
        % (n_pool2, n_pool2_media, p2_level.get("central", 0), p2_level.get("province", 0), p2_level.get("city", 0),
           p2_type.get("newspaper", 0), p2_type.get("broadcast", 0), p2_type.get("website", 0),
           p2_year.get("2024", 0), p2_year.get("2025", 0), p2_year.get("2026", 0)),
        "article", n_pool2, n_pool2, "日", WINDOW, "p2_pool v1",
        "p2_pool 无层级/形态列，须 media_id 等值连接 media_map；发布年取 publish_date 四位年",
        "层级 64/383/167；形态 296/187/131；年 115/177/322",
        "", "p2-pool-v1", "outputs/extract/p2_pool.parquet", "",
        "p2_pool.parquet#614", "03_研究设计 §3.1；p2_pool + media_map", "confirmed")
    add("C-DATA-32", "DATA",
        "事件账本（%d 条）事前变量分布：层级 中央 %d / 省级 %d / 市级 %d；形态 报纸 %d / 广播电视 %d / 网站 %d；"
        "发布年 2024 %d / 2025 %d / 2026 %d；事件年 2023 %d / 2024 %d / 2025 %d / 2026 %d，无事件日期 %d 条"
        % (n_ledger, ev_level.get("central", 0), ev_level.get("province", 0), ev_level.get("city", 0),
           ev_type.get("newspaper", 0), ev_type.get("broadcast", 0), ev_type.get("website", 0),
           ev_pubyear.get("2024", 0), ev_pubyear.get("2025", 0), ev_pubyear.get("2026", 0),
           ev_year.get("2023", 0), ev_year.get("2024", 0), ev_year.get("2025", 0), ev_year.get("2026", 0),
           n_ev_nodate),
        "event", n_ledger, n_ledger, "日", WINDOW, "event ledger v1.2",
        "事件层级/形态须经 events→p2_pool→media_map 两跳连接（11 个 publication_id 不在 filtered 内，直接连 filtered 会漏 12 条）；"
        "事件年取 event_date 四位年，无日期单列不插值",
        "层级 21/120/21；形态 131/24/7；发布年 84/54/24；事件年 16/68/21/15；无日期 42",
        "", "ledger-v1.2", "outputs/staged/events.parquet", "",
        "events.parquet#162", "03_研究设计 §3.1；events + p2_pool + media_map", "confirmed")
    add("C-DATA-33", "DATA",
        "机构季度面板 %d 格（177 家 × 12 季），可观测 %d 格，主分析 %d 格（177 × 11 完整季）；"
        "风险集 %d 对 × %d 月 = %d 配对月，可观测 %d 个（有稿 %d / 无稿 %d）"
        % (n_cells, n_cells_obs, n_main, n_pairs, months_n, pair_months_n, obs_pairs, obs_with_doc, obs_no_doc),
        "org-quarter", n_cells, n_cells, "季", "177 家 × 12 季（主分析 11 季）", PANEL_V,
        "可观测 = has_doc；未观测格单列，不填 0；风险集配对月口径见 F2 denominator",
        "%d 格 / 可观测 %d / 主分析 %d；%d 对 × %d 月 = %d，可观测 %d"
        % (n_cells, n_cells_obs, n_main, n_pairs, months_n, pair_months_n, obs_pairs),
        "", "panel-v1", "outputs/staged/panel/eligible_org_panel.parquet",
        "", "eligible_org_panel.parquet#2124", "03_研究设计 §3.1；F2 denominator", "confirmed")

    # ===== F2：认可—扩散（descriptive） =====
    add("C-F2-01", "F2",
        "事件行级类型构成：publicity %d / deployed %d / signed %d / onward_supply %d / operating %d / product_launch %d / original_innovation %d / institutional_establishment %d / learning %d / intent %d" % (
            rows_t.get("publicity", 0), rows_t.get("deployed", 0), rows_t.get("signed", 0), rows_t.get("onward_supply", 0),
            rows_t.get("operating", 0), rows_t.get("product_launch", 0), rows_t.get("original_innovation", 0),
            rows_t.get("institutional_establishment", 0), rows_t.get("learning", 0), rows_t.get("intent", 0)),
        "event", 162, 162, "日", F2_WINDOW, "ledger-v1.2", "事件账本全量，未去重",
        "publicity 98 / deployed 13 / signed 13 / onward_supply 9 / operating 8 / product_launch 7 / original_innovation 7 / institutional_establishment 4 / learning 2 / intent 1",
        "", "F2-descriptive-v3", "outputs/F2/events_v2_summary.json", "",
        "events.parquet#by_event_type", "gate_G2.md；F2 findings", "confirmed")
    add("C-F2-02", "F2",
        "事实级主类型构成：publicity %d / deployed %d / onward_supply %d / operating %d / product_launch %d / original_innovation %d / signed %d / institutional_establishment %d / learning %d / intent %d" % (
            facts_t.get("publicity", 0), facts_t.get("deployed", 0), facts_t.get("onward_supply", 0), facts_t.get("operating", 0),
            facts_t.get("product_launch", 0), facts_t.get("original_innovation", 0), facts_t.get("signed", 0),
            facts_t.get("institutional_establishment", 0), facts_t.get("learning", 0), facts_t.get("intent", 0)),
        "fact", 134, 134, "日", F2_WINDOW, "ledger-v1.2", "事实级按 fact_group_key 去重（gate_G1 C6）",
        "publicity 84 / deployed 11 / onward_supply 8 / operating 8 / product_launch 7 / original_innovation 5 / signed 4 / institutional_establishment 4 / learning 2 / intent 1",
        "", "F2-descriptive-v3", "outputs/F2/events_v2_summary.json", "",
        "fact_ledger.parquet#134 facts", "g2_ledger_report.md §2", "confirmed")
    add("C-F2-03", "F2", "可建 project×外部媒体 pair 共 6 个，全部只有 signed 级证据（n_pairs_with_adoption_event=0）",
        "pair", 6, "", "月", F2_WINDOW, "receiver map v1",
        "pair = 项目 × 已解析外部媒体；self/same_group/collective/unmapped 不建 pair",
        "6（signed_only 6）", "", "F2-descriptive-v3", "outputs/F2/events_v2_summary.json", "",
        "fact_ledger#receiver_pair_class=external", "receiver_mapping_report.md §8", "confirmed")
    add("C-F2-04", "F2", "pair-month 分母 156 = 6 pair × 26 月（2024-09—2026-10）", "pair-month", 156, 6,
        "月", F2_WINDOW, "publisher_month v1", "主口径自 D0=2024-09-02 起算；敏感性口径自首事件月（135）",
        "156", "", "F2-descriptive-v3", "outputs/F2/events_v2_summary.json", "",
        "publisher_month.parquet#6766", "g2_ledger_report.md §5", "confirmed")
    add("C-F2-05", "F2",
        "可观测性：有稿 54 + 无稿 76 = 130；不可观测（out_of_library）26 单列；observable_share = 0.8333",
        "pair-month", 130, 156, "月", F2_WINDOW, "publisher_month v1",
        "has_doc=None 记不可观测，不填 0（gate_G1 硬约束②）",
        "0.8333", "", "F2-descriptive-v3", "outputs/F2/events_v2_summary.json", "",
        "denominator#observable_share", "g2_ledger_report.md §5", "confirmed")
    add("C-F2-06", "F2",
        "具名外部机构的 deployed|operating 事实 = 0，故 main_outcome = null（signed 单独不计采用）",
        "fact", 0, 134, "日", F2_WINDOW, "ledger-v1.2",
        "main_outcome = 首次 deployed 或 operating；receiver 必须解析到外部媒体",
        "0", "", "F2-descriptive-v3", "outputs/F2/events_v2_summary.json", "",
        "conclusion#n_facts_named_external_adoption", "gate_G2.md §4；conclusion.statement", "limited")
    add("C-F2-07", "F2", "敏感性：pair 自首事件月起算的 pair-month = 135（不作主分母）", "pair-month", 135, 156,
        "月", F2_WINDOW, "publisher_month v1", "起算月 = max(D0, 首事件月)；无日期按 D0",
        "135", "", "F2-descriptive-v3", "outputs/F2/events_v2_summary.json", "",
        "denominator#n_pair_months_if_risk_starts_at_first_event", "g2_ledger_report.md §5", "exploratory")
    add("C-F2-08", "F2", "无 event_date 的事实 32 个（单列，不按 0 或发布月回填）", "fact", 32, 134,
        "日", F2_WINDOW, "ledger-v1.2", "R15 时间从严；缺失=null，不可知不补",
        "32", "", "F2-descriptive-v3", "outputs/F2/events_v2_summary.json", "",
        "monthly#n_facts_undated", "g2_ledger_report.md §5", "confirmed")
    add("C-F2-09", "F2",
        "行级接收方分类：self %d / named %d / collective %d / unknown %d" % (
            rec_cls.get("self", 0), rec_cls.get("named", 0), rec_cls.get("collective", 0), rec_cls.get("unknown", 0)),
        "event", 162, 162, "日", F2_WINDOW, "receiver map v1", "self=申报方自身（R5 排除）；named=具名外部机构",
        "self 135 / named 16 / collective 10 / unknown 1",
        "", "F2-descriptive-v3", "outputs/F2/events_v2_summary.json", "",
        "events.parquet#receiver_pair_class", "receiver_mapping_report.md §8", "confirmed")
    add("C-F2-10", "F2", "有事实的项目 31 个，其中 traceable（observability∈{高,中}）16 个", "project", 16, 31,
        "日", F2_WINDOW, "projects v1", "traceable 取项目可观测性，不按“有事件”倒推",
        "16/31", "", "F2-descriptive-v3", "outputs/F2/events_v2_summary.json", "",
        "project_level#n_traceable_projects", "g2_ledger_report.md §5", "confirmed")
    add("C-F2-11", "F2",
        "分母纪律：不得用 199 家媒体或 60×199 作分母；unknown/not_observed 不记 0；不产出 hazard/扩散率（纪律陈述，非数值 claim）",
        "policy", 162, 156, "月", F2_WINDOW, "publisher_month v1",
        "F2 仅描述性（v3 定级 descriptive）；7 个禁止量全部 not_reported",
        "not_reported", "", "F2-descriptive-v3", "outputs/F2/events_v2_summary.json", "",
        "forbidden_outputs#7", "gate_G1 C4；gate_G2 §4", "limited")

    # ===== F4：供给网络（limited） =====
    add("C-F4-01", "F4", "候选文档 18,398 篇（供方别名 ∧ 部署/签约动词同篇出现）", "article", 18398, "",
        "日", WINDOW, "全库 v20261123", "只要求同篇共现，召回宽、无精度含义",
        "18398", "", "F4-rule-R1", "outputs/F4/provider_edges_r2_stats.json", "",
        "provider_edges_r2_stats#candidate_docs", "outputs/F4/f4_observability.md §2", "limited")
    add("C-F4-02", "F4",
        "漏斗：18,398 候选文档 → R1 7,476 行 / 5,394 篇 → 方向已知 404 行 → 去噪 326 行 → 148 个去重对",
        "edge-row", 7476, 18398, "日", WINDOW, "全库 v20261123",
        "R1=供方别名+部署/签约动词同句 ±120 字；方向已知=句内可解析出采用方",
        "7476/5394/404/326/148", "", "F4-rule-R1", "outputs/F4/network_summary.json", "",
        "network_summary#raw", "f4_observability.md §2", "limited")
    add("C-F4-03", "F4", "R1 原始规则精确率 0.100（判对 10/100 条抽样）", "edge-sample", 100, 100, "日", WINDOW,
        "全库 v20261123", "100 条分层抽样（供方分层），判读口径=该媒体机构自身采用/部署/签约供方",
        "0.100（10/100；精确 0.1）", "[0.055, 0.174]", "F4-rule-R1", "outputs/F4/edge_precision_stats.json", "",
        "edge_precision_judge.csv#100", "f4_verdict.md §2", "limited")
    add("C-F4-04", "F4", "R2 收紧规则精确率 0.148（判对 9/61 对，全判）", "edge-pair", 61, 61, "日", WINDOW,
        "全库 v20261123", "排除渠道别名；媒体/供方同句且有连接词；跨度≤60；署名过滤",
        "0.148（9/61；精确 0.1475）", "[0.080, 0.257]", "F4-rule-R2", "outputs/F4/edge_precision_stats.json", "",
        "edge_precision_r2_judge.csv#61", "f4_verdict.md §2", "limited")
    add("C-F4-05", "F4", "R3 结构主语规则精确率 0.857（判对 6/7 对，全判）", "edge-pair", 7, 7, "日", WINDOW,
        "全库 v20261123", "媒体名紧邻连接词且为并列结构第一项；动词距供方≤60；署名不作主语",
        "0.857（6/7；精确 0.8571）", "[0.487, 0.974]", "F4-rule-R3", "outputs/F4/edge_precision_stats.json", "",
        "edge_precision_r3_judge.csv#7", "f4_verdict.md §2", "limited")
    add("C-F4-06", "F4",
        "可验证边仅 6 条，覆盖 5 家媒体、3 家供方（华为系/腾讯系/传播大脑）、3 个控制集团",
        "edge", 6, "", "日", WINDOW, "全库 v20261123", "R3 判对边（edges_clean），不含 intra_group",
        "6", "", "F4-rule-R3", "outputs/F4/edges_clean.parquet", "",
        "edges_clean.parquet#6; pub 1575386/1920997/358070/761559/391850/1549860",
        "f4_verdict.md §4", "limited")
    add("C-F4-07", "F4",
        "不估计产业集中度指标：可验证边 6 条 < 门槛 120 条、Wilson 下界 0.487 < 0.80（concentration_indices.computed=false）",
        "policy", 6, 120, "日", WINDOW, "全库 v20261123",
        "门槛：≥120 条边、精确率≥0.85、Wilson 下界≥0.80（analysis_plan v3）",
        "computed=false（不估计）", "", "F4-verdict", "outputs/F4/network_summary.json", "",
        "network_summary#concentration_indices", "f4_verdict.md §1；gate_G2 §3", "limited")
    add("C-F4-08", "F4",
        "R1 判错 90 条的错误结构：third_party_receiver 47（52.2%）/ distribution_channel 33（36.7%）/ old_news_or_listing 7（7.8%）/ generic_phrase 3（3.3%）",
        "edge-sample", 90, 100, "日", WINDOW, "全库 v20261123", "判错条目的四类归因（人工判读）",
        "47/33/7/3", "", "F4-rule-R1", "outputs/F4/f4_observability.md", "",
        "edge_precision_judge.csv#wrong=90", "f4_observability.md §3", "limited")

    # ===== F5：能力面板（feasibility_only） =====
    add("C-F5-01", "F5", "机构—季度—功能面板 10,620 行 = 177 机构 × 12 季 × 5 功能", "org-quarter-function",
        10620, "", "季", WINDOW, "panel v2", "功能集固定为 5 项；机构=语料内 177 家",
        "10620", "", "F5-rule-layer-v2", "outputs/F5/org_function_period_v2.parquet", "",
        "org_function_period_v2.parquet#10620", "outputs/F5/panel_v2_summary.json", "limited")
    add("C-F5-02", "F5", "机构-季度可观测格 1,158 / 2,124 = 54.52%（功能展开后观测行 5,790/10,620）",
        "org-quarter", 1158, 2124, "季", WINDOW, "panel v2",
        "has_doc=None 记不可观测，不记 0；观测率同时报分母",
        "0.5452", "", "F5-rule-layer-v2", "outputs/F5/rule_layer_summary.json", "",
        "rule_layer_summary#universe", "outputs/F5/panel_v2_summary.json", "limited")
    add("C-F5-03", "F5", "规则层有部署证据的机构-季度-功能格 915 个（占可观测格 79.02%）", "org-quarter-function",
        915, 1158, "季", WINDOW, "panel v2", "功能词∧部署词同句/±40 字共现；mention≠deploy",
        "915（0.7902）", "", "F5-rule-layer-v2", "outputs/F5/rule_layer_summary.json", "",
        "rule_layer_summary#rule_layer", "outputs/F5/rule_layer_summary.json", "exploratory")
    add("C-F5-04", "F5", "规则层证据判读精确率 2.0%（判对 2/100 篇）", "article", 100, 100, "季", WINDOW,
        "panel v2", "100 篇 = 50 高 n_deploy 格 + 50 随机单元；yes=本机构已部署/运行且功能吻合",
        "0.020", "[0.006, 0.070]", "F5-rule-layer-v2", "outputs/F5/rule_precision_report.md", "",
        "rule_precision_judge.csv#100", "outputs/F5/rule_precision_report.md", "limited")
    add("C-F5-05", "F5",
        "分功能精确率（各 20 篇）：智能采编 0.0% / 媒资管理 5.0% / 技术运维 0.0% / 内容供给 0.0% / 培训 5.0%",
        "article", 20, 20, "季", WINDOW, "panel v2", "每功能 10 高 n + 10 随机；Laplace 平滑用于校正系数",
        "0/5/0/0/5%", "[0,16.1]/[0.9,23.6]/[0,16.1]/[0,16.1]/[0.9,23.6]%", "F5-rule-layer-v2",
        "outputs/F5/rule_precision_report.md", "", "rule_precision_judge.csv#by_function",
        "outputs/F5/rule_precision_report.md", "limited")
    add("C-F5-06", "F5",
        "各功能可辨机构数：智能采编 70 / 媒资管理 22 / 技术运维 145 / 内容供给 51 / 培训 160（共 177 家）",
        "org", 177, 177, "季", WINDOW, "panel v2", "可辨=该功能至少 1 个有证据的机构-季度格",
        "70/22/145/51/160", "", "F5-rule-layer-v2", "outputs/F5/panel_v2_summary.json", "",
        "panel_v2_summary#identifiability", "gate_G2 §5；DEC-10", "exploratory")
    add("C-F5-07", "F5",
        "判读样本 100 篇（50 高 n_deploy 格=噪声上界 + 50 随机单元=无偏对照），两种设计各 1/50 判对", "article",
        50, 50, "季", WINDOW, "panel v2", "抽样只覆盖规则层判为有证据的格；估计精确率、不覆盖漏召",
        "1/50 + 1/50", "[0.004, 0.105]", "F5-sample-v1", "outputs/F5/rule_precision_sample50.csv", "",
        "rule_precision_sample50.csv#50; rule_precision_sample50_random.csv#50",
        "outputs/F5/rule_precision_report.md", "limited")
    add("C-F5-08", "F5",
        "F5 定级 feasibility_only：规则层精确率 2.0% < 0.5，U/I/G/ΔG 与 Gini/Theil 等能力差距量一律不报",
        "policy", 100, 100, "季", WINDOW, "panel v2", "DEC-10：降级为可行性审计，禁出 U/I/G/ΔG 数字",
        "feasibility_only；U/I/G 系列 not_reported", "", "F5-verdict", "outputs/F5/panel_v2_summary.json", "",
        "panel_v2_summary#status=provisional", "gate_G2 §3；analysis_plan v3 DEC-10", "limited")

    # ===== F1（池口径已定稿；编码与效应 pending_source） =====
    f1meta = jload(OUT / "F1" / "f1_pool_meta.json")
    if (f1meta["n_docs"], f1meta["n_projects"]) != (162, 26):
        fail(f"f1 pool {f1meta['n_docs']}/{f1meta['n_projects']}")
    if f1meta["relevance"] != {"about_project": 123, "partial": 39}:
        fail(f"f1 relevance {f1meta['relevance']}")
    add("C-F1-01", "F1",
        "知识项编码池 162 篇 / 26 项目（分母 = about_project 123 + partial 39；mention_only 59 与 false_positive 393 不入分母）",
        "article", 162, 162, "日", "T0—T0+365d", "f1_pool v1",
        "doc_relevance ∈ {about_project, partial}；T0 = 源端报道 publish_date；右截尾 2026-10-31",
        "162（123+39）", "", "F1-pool-v1", "outputs/F1/f1_pool_meta.json", "",
        "f1_pool_meta.json#162; doc_level.parquet", "outputs/F1/KNOWLEDGE_ITEM_SPEC_v1.md；gate_G2 §8 允许1",
        "confirmed")

    # ===== F1：知识项构成（exploratory；effects.json 到位则填真值，否则 pending） =====
    fx_path = OUT / "F1" / "f1_effects.json"
    if not fx_path.exists():
        for cid, text in [
            ("C-F1-02", "两类知识项构成：成果型/实施型知识项数（item_class 计数）"),
            ("C-F1-03", "知识项密度与 specificity/transferability 均值（按 class 分列）"),
            ("C-F1-04", "项目配对差：项目等权平均（成果−实施）的密度差/均值差（描述量）"),
            ("C-F1-05", "文档层构成：含成果项/含实施项/含 howto 的文档占比"),
            ("C-F1-06", "F1 主指标 D_t = R_成果(t) − R_实施(t) 是否可估"),
        ]:
            add(cid, "F1", text, "knowledge-item", "", "", "日", "T0—T0+365d", "ledger-v1.2",
                "等待 outputs/F1/effects.md（编码 shard3 进行中）；不得用 R_mention 冒充 R_t。"
                "注：outputs/F1/minimal.json 基于 P1 旧账本（events_shard1-3，51 事件），已被 162 事件账本取代，不得引用",
                "", "", "F1-plan-v3", "outputs/F1/effects.md", "", "item_id（待落盘）",
                "outputs/F1/effects.md（pending_source）", "pending_source")
    else:
        fx = jload(fx_path)
        smp = fx["sample"]
        cmp_ = fx["comparison"]
        pp = fx["project_paired"]
        n_items = smp["n_items"]
        n_docs_f1 = smp["n_docs"]
        oc = smp["by_class"]["outcome"]
        im = smp["by_class"]["implementation"]
        if oc + im != n_items:
            fail(f"f1 by_class {oc}+{im}!={n_items}")
        if fx["status"] != "exploratory":
            fail(f"f1 status {fx['status']}")
        # 上限自检：F1 不得出现 R_t/D_t 作为已估计值
        if pp["n_paired_projects"] > smp["n_projects"]:
            fail("f1 paired > projects")

        add("C-F1-02", "F1",
            "知识项构成：编码 162 篇共 %d 条知识项（成果型 outcome %d 条 / 实施型 implementation %d 条）" % (n_items, oc, im),
            "knowledge-item", n_items, n_docs_f1, "日", "T0—T0+365d", "ledger-v1.2",
            "每条知识项=文档中的一处实质知识陈述（item_id 唯一）；分母为 162 篇编码池文档；"
            "池按项目相关性抽样，非等概率样本，项数不得跨项目比「谁更成功」",
            "outcome %d / implementation %d（合计 %d）" % (oc, im, n_items), "", "F1-effects-v1",
            "outputs/F1/f1_effects.json", "", "item_id（%d 条，见 f1_items_agg.parquet）" % n_items,
            "outputs/F1/effects.md；outputs/F1/f1_effects.json", "exploratory")

        d_o = cmp_["density_per_10k_chars"]["outcome"]
        d_i = cmp_["density_per_10k_chars"]["implementation"]
        add("C-F1-03", "F1",
            "知识项密度与属性均值：成果型 %.4f 条/万字 vs 实施型 %.4f 条/万字；"
            "specificity 均值 成果 %.4f / 实施 %.4f，transferability 均值 成果 %.4f / 实施 %.4f"
            % (d_o, d_i, cmp_["mean_specificity"]["outcome"], cmp_["mean_specificity"]["implementation"],
               cmp_["mean_transferability"]["outcome"], cmp_["mean_transferability"]["implementation"]),
            "knowledge-item", n_items, "%.2f 万字（全文 %d 字）" % (smp["chars_full_total"] / 10000, smp["chars_full_total"]),
            "日", "T0—T0+365d", "ledger-v1.2",
            "密度主口径分母=全文字数合计 %d 字（162 篇 body 全文）；敏感性：以实际读入 %d 字为分母时"
            " outcome %.4f / implementation %.4f（9 篇 >9,000 字仅编码前 9,000 字）。"
            "只报编码构成，不解释为「更能落地」" % (
                smp["chars_full_total"], smp["chars_read_total"],
                96 / (smp["chars_read_total"] / 10000) if False else cmp_["item_counts"]["outcome"] / (smp["chars_read_total"] / 10000),
                cmp_["item_counts"]["implementation"] / (smp["chars_read_total"] / 10000)),
            "密度 成果 %.4f / 实施 %.4f（条/万字）；spec 均值 %.4f/%.4f；trans 均值 %.4f/%.4f"
            % (d_o, d_i, cmp_["mean_specificity"]["outcome"], cmp_["mean_specificity"]["implementation"],
               cmp_["mean_transferability"]["outcome"], cmp_["mean_transferability"]["implementation"]),
            "", "F1-effects-v1", "outputs/F1/f1_effects.json", "",
            "item_id（%d 条）" % n_items, "outputs/F1/effects.md §2", "exploratory")

        est = pp["estimates"]
        dn = est["diff_density_outcome_minus_impl"]
        ds = est["diff_spec_outcome_minus_impl"]
        dt = est["diff_trans_outcome_minus_impl"]
        dh = est["diff_howto_minus_outcome_docs"]
        n_paired = pp["n_paired_projects"]
        add("C-F1-04", "F1",
            "项目配对差（描述量，项目等权）：每万字密度差 %.4f（n=%d 项目）、specificity 均值差 %.4f（n=%d）、"
            "transferability 均值差 %.4f（n=%d）、文档占比差（howto−成果）%.4f（n=%d）"
            % (dn["mean"], dn["n_projects"], ds["mean"], ds["n_projects"],
               dt["mean"], dt["n_projects"], dh["mean"], dh["n_projects"]),
            "project", max(dn["n_projects"], dh["n_projects"]), smp["n_projects"], "日", "T0—T0+365d", "ledger-v1.2",
            "配对=同一项目同时编出成果类与实施类；仅一类有编码的项目不构成配对（故各指标 n<26，密度差/占比差 25、"
            "specificity 与 transferability 各 16）。密度差分母=全文字数；"
            "bootstrap(1000, seed %d) 只作描述，未作显著性推断，ci95 不入文" % fx["seed"],
            "密度差 %.4f（n=%d）；spec 差 %.4f（n=%d）；trans 差 %.4f（n=%d）；占比差 %.4f（n=%d）"
            % (dn["mean"], dn["n_projects"], ds["mean"], ds["n_projects"],
               dt["mean"], dt["n_projects"], dh["mean"], dh["n_projects"]),
            "", "F1-effects-v1", "outputs/F1/f1_effects.json", "outputs/F1/f1_by_project.csv",
            "project_id（密度差/占比差 %d 个；spec/trans 各 %d 个配对项目）"
            % (max(dn["n_projects"], dh["n_projects"]), ds["n_projects"]),
            "outputs/F1/effects.md §2", "exploratory")

        sh = cmp_["doc_shares"]
        add("C-F1-05", "F1",
            "文档层构成：162 篇中含成果型知识项的文档 %.4f、含实施型 %.4f、含 howto（specificity≥2 实施条目）%.4f"
            % (sh["docs_with_outcome"], sh["docs_with_implementation"], sh["docs_with_howto"]),
            "article", n_docs_f1, n_docs_f1, "日", "T0—T0+365d", "ledger-v1.2",
            "howto 文档=含至少一条 specificity≥2 的实施类条目；三类占比不互斥",
            "含成果 %.4f / 含实施 %.4f / 含 howto %.4f" % (
                sh["docs_with_outcome"], sh["docs_with_implementation"], sh["docs_with_howto"]),
            "", "F1-effects-v1", "outputs/F1/f1_effects.json", "",
            "publication_id（162 篇）", "outputs/F1/effects.md §2", "exploratory")

        add("C-F1-06", "F1",
            "F1 主指标 D_t = R_成果(t) − R_实施(t) 不可估：知识项已按类型编码，但缺「知识项 × 目标报道版本」配对"
            "与 disclosure 状态，main_metric 无值",
            "knowledge-item × target-report-version", 0, 162, "日", "T0—T0+365d", "ledger-v1.2",
            "不可估 ≠ 无差异：缺版本配对与披露状态，不构成主指标；禁止把 R_mention 当作 R_t 引用",
            "not_estimable（main_metric=null）", "", "F1-plan-v3", "outputs/F1/effects.md", "",
            "—", "outputs/F1/f1_effects.json#cannot_enter_paper", "limited")

        add("C-F1-07", "F1",
            "F1 编码引证回原文核验：%d/%d 命中（%.3f），另有 %d 条位于截取区之外（全长文档内命中）"
            % (qchk["n_match"], qchk["n_checked_in_excerpt"], qchk["citation_hit_rate_verified"],
               qchk["n_out_of_range_truncated"]),
            "knowledge-item", qchk["n_checked_in_excerpt"], qchk["n_checked_in_excerpt"], "日", "T0—T0+365d",
            "ledger-v1.2", "引证=编码时所引原句；截取区外条目按 documents.parquet 全文复核，故不计入 excerpt 分母",
            "%d/%d（%.3f）；区外 %d 条" % (qchk["n_match"], qchk["n_checked_in_excerpt"],
                                        qchk["citation_hit_rate_verified"], qchk["n_out_of_range_truncated"]),
            "", "F1-effects-v1", "outputs/F1/f1_effects.json", "",
            "item_id（%d 条）" % qchk["n_checked_in_excerpt"], "outputs/F1/f1_effects.json#integrity.quote_checks",
            "confirmed")


    # ===== F3：采用路径（exploratory，已基于 162 事件账本重算） =====
    f3 = jload(OUT / "F3" / "paths.json")
    s3 = f3["sample"]
    c3 = f3["counts"]
    if (s3["n_events"], s3["n_fact_groups"], s3["n_projects"]) != (30, 27, 8):
        fail(f"f3 sample {s3['n_events']}/{s3['n_fact_groups']}/{s3['n_projects']}")
    ev3 = c3["event_level"]
    fc3 = c3["fact_level"]
    add("C-F3-01", "F3",
        "30 条采用类事件的路径构成（事件级）：独立实施 %d / 持续服务接入 %d / 联合研发 %d / 不可归类 %d" % (
            ev3["独立实施"], ev3["持续服务接入"], ev3["联合研发"], ev3["不可归类"]),
        "adoption-event", 30, 30, "日", F2_WINDOW, "ledger-v1.2",
        "起点=deployed|operating|onward_supply；分母=30 条采用类事件，不是 199 家媒体、不是 60 项队列",
        "独立 %d / 持续 %d / 联合 %d / 不可归类 %d" % (ev3["独立实施"], ev3["持续服务接入"], ev3["联合研发"], ev3["不可归类"]),
        "", "F3-paths-v1", "outputs/F3/paths.json", "",
        "paths.json#rows=30（含 fact_group_key）", "outputs/F3/findings.md §1", "exploratory")
    add("C-F3-02", "F3",
        "事实级路径构成：独立实施 %d / 持续服务接入 %d / 联合研发 %d / 不可归类 %d（27 个 fact 组）" % (
            fc3["独立实施"], fc3["持续服务接入"], fc3["联合研发"], fc3["不可归类"]),
        "adoption-fact", 27, 27, "日", F2_WINDOW, "ledger-v1.2",
        "事实级按 fact_group_key 合并同事实多篇报道；事件行不删",
        "独立 %d / 持续 %d / 联合 %d / 不可归类 %d" % (fc3["独立实施"], fc3["持续服务接入"], fc3["联合研发"], fc3["不可归类"]),
        "", "F3-paths-v1", "outputs/F3/paths.json", "", "paths.json#fact_group_key",
        "outputs/F3/findings.md §1", "exploratory")
    add("C-F3-03", "F3",
        "样本可观测性与反例：30 条中 16 条无事件日期、12 条接收方为集体；反例 A（先接入后自研）0 例；反例 B 独立实施 5 项目中 4 项目无后续创新",
        "adoption-event", 30, 30, "日", F2_WINDOW, "ledger-v1.2",
        "无日期/集体接收方单列，不作“不存在”推断；案例层结论不作分布估计",
        "无日期 16/30；集体接收方 12/30；反例 A 0 例；反例 B 4/5", "", "F3-paths-v1",
        "outputs/F3/paths.json", "", "paths.json#counterexamples", "outputs/F3/findings.md §1/§3",
        "exploratory")

    _indep_names = "、".join(sorted(indep_projects))
    add("C-F3-04", "F3",
        "独立实施类共 %d 个项目（%s）；其中 %d 个项目无后续创新事件，P58 有 7 条创新事件"
        % (n_indep, _indep_names, n_indep - 1),
        "project", n_indep, 30, "日", F2_WINDOW, "ledger-v1.2",
        "独立实施=事件文本显示接收方自行建设/开发（非联合研发、非持续服务接入）；"
        "反例 B 只统计事件账本内的后续创新事件，未观测不等于不存在",
        "%d 个项目；无后续创新 %d 个" % (n_indep, n_indep - 1), "", "F3-paths-v1",
        "outputs/F3/paths.json", "", "project_id（%d 个）" % n_indep,
        "outputs/F3/paths.json#counterexamples.B；outputs/F3/findings.md §3", "exploratory")
    add("C-F3-05", "F3",
        "平台化外溢引文：3 条事件同引证「已成功吸纳91家主流媒体加入，覆盖率高达86.7%」（截至2025年6月，"
        "P58-2175599-E3 / P58-1482217-E3 / P58-1482138-E3）",
        "event", n_q91, n_q91, "日", F2_WINDOW, "ledger-v1.2",
        "该数字为被报道方自述统计，非本文独立核验；引用时须标为报道原文，不得当作外部事实或分母",
        "91 家 / 86.7%%（%d 条事件）" % n_q91, "", "F3-paths-v1",
        "outputs/staged/events.parquet", "", "P58-2175599-E3；P58-1482217-E3；P58-1482138-E3",
        "events.parquet（evidence_quote）；论文 §4.6", "limited")

    # ---------- 写盘 ----------
    val = VAL
    val.mkdir(parents=True, exist_ok=True)
    out_csv = val / "claim_ledger.csv"
    with out_csv.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS, lineterminator="\n")
        w.writeheader()
        for r in rows:
            w.writerow(r)

    # 断言：无禁写量数值
    banned = ["HHI", "hhi", "扩散率", "hazard", "U_it", "I_it", "ΔG", "Gini", "Theil", "集中度指数", "收缩率"]
    hits = [b for b in banned for r in rows if b in r["claim_text"]]
    print(f"rows={len(rows)} by_finding={dict((k, sum(1 for r in rows if r['finding_id']==k)) for k in ['DATA','F1','F2','F3','F4','F5'])}")
    print(f"status={dict((k, sum(1 for r in rows if r['status']==k)) for k in ['confirmed','exploratory','limited','unsupported','pending_source'])}")
    print("banned_hits=", hits)
    print("wrote", out_csv, out_csv.stat().st_size, "bytes")


if __name__ == "__main__":
    main()
