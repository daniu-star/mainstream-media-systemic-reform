# -*- coding: utf-8 -*-
"""task-11 补充：别名候选的"收紧规则"评估。

对 50 篇已判读样本 + 主口径候选全量（retrieval_log_v2, in_main_caliber），
计算若干候选规则的 精确率（样本内）与 覆盖（候选/文档/项目），
为 G1 条件 B 提供可执行的收紧方案。
"""
import json
from pathlib import Path

import duckdb
import pandas as pd

AUDIT = Path(__file__).resolve().parent
ROOT = AUDIT.parents[1]  # 正式研究/
JUDGED = AUDIT / "alias_precision_judged.csv"
OUT = AUDIT / "_alias_rule_eval.json"

SUFFIX = ("报业传媒集团", "报业集团", "传媒集团", "广电传媒集团", "出版传媒集团", "传媒有限公司",
          "股份有限公司", "有限公司", "报社", "报业", "集团", "中心", "出版社", "电视台", "广播电视台")


def unit_core(name: str) -> str:
    n = str(name).strip()
    for s in SUFFIX:
        if n.endswith(s) and len(n) - len(s) >= 4:
            return n[: -len(s)]
    return n


def load_docs(pids):
    con = duckdb.connect()
    con.execute("SET threads=8")
    con.execute("SET memory_limit='6GB'")
    q = ("SELECT publication_id, coalesce(title,'')||' '||coalesce(body_text,'') AS tb "
         "FROM 'outputs/staged/documents.parquet' WHERE publication_id IN (%s)"
         % ",".join(str(int(p)) for p in pids))
    df = con.execute(q).df()
    con.close()
    return dict(zip(df.publication_id.astype("int64"), df.tb))


def main():
    s = pd.read_csv(JUDGED, encoding="utf-8-sig")
    proj = pd.read_parquet(ROOT / "outputs/staged/projects.parquet")
    proj["unit_full"] = proj.applicant.astype(str)
    proj["unit_core"] = proj.applicant.map(unit_core)
    pmap = proj.set_index("project_id")[["project_name", "unit_full", "unit_core"]].to_dict("index")

    pids = sorted(set(s.publication_id.astype(int)))
    docs = load_docs(pids)

    ev = {e["sample_id"]: e for e in json.load(open(AUDIT / "_evidence.json", encoding="utf-8"))}

    rows = []
    for _, r in s.iterrows():
        tb = docs.get(int(r.publication_id), "")
        p = pmap[r.project_id]
        sig = dict(
            sample_id=r.sample_id, judged=int(r.judged_correct), loose=int(r.judge_loose),
            alias_risk=r.alias_risk, alias_type=r.alias_type, field=r.field,
            title_hit=bool(ev[r.sample_id]["n_term_in_title"] > 0),
            full_name_in_doc=bool(str(p["project_name"]) and str(p["project_name"]) in tb),
            unit_full_in_doc=bool(str(p["unit_full"]) and str(p["unit_full"]) in tb),
            unit_core_in_doc=bool(str(p["unit_core"]) and str(p["unit_core"]) in tb),
            body_len=r.body_excerpt.__len__() and int(ev[r.sample_id]["body_len"]),
        )
        rows.append(sig)
    sig_df = pd.DataFrame(rows)

    rules = {
        "R0 现状(全部主口径候选)": lambda d: pd.Series(True, index=d.index),
        "R1 排除栏目名/英文 alias": lambda d: ~d.alias_type.isin(["栏目名", "英文"]),
        "R2 R1 且 要求单位(核心名)同篇共现": lambda d: (~d.alias_type.isin(["栏目名", "英文"])) & d.unit_core_in_doc,
        "R3 仅 简称/产品名/变体/平台名 且 单位共现": lambda d: d.alias_type.isin(["简称", "产品名", "变体", "平台名"]) & d.unit_core_in_doc,
        "R4 R2 且 (标题命中 或 项目全称同篇)": lambda d: (~d.alias_type.isin(["栏目名", "英文"])) & d.unit_core_in_doc & (d.title_hit | d.full_name_in_doc),
        "R5 仅 项目全称同篇 或 单位共现+标题命中": lambda d: d.full_name_in_doc | (d.unit_core_in_doc & d.title_hit),
    }

    res = {}
    for name, f in rules.items():
        keep = f(sig_df)
        sub = sig_df[keep]
        k = int((sub.judged == 1).sum())
        n = len(sub)
        res[name] = dict(n_sample=n, k_sample=k, precision=(k / n if n else None), kept_ids=list(sub.sample_id))

    # 总体（主口径）候选池，用于覆盖率
    con = duckdb.connect()
    con.execute("SET threads=8")
    pop = con.execute("""
        SELECT publication_id, project_id, alias_type, alias_risk,
               CASE WHEN field='title' THEN TRUE ELSE FALSE END AS title_hit
        FROM 'outputs/staged/retrieval_log_v2.parquet'
        WHERE in_main_caliber AND alias_risk IN ('exact','low','medium') AND alias_type IS NOT NULL
    """).df()
    con.close()
    pop_docs = load_docs(sorted(set(pop.publication_id.astype(int))))
    pop = pop.assign(
        full_name_in_doc=[bool(str(pmap[p]["project_name"]) in pop_docs.get(int(d), ""))
                          for p, d in zip(pop.project_id, pop.publication_id)],
        unit_core_in_doc=[bool(str(pmap[p]["unit_core"]) in pop_docs.get(int(d), ""))
                          for p, d in zip(pop.project_id, pop.publication_id)],
    )
    for name, f in rules.items():
        keep = f(pop)
        sub = pop[keep]
        res[name].update(
            n_candidates=int(len(sub)),
            coverage_candidates=round(len(sub) / len(pop), 3) if len(pop) else None,
            n_docs=int(sub.publication_id.nunique()),
            n_projects=int(sub.project_id.nunique()),
        )

    OUT.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"主口径候选池 n={len(pop)} docs={pop.publication_id.nunique()} projects={pop.project_id.nunique()}")
    print(f"{'rule':46s} {'n_s':>4s} {'prec':>6s} {'cov':>7s} {'docs':>5s} {'proj':>5s}")
    for name, v in res.items():
        prec = f"{v['precision']:.3f}" if v["precision"] is not None else "  -  "
        print(f"{name:46s} {v['n_sample']:4d} {prec:>6s} {str(v['coverage_candidates']):>7s} "
              f"{str(v.get('n_docs','')):>5s} {str(v.get('n_projects','')):>5s}")

    # 误判清单供报告引用
    print("\n未通过 R2 的样本（即收紧后被剔除）:", [i for i, j in zip(sig_df.sample_id, sig_df.judged) if False] or "见 json")
    print("判 0 且 unit_core 未共现:", list(sig_df[(sig_df.judged == 0) & (~sig_df.unit_core_in_doc)].sample_id))
    print("判 1 但 unit_core 未共现（规则会误删）:", list(sig_df[(sig_df.judged == 1) & (~sig_df.unit_core_in_doc)].sample_id))
    return res


if __name__ == "__main__":
    main()
