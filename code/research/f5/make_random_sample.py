#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""随机单元样本：每功能随机 10 个 evidence cell、每格随机 1 篇（seed 42）。

与 make_precision_sample.py 的高 n 偏置样本互补：本脚本给出 cell 层无偏精确率估计。
输出 outputs/F5/rule_precision_sample50_random.csv
"""
from __future__ import annotations

import json
import re
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
import duckdb

CODE = Path(__file__).resolve().parent
ROOT = CODE.parents[1]
OUT = ROOT / "outputs" / "F5"
RULES = OUT / "org_quarter_function_rules.parquet"
DOCS = ROOT / "outputs" / "staged" / "documents.parquet"
SAMPLE = OUT / "rule_precision_sample50_random.csv"

sys.path.insert(0, str(CODE))
from make_precision_sample import FUNCS_CN, excerpt  # noqa: E402

FUNCS = ["F_EDIT", "F_ASSET", "F_OPS", "F_CONTENT", "F_TRAINING"]


def main() -> int:
    t0 = time.time()
    rng = np.random.default_rng(42)
    rules = pd.read_parquet(RULES)
    rules = rules[rules["org_observed_quarter"] == True]  # noqa: E712
    picked = []
    for fn in FUNCS:
        sub = rules[(rules["function_code"] == fn) & (rules["n_deploy_docs"].fillna(0) > 0)]
        cells = sub.to_dict("records")
        if not cells:
            continue
        idx = rng.choice(len(cells), size=min(10, len(cells)), replace=False)
        for i in idx:
            c = cells[int(i)]
            ids = c.get("sample_publication_ids")
            ids = [] if ids is None else list(ids)
            if not ids:
                continue
            pid = int(ids[int(rng.integers(0, len(ids)))])
            picked.append((c, pid))

    con = duckdb.connect()
    con.execute("SET threads=8; SET memory_limit='6GB';")
    all_ids = sorted({p for _, p in picked})
    docs = con.execute(
        "SELECT publication_id, title, publish_date, body_text FROM read_parquet('" + str(DOCS) + "') "
        "WHERE publication_id IN (" + ",".join(map(str, all_ids)) + ")"
    ).df()
    dmap = {int(r.publication_id): r for r in docs.itertuples()}
    rows = []
    i = 0
    for c, pid in picked:
        d = dmap.get(pid)
        if d is None:
            continue
        ctx, cooc = excerpt(d.body_text, c["function_code"])
        i += 1
        rows.append({
            "sample_id": f"R{i:03d}", "publication_id": pid,
            "function_code": c["function_code"], "function_name": FUNCS_CN[c["function_code"]],
            "org_id": c["org_id"], "org_name": c["org_name"], "quarter": c["quarter"],
            "n_deploy_docs_cell": int(c["n_deploy_docs"]),
            "title": d.title, "publish_date": d.publish_date,
            "body_len": len(d.body_text or ""),
            "context": ctx, "cooccur_found": bool(cooc),
            "judged_correct": "", "judge_note": "",
        })
    df = pd.DataFrame(rows)
    df.to_csv(SAMPLE, index=False, encoding="utf-8-sig")
    print(json.dumps({"n": len(df), "by_func": df["function_code"].value_counts().to_dict(),
                      "cooccur_found": int(df["cooccur_found"].sum()),
                      "median_n_dep": float(df["n_deploy_docs_cell"].median()),
                      "runtime_s": round(time.time() - t0, 1)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
