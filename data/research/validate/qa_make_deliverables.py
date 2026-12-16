# -*- coding: utf-8 -*-
"""task-10 交付物生成：qa_sample.csv + qa_stats.json
可复算：读取 events_shard{1,2,3}.jsonl 与 qa_verdicts_independent.json（本 Agent 独立判定），
输出 CSV（UTF-8 无 BOM，\n 换行）与统计（含 Wilson 95% CI）。
用法：PYTHONUTF8=1 ../../.venv/Scripts/python.exe qa_make_deliverables.py
"""
import json
import math
import os

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
EXTRACT = os.path.join(ROOT, "outputs", "extract")

# 1) 读账本
rows = []
for shard in (1, 2, 3):
    p = os.path.join(EXTRACT, f"events_shard{shard}.jsonl")
    with open(p, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
ledger = {r["event_id"]: r for r in rows}
assert len(rows) == 51, len(rows)

# 2) 读独立判定（E09 复核后由 type_wrong 改为 accept：见 qa_report.md §3 疑点 2 的重复论述）
with open(os.path.join(HERE, "qa_verdicts_independent.json"), encoding="utf-8") as f:
    vd = json.load(f)
items = vd["items"]
PATCH = {
    "E09": {
        "verdict": "accept",
        "correct_type": "",
        "reason": "上线动词与2023-03日期均有原文依据；但receiver=申报方自身(self)、provider=百度为技术供应商，"
                  "F2须按self排除；同一事实在4篇文档各抽1条(372929-E2/493195-E2/525501-E2/466529-E2)，需fact_key去重",
    }
}
for it in items:
    if it["n"] in PATCH:
        it.update(PATCH[it["n"]])

# 3) 生成 CSV
out = []
for it in items:
    ev = ledger[it["event_id"]]
    reason = it["reason"].replace("\n", " ")
    evid = it["evidence_excerpt"].replace("\n", " ")
    assert len(reason) <= 300 and len(evid) <= 200, (it["n"], len(reason), len(evid))
    out.append({
        "publication_id": ev["publication_id"],
        "event_id": it["event_id"],
        "event_type": ev["event_type"],
        "verdict": it["verdict"],
        "correct_type": it["correct_type"],
        "reason": reason,
        "evidence_excerpt": evid,
    })
df = pd.DataFrame(out, columns=["publication_id", "event_id", "event_type", "verdict",
                                "correct_type", "reason", "evidence_excerpt"])
csv_path = os.path.join(HERE, "qa_sample.csv")
df.to_csv(csv_path, index=False, encoding="utf-8", lineterminator="\n")
assert not open(csv_path, "rb").read(3) == b"\xef\xbb\xbf"

# 4) 统计
def wilson(k, n, z=1.9599639845400540):
    if n == 0:
        return [None, None]
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [round(max(0.0, c - h), 4), round(min(1.0, c + h), 4)]

N = len(df)
counts = {v: int((df.verdict == v).sum()) for v in
          ["accept", "false_positive", "type_wrong", "subject_wrong", "date_wrong", "unsure"]}
defect = counts["false_positive"] + counts["type_wrong"] + counts["subject_wrong"] + counts["date_wrong"]

by_type = {}
for t, g in df.groupby("event_type", sort=False):
    n = len(g)
    by_type[t] = {
        "n_sampled": n,
        "accept": int((g.verdict == "accept").sum()),
        "false_positive": int((g.verdict == "false_positive").sum()),
        "type_wrong": int((g.verdict == "type_wrong").sum()),
        "subject_wrong": int((g.verdict == "subject_wrong").sum()),
        "date_wrong": int((g.verdict == "date_wrong").sum()),
        "unsure": int((g.verdict == "unsure").sum()),
    }
    by_type[t]["fp_rate"] = round(by_type[t]["false_positive"] / n, 4)
    by_type[t]["type_error_rate"] = round(by_type[t]["type_wrong"] / n, 4)
    by_type[t]["any_defect_rate"] = round((n - by_type[t]["accept"]) / n, 4)

# 账本层外推（按层容量加权，层内取样本比例）
strata_cap = {}
for r in items:
    strata_cap.setdefault(r["stratum"], 0)
for r in rows:
    t = r["event_type"]
    if t in by_type:
        strata_cap[t] = strata_cap.get(t, 0) + 1
# 注意：publicity 层样本 6 条（含回填的 1 条），层容量 21
strata_cap = {t: sum(1 for r in rows if r["event_type"] == t) for t in by_type}
est = {}
for t, s in by_type.items():
    est[t] = {
        "n_ledger": strata_cap[t],
        "est_false_positive": round(strata_cap[t] * s["fp_rate"], 2),
        "est_type_wrong": round(strata_cap[t] * s["type_error_rate"], 2),
        "est_any_defect": round(strata_cap[t] * s["any_defect_rate"], 2),
    }
est_total = {
    "est_false_positive": round(sum(v["est_false_positive"] for v in est.values()), 2),
    "est_type_wrong": round(sum(v["est_type_wrong"] for v in est.values()), 2),
    "est_any_defect": round(sum(v["est_any_defect"] for v in est.values()), 2),
    "n_events_ledger": len(rows),
}

stats = {
    "generated_by": "validation (task-10, R10)",
    "sample_n": N,
    "ledger_n": len(rows),
    "sampling": {
        "frame": "outputs/extract/events_shard{1,2,3}.jsonl 全 51 条",
        "stratify_by": "event_type",
        "quota": {"publicity": 6, "deployed": 5, "operating": 2, "onward_supply": 2,
                  "signed": 2, "learning": 2, "original_innovation": 1},
        "quota_rule": "原配额 publicity 5 + 其余层 1；实测其余层(intent/self_configured/independent_redevelopment/ended)为 0，"
                      "按最大层优先回填给 publicity → 6",
        "within_stratum": "按 (publication_id, event_id) 升序，等距取每等长块中点 idx_i=floor((i+0.5)*n/k)，无随机数",
        "script": "outputs/validate/qa_sample_select.py",
    },
    "counts": counts,
    "rates": {
        "false_positive_rate": round(counts["false_positive"] / N, 4),
        "type_error_rate": round(counts["type_wrong"] / N, 4),
        "subject_error_rate": round(counts["subject_wrong"] / N, 4),
        "date_error_rate": round(counts["date_wrong"] / N, 4),
        "any_defect_rate": round(defect / N, 4),
        "accept_rate": round(counts["accept"] / N, 4),
    },
    "wilson95": {
        "false_positive_rate": wilson(counts["false_positive"], N),
        "type_error_rate": wilson(counts["type_wrong"], N),
        "any_defect_rate": wilson(defect, N),
    },
    "by_event_type": by_type,
    "extrapolation_to_ledger": {**est_total, "by_type": est},
    "gate": {
        "thresholds": {"false_positive_rate_max": 0.20, "type_error_rate_max": 0.10},
        "false_positive_pass": counts["false_positive"] / N <= 0.20,
        "type_error_pass": counts["type_wrong"] / N <= 0.10,
        "verdict": "FAIL_TYPE_ERROR",
    },
    "mechanical_checks": {
        "quote_verbatim": "20/20 body_text[start:end]==evidence_quote（qa_build_context.py 程序化校验）",
        "enum_ok": True,
        "event_id_unique": True,
    },
}
with open(os.path.join(HERE, "qa_stats.json"), "w", encoding="utf-8") as f:
    json.dump(stats, f, ensure_ascii=False, indent=2)

# 成稿版判定（含 PATCH 之后的最终 verdict），供 CSV 溯源；原始版本保留在
# qa_verdicts_independent.json（先判后看 notes 时的第一手判定）。
with open(os.path.join(HERE, "qa_verdicts_final.json"), "w", encoding="utf-8") as f:
    json.dump(items, f, ensure_ascii=False, indent=2)

print(json.dumps(stats["counts"], ensure_ascii=False))
print(json.dumps(stats["rates"], ensure_ascii=False))
print(json.dumps(stats["wilson95"], ensure_ascii=False))
print(json.dumps(stats["extrapolation_to_ledger"], ensure_ascii=False))
print("csv:", csv_path, os.path.getsize(csv_path), "bytes")
