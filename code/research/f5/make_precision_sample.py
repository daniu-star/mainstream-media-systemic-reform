# -*- coding: utf-8 -*-
"""从规则层抽 50 篇（每功能 10 篇）用于人工判读规则层精确率。

输出：outputs/F5/rule_precision_sample50.csv
列：sample_id, publication_id, function_code, function_name, org_id, org_name, quarter,
    n_deploy_docs_cell, title, publish_date, body_len, context
context = 功能词 ∧ 部署词共现句 ±250 字（找不到共现时取首个功能词句 ±250 字）。
"""
from __future__ import annotations

import json
import re
import time
from pathlib import Path

import duckdb
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "outputs" / "F5"
RULES = OUT / "org_quarter_function_rules.parquet"
DOCS = ROOT / "outputs" / "staged" / "documents.parquet"
SAMPLE = OUT / "rule_precision_sample50.csv"

FUNCS = ["F_EDIT", "F_ASSET", "F_OPS", "F_CONTENT", "F_TRAINING"]
FUNCS_CN = {"F_EDIT": "智能采编", "F_ASSET": "媒资管理", "F_OPS": "技术运维",
            "F_CONTENT": "内容供给", "F_TRAINING": "培训"}
TERMS = {
    "F_EDIT": ["智能采编", "智能写作", "AI写作", "写稿机器人", "机器人写稿", "智能审校", "智能剪辑", "AI剪辑", "智能生成", "AIGC"],
    "F_ASSET": ["媒资", "媒体资产", "素材库", "版权管理", "内容中台", "媒资系统", "内容资产管理"],
    "F_OPS": ["技术运维", "运维", "云平台", "系统维护", "技术支撑", "私有云", "技术平台"],
    "F_CONTENT": ["内容供给", "供稿", "内容输出", "内容分发", "分发平台"],
    "F_TRAINING": ["培训", "研修", "实训", "培训班", "工作坊"],
}
DEPLOY = ["部署", "上线", "接入", "启用", "建成", "投入运行", "投入使用", "正式运行",
          "开通", "落地", "投用", "试运行", "投产", "采购", "安装", "配置完成", "上线运行"]
NEG = re.compile(r"(?:尚未|并未|未|没有|无法|不)[^。；！？\n]{0,5}(?:部署|上线|接入|启用|建成|投入运行|投入使用|正式运行|开通|落地|投用|试运行|投产|采购|安装)")
PLAN = re.compile(r"(?:计划|拟|将于|即将|筹备|预计|规划|意向|招标|正在建设)[^。；！？\n]{0,8}(?:部署|上线|接入|启用|建成|采购|开通|落地|投用|试运行|投产)")
SENT = re.compile(r"[^。；！？\n]+")


def excerpt(body: str, code: str, win: int = 250) -> tuple[str, bool]:
    if not isinstance(body, str) or not body:
        return "", False
    terms = TERMS[code]
    best = None
    for sent in SENT.finditer(body):
        s = sent.group(0)
        has_t = any(t in s for t in terms)
        has_d = any(d in s for d in DEPLOY)
        if has_t and has_d and not NEG.search(s) and not PLAN.search(s):
            best = (sent.start(), sent.end())
            break
    if best is None:
        for t in terms:
            i = body.find(t)
            if i >= 0:
                best = (i, i + len(t))
                break
    if best is None:
        return body[:500], False
    lo = max(0, best[0] - win)
    hi = min(len(body), best[1] + win)
    return body[lo:hi].replace("\n", " "), True


def main() -> int:
    t0 = time.time()
    rules = pd.read_parquet(RULES)
    rules = rules[(rules["rule_flag"] == "has_deploy_evidence") & (rules["org_observed_quarter"] == True)].copy()
    rng = pd.Series(range(1, 10 ** 8))
    picked = []
    # 每功能：按 n_deploy_docs 降序取格，跨机构/季度分散，每格取 1 篇
    for code in FUNCS:
        d = rules[rules["function_code"] == code].copy()
        d["n_dep"] = pd.to_numeric(d["n_deploy_docs"], errors="coerce").fillna(0)
        d = d.sort_values(["n_dep", "org_id", "quarter"], ascending=[False, True, True])
        seen_orgs = set()
        cand = []
        for _, r in d.iterrows():
            if r["org_id"] in seen_orgs:
                continue
            ids = r["sample_publication_ids"]
            if ids is None or len(list(ids)) == 0:
                continue
            cand.append((r, list(ids)))
            seen_orgs.add(r["org_id"])
            if len(cand) >= 30:
                break
        picked.extend(cand[:10])
    # 抓正文
    all_ids = sorted({int(pid) for _, ids in picked for pid in ids[:1]})
    con = duckdb.connect()
    con.execute("SET threads=8; SET memory_limit='6GB';")
    docs = con.execute(
        "SELECT publication_id, title, publish_date, body_text FROM read_parquet('" + str(DOCS) + "') "
        "WHERE publication_id IN (" + ",".join(map(str, all_ids)) + ")"
    ).df()
    dmap = {int(r.publication_id): r for r in docs.itertuples()}
    rows = []
    i = 0
    for r, ids in picked:
        pid = int(ids[0])
        d = dmap.get(pid)
        if d is None:
            continue
        ctx, cooc = excerpt(d.body_text, r["function_code"])
        i += 1
        rows.append({
            "sample_id": f"J{i:03d}", "publication_id": pid,
            "function_code": r["function_code"], "function_name": FUNCS_CN[r["function_code"]],
            "org_id": r["org_id"], "org_name": r["org_name"], "quarter": r["quarter"],
            "n_deploy_docs_cell": int(r["n_deploy_docs"]),
            "title": d.title, "publish_date": d.publish_date,
            "body_len": len(d.body_text or ""),
            "context": ctx, "cooccur_found": bool(cooc),
            "judged_correct": "", "judge_note": "",
        })
    df = pd.DataFrame(rows)
    df.to_csv(SAMPLE, index=False, encoding="utf-8-sig")
    print(json.dumps({"n": len(df), "by_func": df["function_code"].value_counts().to_dict(),
                      "cooccur_found": int(df["cooccur_found"].sum()),
                      "runtime_s": round(time.time() - t0, 1)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())