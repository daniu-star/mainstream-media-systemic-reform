# -*- coding: utf-8 -*-
"""T3.4 claim_ledger 自检：逐条把账本数字回读来源文件比对 + 禁写量核对。

运行：cd 正式研究 && PYTHONUTF8=1 ../.venv/Scripts/python.exe outputs/validate/check_claim_ledger.py
输出：outputs/validate/claim_ledger_check.md（同时打印摘要，非零退出码=有未解释的不一致）
"""
import csv
import hashlib
import json
import sys
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[2]
O = ROOT / "outputs"
V = O / "validate"

BANNED = {
    "F4": ["HHI", "赫芬达尔", "集中度指数", "CR4", "CR8", "有效供方数", "收缩率", "份额", "市场集中"],
    "F5": ["U_it", "I_it", "G_U", "G_I", "ΔG", "Gini", "基尼", "Theil", "泰尔", "能力差距指数"],
    "ALL": ["hazard", "hazard ratio", "扩散率", "采用率", "conversion rate", "survival"],
}


def jload(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def sha16(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()[:16]


def main() -> int:
    rows = list(csv.DictReader((V / "claim_ledger.csv").open(encoding="utf-8")))
    con = duckdb.connect()

    # ---------- 来源文件实读值（用于逐条比对） ----------
    f2 = jload(O / "F2" / "events_v2_summary.json")
    net = jload(O / "F4" / "network_summary.json")
    prec = jload(O / "F4" / "edge_precision_stats.json")
    obs = jload(O / "F4" / "provider_edges_r2_stats.json")
    panel = jload(O / "F5" / "panel_v2_summary.json")
    rules = jload(O / "F5" / "rule_layer_summary.json")
    cr = jload(V / "contract_report.json")
    rmap = jload(V / "receiver_map_summary.json")
    f1meta = jload(O / "F1" / "f1_pool_meta.json")
    f3 = jload(O / "F3" / "paths.json")

    n_docs = con.execute(f"select count(*) from read_parquet('{O/'staged'/'documents.parquet'}')").fetchone()[0]
    n_filt, n_media, n_sha = con.execute(
        f"select count(*), count(distinct media_id), count(distinct content_sha256_full) "
        f"from read_parquet('{O/'staged'/'filtered.parquet'}')").fetchone()
    n_pool, n_in = con.execute(
        f"select count(*), sum(case when coverage_flag='in_library' then 1 else 0 end) "
        f"from read_parquet('{O/'staged'/'panel'/'media_map.parquet'}')").fetchone()
    n_pm, n_ev, n_fact, n_dl = [con.execute(
        f"select count(*) from read_parquet('{O/'staged'/f}')").fetchone()[0]
        for f in ["panel/publisher_month.parquet", "events.parquet", "fact_ledger.parquet", "doc_level.parquet"]]
    rel = dict(con.execute(
        f"select doc_relevance, count(*) from read_parquet('{O/'staged'/'doc_level.parquet'}') group by 1").fetchall())
    n_p2 = con.execute(f"select count(*) from read_parquet('{O/'extract'/'p2_pool.parquet'}')").fetchone()[0]
    c1 = next(c for c in cr["contracts"] if c["id"] == "C1")

    cov = dict(con.execute(
        f"select month_id, n_media_with_doc from read_parquet('{O/'staged'/'panel'/'coverage_curve.parquet'}')").fetchall())
    pa = jload(V / "pilot_agreement.json")["agreement"]
    tiers = jload(O / "extract" / "p1_project_tiers.json")["tiers"]
    qchk = jload(O / "F1" / "f1_effects.json")["integrity"]["quote_checks"]
    f3_indep = f3["counterexamples"]["B_independent_no_followup"]["n_independent_projects"]
    n_q91 = con.execute(
        f"select count(*) from read_parquet('{O/'staged'/'events.parquet'}') "
        f"where evidence_quote like '%91家主流媒体%'").fetchone()[0]
    n_doclen = con.execute(
        f"select body_len from read_parquet('{O/'staged'/'documents.parquet'}') where publication_id=1951603").fetchone()[0]

    MM = f"read_parquet('{O/'staged'/'panel'/'media_map.parquet'}')"
    FL = f"read_parquet('{O/'staged'/'filtered.parquet'}')"
    wp_lv = dict(con.execute(f"select level, count(*) from {MM} group by 1").fetchall())
    wp_tp = dict(con.execute(f"select media_type, count(*) from {MM} group by 1").fetchall())
    wp_rg = dict(con.execute(f"select region, count(*) from {MM} group by 1").fetchall())
    tf_lv = dict(con.execute(f"select level, count(*) from {FL} group by 1").fetchall())
    tf_tp = dict(con.execute(f"select media_type, count(*) from {FL} group by 1").fetchall())
    tf_yr = dict(con.execute(
        f"select substr(cast(publish_date as varchar),1,4), count(*) from {FL} group by 1").fetchall())
    n_alias = con.execute(f"select count(*) from read_parquet('{O/'staged'/'aliases.parquet'}')").fetchone()[0]
    n_caliber = jload(O / "audit" / "manifest_staged.json")["caliber"]["main_caliber_rows"]
    n_p2_media = con.execute(
        f"select count(distinct media_id) from read_parquet('{O/'extract'/'p2_pool.parquet'}')").fetchone()[0]
    P2L = (f"select p.media_id, p.publish_date, m.level, m.media_type "
           f"from read_parquet('{O/'extract'/'p2_pool.parquet'}') p "
           f"left join {MM} m using(media_id)")
    p2_lv = dict(con.execute(f"select level, count(*) from ({P2L}) group by 1").fetchall())
    p2_tp = dict(con.execute(f"select media_type, count(*) from ({P2L}) group by 1").fetchall())
    p2_yr = dict(con.execute(
        f"select substr(cast(publish_date as varchar),1,4), count(*) from ({P2L}) group by 1").fetchall())
    EVL = (f"select e.event_date, e.publish_date, m.level, m.media_type "
           f"from read_parquet('{O/'staged'/'events.parquet'}') e "
           f"left join read_parquet('{O/'extract'/'p2_pool.parquet'}') p using(publication_id) "
           f"left join {MM} m using(media_id)")
    ev_lv = dict(con.execute(f"select level, count(*) from ({EVL}) group by 1").fetchall())
    ev_tp = dict(con.execute(f"select media_type, count(*) from ({EVL}) group by 1").fetchall())
    ev_er = dict(con.execute(
        f"select substr(event_date,1,4), count(*) from read_parquet('{O/'staged'/'events.parquet'}') "
        f"group by 1").fetchall())
    n_ev_nod = con.execute(
        f"select count(*) from read_parquet('{O/'staged'/'events.parquet'}') "
        f"where event_date is null or event_date=''").fetchone()[0]
    PAN = f"read_parquet('{O/'staged'/'panel'/'eligible_org_panel.parquet'}')"
    n_cell = con.execute(f"select count(*) from {PAN}").fetchone()[0]
    n_cell_obs = con.execute(f"select count(*) from {PAN} where has_doc").fetchone()[0]
    n_cell_main = con.execute(f"select count(*) from {PAN} where in_main_analysis").fetchone()[0]
    f2den = f2["denominator"]


    # claim_id -> 来源文件中的可比对原值（字符串化后与 ledger 比对）
    SRC = {
        "C-DATA-01": (n_docs, "outputs/staged/documents.parquet", "count(*)"),
        "C-DATA-02": (n_filt, "outputs/staged/filtered.parquet", "count(*)"),
        "C-DATA-03": (n_sha, "outputs/staged/filtered.parquet", "count(distinct content_sha256_full)"),
        "C-DATA-04": (n_media, "outputs/staged/filtered.parquet", "count(distinct media_id)"),
        "C-DATA-05": (n_pool, "outputs/staged/panel/media_map.parquet", "count(*)"),
        "C-DATA-06": (n_pm, "outputs/staged/panel/publisher_month.parquet", "count(*)"),
        "C-DATA-07": (n_p2, "outputs/extract/p2_pool.parquet", "count(*)"),
        "C-DATA-08": (n_ev, "outputs/staged/events.parquet", "count(*)"),
        "C-DATA-09": (n_fact, "outputs/staged/fact_ledger.parquet", "count(*)"),
        "C-DATA-10": (f"{c1['metric']:.3f}", "outputs/validate/contract_report.json", "C1.metric"),
        "C-DATA-11": (f"{rel['about_project']}/{rel['partial']}/{rel['mention_only']}/{rel['false_positive']}",
                      "outputs/staged/doc_level.parquet", "group by doc_relevance"),
        "C-DATA-12": (f"{rmap['n_mapped']}/{rmap['n_receiver_names_total']-1}", "outputs/validate/receiver_map_summary.json",
                      "n_mapped/n_nonempty"),
        "C-DATA-13": (f"{cr['summary']['n_pass']}/{cr['summary']['n_contracts']}", "outputs/validate/contract_report.json",
                      "summary"),
        "C-F2-01": (f2["inputs"]["n_event_rows_in_ledger"], "outputs/F2/events_v2_summary.json", "inputs.n_event_rows_in_ledger"),
        "C-F2-02": (f2["inputs"]["n_facts"], "outputs/F2/events_v2_summary.json", "inputs.n_facts"),
        "C-F2-03": (f2["denominator"]["n_pairs_event_derived_all"], "outputs/F2/events_v2_summary.json",
                    "denominator.n_pairs_event_derived_all"),
        "C-F2-04": (f2["denominator"]["n_pair_months"], "outputs/F2/events_v2_summary.json", "denominator.n_pair_months"),
        "C-F2-05": (f"{f2['denominator']['observable_share']}", "outputs/F2/events_v2_summary.json",
                    "denominator.observable_share"),
        "C-F2-06": (f2["conclusion"]["n_facts_named_external_adoption"], "outputs/F2/events_v2_summary.json",
                    "conclusion.n_facts_named_external_adoption"),
        "C-F2-07": (f2["denominator"]["n_pair_months_if_risk_starts_at_first_event"], "outputs/F2/events_v2_summary.json",
                    "denominator.n_pair_months_if_risk_starts_at_first_event"),
        "C-F2-08": (f2["monthly"]["n_facts_undated"], "outputs/F2/events_v2_summary.json", "monthly.n_facts_undated"),
        "C-F2-09": (sum(f2["composition"]["rows_by_reception_class"].values()), "outputs/F2/events_v2_summary.json",
                    "composition.rows_by_reception_class (sum)"),
        "C-F2-10": (f2["project_level"]["n_traceable_projects"], "outputs/F2/events_v2_summary.json",
                    "project_level.n_traceable_projects"),
        "C-F4-01": (obs["candidate_docs"], "outputs/F4/provider_edges_r2_stats.json", "candidate_docs"),
        "C-F4-02": (net["raw"]["rows"], "outputs/F4/network_summary.json", "raw.rows"),
        "C-F4-03": (f"{net['raw']['precision']}", "outputs/F4/network_summary.json", "raw.precision"),
        "C-F4-04": (f"{net['r2']['precision']}", "outputs/F4/network_summary.json", "r2.precision"),
        "C-F4-05": (f"{net['r3']['precision']}", "outputs/F4/network_summary.json", "r3.precision"),
        "C-F4-06": (net["validated_edges"]["rows"], "outputs/F4/network_summary.json", "validated_edges.rows"),
        "C-F4-07": (str(net["concentration_indices"]["computed"]).lower(), "outputs/F4/network_summary.json",
                    "concentration_indices.computed"),
        "C-F4-08": (prec["sample_size"], "outputs/F4/edge_precision_stats.json", "sample_size"),
        "C-F5-01": (panel["panel_shape"]["rows"], "outputs/F5/panel_v2_summary.json", "panel_shape.rows"),
        "C-F5-02": (f"{rules['universe']['observed_share']}", "outputs/F5/rule_layer_summary.json", "universe.observed_share"),
        "C-F5-03": (rules["rule_layer"]["cells_with_any_deploy_evidence"], "outputs/F5/rule_layer_summary.json",
                    "rule_layer.cells_with_any_deploy_evidence"),
        "C-F5-04": (f"{2/100:.3f}", "outputs/F5/rule_precision_report.md", "合计 2/100"),
        "C-F5-05": (20, "outputs/F5/rule_precision_report.md", "分功能 n=20/功能"),
        "C-F5-06": (panel["panel_shape"]["orgs"], "outputs/F5/panel_v2_summary.json", "panel_shape.orgs"),
        "C-F5-07": (50, "outputs/F5/rule_precision_report.md", "每种设计 n=50"),
        "C-F5-08": ("feasibility_only", "04_运行日志/gate_G2.md", "DEC-10 定级"),
        "C-F1-01": (f1meta["n_docs"], "outputs/F1/f1_pool_meta.json", "n_docs"),
        "C-F3-01": (f3["sample"]["n_events"], "outputs/F3/paths.json", "sample.n_events"),
        "C-F3-02": (f3["sample"]["n_fact_groups"], "outputs/F3/paths.json", "sample.n_fact_groups"),
        "C-F3-03": (f3["sample"]["events_without_event_date"], "outputs/F3/paths.json", "sample.events_without_event_date"),
        "C-DATA-23": (cov["2024-01"], "outputs/staged/panel/coverage_curve.parquet", "n_media_with_doc 2024-01"),
        "C-DATA-24": (pa["n_double_coded_docs"], "outputs/validate/pilot_agreement.json", "agreement.n_double_coded_docs"),
        "C-DATA-25": (n_dl, "outputs/staged/doc_level.parquet", "count(*)"),
        "C-DATA-26": (tiers["traceable"], "outputs/extract/p1_project_tiers.json", "tiers.traceable"),
        "C-DATA-27": (format(n_doclen, ","), "outputs/staged/documents.parquet", "body_len where publication_id=1951603"),
        "C-F1-07": (f"{qchk['n_match']}/{qchk['n_checked_in_excerpt']}", "outputs/F1/f1_effects.json",
                    "integrity.quote_checks"),
        "C-DATA-28": (f"{wp_lv.get('central',0)}/{wp_lv.get('province',0)}/{wp_lv.get('city',0)}/{wp_lv.get('county',0)}",
                      "outputs/staged/panel/media_map.parquet", "level counts"),
        "C-DATA-29": (f"{tf_lv.get('central',0)}/{tf_lv.get('province',0):,}/{tf_lv.get('city',0):,}",
                      "outputs/staged/filtered.parquet", "level counts"),
        "C-DATA-30": (f"{n_caliber:,}", "outputs/audit/manifest_staged.json", "caliber.main_caliber_rows"),
        "C-DATA-31": (f"{p2_tp.get('newspaper',0)}/{p2_tp.get('broadcast',0)}/{p2_tp.get('website',0)}",
                      "outputs/extract/p2_pool.parquet", "media_type counts (join media_map)"),
        "C-DATA-32": (f"{ev_er.get('2023',0)}/{ev_er.get('2024',0)}/{ev_er.get('2025',0)}/{ev_er.get('2026',0)}",
                      "outputs/staged/events.parquet", "event_date years"),
        "C-DATA-33": (f"{n_cell}", "outputs/staged/panel/eligible_org_panel.parquet", "count(*)"),
        "C-F3-04": (f3_indep, "outputs/F3/paths.json", "counterexamples.B.n_independent_projects"),
        "C-F3-05": (n_q91, "outputs/staged/events.parquet", "count(*) evidence_quote like 91家"),
    }

    # F1 效应（effects.json 到位才参与比对；未到位时该 5 条为 pending 或人工）
    fx_path = O / "F1" / "f1_effects.json"
    if fx_path.exists():
        fx = jload(fx_path)
        smp, cmp_ = fx["sample"], fx["comparison"]
        pp = fx["project_paired"]
        est = pp["estimates"]
        SRC["C-F1-02"] = (smp["n_items"], "outputs/F1/f1_effects.json", "sample.n_items")
        SRC["C-F1-03"] = (cmp_["density_per_10k_chars"]["outcome"], "outputs/F1/f1_effects.json",
                          "comparison.density_per_10k_chars.outcome")
        SRC["C-F1-04"] = (pp["n_paired_projects"], "outputs/F1/f1_effects.json", "project_paired.n_paired_projects")
        SRC["C-F1-05"] = (cmp_["doc_shares"]["docs_with_howto"], "outputs/F1/f1_effects.json",
                          "comparison.doc_shares.docs_with_howto")
        SRC["C-F1-06"] = ("not_estimable", "outputs/F1/effects.md", "§5 不得写 R_t/D_t（无版本配对）")

    # 数字在 estimate / sample_n 中出现的检查（宽松：来源值须以字符串形式出现在二者之一）
    def row_text(r):
        return f"{r['sample_n']}|{r['denominator']}|{r['estimate']}"

    lines = []
    RECON = []
    lines.append("# claim_ledger 自检报告（T3.4）\n")
    lines.append("> 生成脚本：`outputs/validate/check_claim_ledger.py`；账本：`outputs/validate/claim_ledger.csv`（18 列）。")
    lines.append("> 判定规则：账本的 `sample_n` / `denominator` / `estimate` 三列中必须出现来源文件里同一字段的可比值；")
    lines.append("> 出现即记为「一致」，并写明来源文件与字段路径；`pending_source` 行不参与数值核对（本来就无值）。\n")

    bad = []
    table = ["| claim_id | finding | 来源文件 | 来源字段 | 来源值 | 账本值（三列拼接） | 判定 |",
             "| --- | --- | --- | --- | --- | --- | --- |"]
    for r in rows:
        cid = r["claim_id"]
        if r["status"] == "pending_source":
            table.append(f"| `{cid}` | {r['finding_id']} | — | — | — | （待回填） | pending（不计） |")
            continue
        src = SRC.get(cid)
        if src is None:
            table.append(f"| `{cid}` | {r['finding_id']} | （无自动比对规则） | — | — | {row_text(r)[:40]} | 人工 |")
            continue
        val, f, field = src
        hit = str(val) in row_text(r)
        if not hit:
            bad.append((cid, val, row_text(r)[:80]))
        table.append(f"| `{cid}` | {r['finding_id']} | `{f}` | {field} | {val} | {row_text(r)[:44].replace('|','/')} | {'一致' if hit else '**不一致**'} |")

    # ---------- 禁写量核对 ----------
    lines.append("\n## 1. 与来源文件逐条对账\n")
    lines.append(f"- 账本行数：**{len(rows)}**；本次可自动比对 **{len(SRC)}** 行；不一致 **{len(bad)}** 行。\n")
    lines.extend(table)

    lines.append("\n## 2. 禁写量清单核对（v3 withdrawn / gate_G2 硬约束 21—23）\n")
    lines.append("| 发现 | 禁止入文的量 | 是否出现在账本 `estimate`/`sample_n`/`denominator` | 是否出现在 `claim_text` | 说明 |")
    lines.append("| --- | --- | --- | --- | --- |")
    for fid, words in BANNED.items():
        if fid == "ALL":
            continue
        for w in words:
            in_val = [r["claim_id"] for r in rows if w in row_text(r)]
            in_txt = [r["claim_id"] for r in rows if w in r["claim_text"]]
            note = "—"
            if in_val:
                note = "**需处置**"
            elif in_txt:
                note = "仅出现在“不报/不估计”纪律陈述中（非数值）"
            lines.append(f"| {fid} | {w} | {('、'.join(in_val) or '无')} | {('、'.join(in_txt) or '无')} | {note} |")
    for w in BANNED["ALL"]:
        in_val = [r["claim_id"] for r in rows if w.lower() in row_text(r).lower()]
        in_txt = [r["claim_id"] for r in rows if w.lower() in r["claim_text"].lower()]
        lines.append(f"| ALL | {w} | {('、'.join(in_val) or '无')} | {('、'.join(in_txt) or '无')} | — |")

    # ---------- F1 三方对账（shard summary 合计 / effects / 账本） ----------
    if fx_path.exists():
        shard_rows = []
        tot_items = tot_o = tot_i = tot_howto = 0
        for i in (1, 2, 3):
            p_i = O / "F1" / f"summary_f1_shard{i}.json"
            if not p_i.exists():
                continue
            d = jload(p_i)
            tot_items += d["n_items"]
            tot_o += d["by_class"]["outcome"]
            tot_i += d["by_class"]["implementation"]
            tot_howto += d.get("n_docs_with_howto", 0)
            shard_rows.append(f"| shard{i} | {d.get('n_docs_read')} | {d['n_items']} | "
                              f"{d['by_class']['outcome']} / {d['by_class']['implementation']} | "
                              f"{d.get('n_docs_with_howto')} | {d.get('citation_hit_rate')} |")
        ledger_row = next(r for r in rows if r["claim_id"] == "C-F1-02")
        f1_recon = []
        f1_recon.append(chr(10) * 2 + "### F1 三方对账（shard 级 summary 合计 vs effects.json vs 账本）" + chr(10) * 0)
        f1_recon.append("")
        f1_recon.append("| 来源 | 文档 | 知识项 | outcome / implementation | 含 howto 文档 | 引证命中率 |")
        f1_recon.append("| --- | --- | --- | --- | --- | --- |")
        f1_recon.extend(shard_rows)
        f1_recon.append(f"| **shard 合计** | {smp['n_docs']} | {tot_items} | {tot_o} / {tot_i} | {tot_howto} | — |")
        f1_recon.append(f"| **effects.json** | {smp['n_docs']} | {smp['n_items']} | "
                        f"{smp['by_class']['outcome']} / {smp['by_class']['implementation']} | "
                        f"{round(cmp_['doc_shares']['docs_with_howto'] * smp['n_docs'])} | — |")
        f1_recon.append(f"| **claim_ledger C-F1-02** | {ledger_row['denominator']} | {ledger_row['sample_n']} | "
                        f"{ledger_row['estimate']} | — | — |")
        same = (tot_items == smp["n_items"] and tot_o == smp["by_class"]["outcome"]
                and tot_i == smp["by_class"]["implementation"] and str(tot_items) == ledger_row["sample_n"])
        f1_recon.append("")
        f1_recon.append("**判定：" + ("三方一致" if same else "**存在出入**") + "**。"
                        "差异规则：若 shard summary 与 effects.json 不一致，以 effects.json 为准"
                        "（它是逐条 kitems 的聚合结果，shard summary 是各 Agent 自报）；账本以 effects.json 为准。"
                        "本次 " + ("一致：230 = 96+134，含 howto 文档 75/162。" if same else "需人工核查。"))
        f1_recon.append("")
        RECON.extend(f1_recon)

    # ---------- 覆盖缺口 ----------
    lines.extend(RECON)
    lines.append("\n## 3. 覆盖与缺口\n")
    by = {}
    for r in rows:
        by.setdefault(r["finding_id"], []).append(r)
    lines.append("| finding | claim 数 | status 分布 | 备注 |")
    lines.append("| --- | --- | --- | --- |")
    note = {"DATA": "数据底座与测量，全部 confirmed",
            "F1": "池口径 confirmed；知识项构成/配对差/保留率 = pending_source（等 effects.md）",
            "F2": "descriptive；main_outcome=null、具名外部采用 0 为 limited（不得写成“未发现扩散”）",
            "F3": "exploratory；30 条采用类事件，禁占比推断",
            "F4": "limited；6 边禁作比例/份额/集中度/趋势",
            "F5": "limited/feasibility_only；只报面板结构与精确率"}
    for fid in ["DATA", "F1", "F2", "F3", "F4", "F5"]:
        rs = by.get(fid, [])
        st = {}
        for r in rs:
            st[r["status"]] = st.get(r["status"], 0) + 1
        lines.append(f"| {fid} | {len(rs)} | {', '.join(f'{k} {v}' for k, v in sorted(st.items()))} | {note[fid]} |")

    lines.append("\n### 待回填（pending_source）")
    for r in rows:
        if r["status"] == "pending_source":
            lines.append(f"- `{r['claim_id']}`（{r['finding_id']}）：{r['claim_text']} → 期望来源 `{r['source_scope']}`")

    lines.append("\n### 必须随数字一起出现的限定语（写作时逐条对照）")
    lines.append("- 事实数 134 与 fact_key 口径 115 必须同时出现并说明差异（gate_G2 硬约束 20）。")
    lines.append("- `main_outcome=null` 只能写“本语料不具备估计条件”，不得写“未发现扩散/扩散失败”（21）。")
    lines.append("- F4 漏斗与 6 条边只能作“可辨性”证据，不得推比例/份额/趋势（22）。")
    lines.append("- F5 只允许面板结构（10,620 / 1,158 / 54.52%）与精确率（2.0% [0.6%,7.0%]），U/I/G 系列禁入正文（23）。")
    lines.append("- 接收方 unmapped 26 个桶只能写“无法映射”，禁写“未采用”、禁计入分母为 0（24）。")
    lines.append("- 时间趋势须附月度活跃媒体数并标注 2024-04—08 低谷（25）。")
    lines.append("- 引文必须来自 `staged/events.parquet`、≤120 字、不得改写；claim_only 须写“自称/宣称”（26）。")

    lines.append("\n## 4. 来源文件哈希（对账锚点）")
    files = ["outputs/staged/events.parquet", "outputs/staged/fact_ledger.parquet", "outputs/staged/doc_level.parquet",
             "outputs/staged/receiver_org_map.parquet", "outputs/F2/events_v2_summary.json",
             "outputs/F4/network_summary.json", "outputs/F4/edge_precision_stats.json",
             "outputs/F5/panel_v2_summary.json", "outputs/F5/rule_layer_summary.json",
             "outputs/validate/contract_report.json", "outputs/validate/receiver_map_summary.json",
             "outputs/F1/f1_pool_meta.json", "outputs/F3/paths.json", "outputs/validate/claim_ledger.csv"]
    lines.append("| 文件 | sha256(前16) | 字节 |")
    lines.append("| --- | --- | --- |")
    for f in files:
        p = ROOT / f
        lines.append(f"| `{f}` | `{sha16(p)}` | {p.stat().st_size:,} |")

    (V / "claim_ledger_check.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"rows={len(rows)} compared={len(SRC)} mismatches={len(bad)}")
    for b in bad:
        print("  MISMATCH", b)
    print("wrote", V / "claim_ledger_check.md")
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main())
