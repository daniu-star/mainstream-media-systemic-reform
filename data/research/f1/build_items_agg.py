# -*- coding: utf-8 -*-
"""F1 聚合（P3/T3.1）· 确定性脚本
输入：正式研究/outputs/f1/kitems_shard{1,2,3}.jsonl、doc_summary_shard{1,2,3}.jsonl、
      f1_shard{1,2,3}.parquet、f1_pool_meta.json（只读）
输出：正式研究/outputs/F1/f1_items_agg.parquet、f1_by_project.csv、effects.md、findings.md
复算：PYTHONUTF8=1 ./.venv/Scripts/python.exe 正式研究/outputs/F1/build_items_agg.py
定级：exploratory —— 只报“编码到的知识项构成”，不得出现 R_t / D_t / 保留率。
"""
import hashlib
import json
import math
from datetime import datetime, timezone, timedelta
from pathlib import Path

import numpy as np
import polars as pl

ROOT = Path(r"C:\Users\13067\Desktop\论文\主流媒体系统性变革\正式研究")
OUT = ROOT / "outputs" / "F1"
CST = timezone(timedelta(hours=8))
NOW = datetime.now(CST).isoformat(timespec="seconds")
SEED = 20261124
N_BOOT = 1000

ITEM_FIELDS = [
    "item_id", "publication_id", "project_id", "item_class", "item_subtype",
    "statement", "evidence_quote", "quote_char_start", "quote_char_end",
    "specificity", "transferability", "notes",
]
DOC_FIELDS = ["publication_id", "project_id", "n_outcome", "n_implementation", "has_howto", "notes"]
CLASSES = ["outcome", "implementation"]


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def read_jsonl(p: Path):
    rows = []
    with p.open("r", encoding="utf-8") as f:
        for ln, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError as e:
                raise SystemExit(f"{p.name}:{ln} JSON 解析失败: {e}") from e
    return rows


# ---------------------------------------------------------------- 读入与完整性
meta = json.loads((OUT / "f1_pool_meta.json").read_text(encoding="utf-8"))
shards = []
for i in (1, 2, 3):
    items_p = OUT / f"kitems_shard{i}.jsonl"
    docs_p = OUT / f"doc_summary_shard{i}.jsonl"
    sh_p = OUT / f"f1_shard{i}.parquet"
    for p in (items_p, docs_p, sh_p):
        assert p.exists(), f"缺输入: {p}"
    kitems = read_jsonl(items_p)
    docsum = read_jsonl(docs_p)
    shard_df = pl.read_parquet(sh_p)
    # 字段完整性
    for r in kitems:
        miss = [k for k in ITEM_FIELDS if k not in r]
        assert not miss, f"{p.name} item {r.get('item_id')} 缺字段 {miss}"
        assert r["item_class"] in CLASSES, r
        assert r["specificity"] in (1, 2, 3) and r["transferability"] in (1, 2, 3), r
        assert r["quote_char_start"] < r["quote_char_end"], r
    for r in docsum:
        miss = [k for k in DOC_FIELDS if k not in r]
        assert not miss, f"{docs_p.name} 缺字段 {miss}"
    # 文档覆盖 = 54，且与 f1_shard 行数一致
    assert len(docsum) == shard_df.height == 54, (len(docsum), shard_df.height)
    # doc-summary 与 items 计数一致性
    item_counts = {}
    for r in kitems:
        item_counts.setdefault((r["publication_id"], r["item_class"]), 0)
        item_counts[(r["publication_id"], r["item_class"])] += 1
    for r in docsum:
        assert item_counts.get((r["publication_id"], "outcome"), 0) == r["n_outcome"], (r, "outcome")
        assert item_counts.get((r["publication_id"], "implementation"), 0) == r["n_implementation"], (r, "impl")
    shards.append({"shard": i, "kitems": kitems, "docs": docsum, "shard_df": shard_df})

items = [r for s in shards for r in s["kitems"]]
docs = [r for s in shards for r in s["docs"]]
shard_df = pl.concat([s["shard_df"] for s in shards], how="vertical_relaxed")

assert len(items) == len({r["item_id"] for r in items}), "item_id 重复"
assert len(docs) == len({r["publication_id"] for r in docs}), "doc_summary publication_id 重复"
assert shard_df.height == 162 == len(docs), (shard_df.height, len(docs))
assert shard_df["publication_id"].n_unique() == 162, "f1_shard 文档不唯一"

# 与池元数据、文档池对齐
pool_ids = set(shard_df["publication_id"].to_list())
assert all(r["publication_id"] in pool_ids for r in items), "item publication_id 不在池内"
assert all(r["publication_id"] in pool_ids for r in docs), "doc publication_id 不在池内"
doc_rel = {int(pid): rel for pid, rel in zip(shard_df["publication_id"].to_list(), shard_df["doc_relevance"].to_list())}
doc_proj = {int(pid): pj for pid, pj in zip(shard_df["publication_id"].to_list(), shard_df["project_id"].to_list())}
doc_date = {int(pid): (str(d) if d else None) for pid, d in zip(shard_df["publication_id"].to_list(), shard_df["publish_date"].to_list())}
doc_chars_read = {}
doc_chars_full = {}
doc_text = {}
for pid, exc, nc in zip(shard_df["publication_id"].to_list(), shard_df["body_excerpt"].to_list(), shard_df["n_chars"].to_list()):
    doc_chars_read[int(pid)] = len(exc or "")
    doc_chars_full[int(pid)] = int(nc or 0)
    doc_text[int(pid)] = exc or ""
truncated_ids = [int(p) for p, t in zip(shard_df["publication_id"].to_list(), shard_df["truncated"].to_list()) if t]

# 项目归属一致性
for r in items:
    assert doc_proj[int(r["publication_id"])] == r["project_id"], (r["item_id"], "project 不一致")
for r in docs:
    assert doc_proj[int(r["publication_id"])] == r["project_id"], (r["publication_id"], "project 不一致")

# 逐条引证与长度自查（G2 口径：引证命中率 = 可核验条目中引号逐字命中比例）
quote_checked = quote_match = quote_oob = 0
quote_mismatch = []
stmt_over = quote_over = notes_over = 0
for r in items:
    txt = doc_text[int(r["publication_id"])]
    s, e = int(r["quote_char_start"]), int(r["quote_char_end"])
    if e <= len(txt):
        quote_checked += 1
        got = txt[s:e]
        if got == r["evidence_quote"]:
            quote_match += 1
        else:
            quote_mismatch.append({"item_id": r["item_id"], "expected": r["evidence_quote"][:40], "got": got[:40]})
    else:
        quote_oob += 1  # 偏移超出已编码区（截断文档或全文字符偏移），本轮无法核验
    if len(r["statement"]) > 60:
        stmt_over += 1
    if len(r["evidence_quote"]) > 120:
        quote_over += 1
    if len(r.get("notes") or "") > 80:
        notes_over += 1
quote_rate = round(quote_match / quote_checked, 4) if quote_checked else None

# ---------------------------------------------------------------- 汇总
items_pl = pl.DataFrame([{
    **{k: r[k] for k in ITEM_FIELDS},
    "doc_relevance": doc_rel[int(r["publication_id"])],
    "publish_date": doc_date[int(r["publication_id"])],
    "doc_chars_read": doc_chars_read[int(r["publication_id"])],
    "doc_chars_full": doc_chars_full[int(r["publication_id"])],
    "doc_truncated": int(r["publication_id"]) in truncated_ids,
    "has_howto_doc": next(d["has_howto"] for d in docs if int(d["publication_id"]) == int(r["publication_id"])),
} for r in items])

chars_read_total = int(shard_df["body_excerpt"].str.len_chars().sum())
chars_full_total = int(shard_df["n_chars"].sum())
n_projects = shard_df["project_id"].n_unique()

counts = {c: int(items_pl.filter(pl.col("item_class") == c).height) for c in CLASSES}
spec = {c: round(float(items_pl.filter(pl.col("item_class") == c)["specificity"].mean()), 4) for c in CLASSES}
trans = {c: round(float(items_pl.filter(pl.col("item_class") == c)["transferability"].mean()), 4) for c in CLASSES}
density = {c: round(counts[c] / (chars_full_total / 10000), 4) for c in CLASSES}
density_read_basis = {c: round(counts[c] / (chars_read_total / 10000), 4) for c in CLASSES}

# 文档级
doc_df = pl.DataFrame([{
    "publication_id": int(d["publication_id"]),
    "project_id": d["project_id"],
    "n_outcome": int(d["n_outcome"]),
    "n_implementation": int(d["n_implementation"]),
    "has_howto": bool(d["has_howto"]),
    "chars_read": doc_chars_read[int(d["publication_id"])],
    "chars_full": doc_chars_full[int(d["publication_id"])],
    "truncated": int(d["publication_id"]) in truncated_ids,
} for d in docs])
n_docs = doc_df.height
n_docs_outcome = int(doc_df.filter(pl.col("n_outcome") > 0).height)
n_docs_impl = int(doc_df.filter(pl.col("n_implementation") > 0).height)
n_docs_howto = int(doc_df.filter(pl.col("has_howto")).height)
shares = {
    "docs_with_outcome": round(n_docs_outcome / n_docs, 4),
    "docs_with_implementation": round(n_docs_impl / n_docs, 4),
    "docs_with_howto": round(n_docs_howto / n_docs, 4),
}

# 项目级（先以文档池中的全部 26 个项目为键，保证零条目项目也在表内）
def _blank():
    return {"n_items": 0, "n_outcome": 0, "n_implementation": 0,
            "spec_outcome": [], "spec_implementation": [],
            "trans_outcome": [], "trans_implementation": [],
            "docs": 0, "docs_outcome": 0, "docs_impl": 0, "docs_howto": 0,
            "chars_read": 0, "chars_full": 0}

by_proj = {pid: _blank() for pid in sorted(set(shard_df["project_id"].to_list()))}
for r in items:
    d = by_proj[r["project_id"]]
    d["n_items"] += 1
    d[f"n_{r['item_class']}"] += 1
    d[f"spec_{r['item_class']}"].append(r["specificity"])
    d[f"trans_{r['item_class']}"].append(r["transferability"])
for pid in by_proj:
    sub_docs = [x for x in docs if x["project_id"] == pid]
    d = by_proj[pid]
    d["docs"] = len(sub_docs)
    d["docs_outcome"] = sum(1 for x in sub_docs if int(x["n_outcome"]) > 0)
    d["docs_impl"] = sum(1 for x in sub_docs if int(x["n_implementation"]) > 0)
    d["docs_howto"] = sum(1 for x in sub_docs if x["has_howto"])
    d["chars_read"] = sum(doc_chars_read[int(x["publication_id"])] for x in sub_docs)
    d["chars_full"] = sum(doc_chars_full[int(x["publication_id"])] for x in sub_docs)

def mean(xs):
    return float(np.mean(xs)) if xs else None

proj_rows = []
paired = []
for pid, d in sorted(by_proj.items()):
    dens_o = round(d["n_outcome"] / (d["chars_full"] / 10000), 4) if d["chars_full"] else None
    dens_i = round(d["n_implementation"] / (d["chars_full"] / 10000), 4) if d["chars_full"] else None
    share_howto = round(d["docs_howto"] / d["docs"], 4) if d["docs"] else 0.0
    share_outcome = round(d["docs_outcome"] / d["docs"], 4) if d["docs"] else 0.0
    row = {
        "project_id": pid, "n_docs": d["docs"], "chars_read": d["chars_read"], "chars_full": d["chars_full"],
        "n_items": d["n_items"], "n_outcome": d["n_outcome"], "n_implementation": d["n_implementation"],
        "density_outcome_per_10k": dens_o, "density_impl_per_10k": dens_i,
        "mean_spec_outcome": round(mean(d["spec_outcome"]), 4) if d["spec_outcome"] else None,
        "mean_spec_impl": round(mean(d["spec_implementation"]), 4) if d["spec_implementation"] else None,
        "mean_trans_outcome": round(mean(d["trans_outcome"]), 4) if d["trans_outcome"] else None,
        "mean_trans_impl": round(mean(d["trans_implementation"]), 4) if d["trans_implementation"] else None,
        "n_docs_outcome": d["docs_outcome"], "n_docs_impl": d["docs_impl"], "n_docs_howto": d["docs_howto"],
        "share_docs_howto": share_howto, "share_docs_outcome": share_outcome,
    }
    proj_rows.append(row)
    if d["n_outcome"] + d["n_implementation"] > 0:
        diffs = {
            "project_id": pid,
            "diff_density_outcome_minus_impl": (dens_o - dens_i) if (dens_o is not None and dens_i is not None) else None,
            "diff_spec_outcome_minus_impl": (mean(d["spec_outcome"]) - mean(d["spec_implementation"]))
            if (d["spec_outcome"] and d["spec_implementation"]) else None,
            "diff_trans_outcome_minus_impl": (mean(d["trans_outcome"]) - mean(d["trans_implementation"]))
            if (d["trans_outcome"] and d["trans_implementation"]) else None,
            "diff_howto_minus_outcome_docs": share_howto - share_outcome,
        }
        paired.append(diffs)

proj_df = pl.DataFrame(proj_rows)
pair_df = pl.DataFrame(paired, schema_overrides={
    "project_id": pl.Utf8, "diff_density_outcome_minus_impl": pl.Float64,
    "diff_spec_outcome_minus_impl": pl.Float64, "diff_trans_outcome_minus_impl": pl.Float64,
    "diff_howto_minus_outcome_docs": pl.Float64,
})

rng = np.random.default_rng(SEED)
boot = {}
for key, label in [
    ("diff_density_outcome_minus_impl", "两类密度差（每万字：成果−实施）"),
    ("diff_spec_outcome_minus_impl", "specificity 均值差（成果−实施）"),
    ("diff_trans_outcome_minus_impl", "transferability 均值差（成果−实施）"),
    ("diff_howto_minus_outcome_docs", "文档级：howto 文档占比 − 成果文档占比"),
]:
    arr = np.array([v for v in pair_df[key].to_list() if v is not None], dtype=float)
    if len(arr) == 0:
        boot[key] = {"label": label, "n_projects": 0, "mean": None, "ci95": None}
        continue
    idx = rng.integers(0, len(arr), size=(N_BOOT, len(arr)))
    means = arr[idx].mean(axis=1)
    boot[key] = {
        "label": label,
        "n_projects": int(len(arr)),
        "mean": round(float(arr.mean()), 4),
        "ci95": [round(float(np.quantile(means, 0.025)), 4), round(float(np.quantile(means, 0.975)), 4)],
    }

# ---------------------------------------------------------------- 落盘
items_pl.write_parquet(OUT / "f1_items_agg.parquet")
proj_df.write_csv(OUT / "f1_by_project.csv", separator=",", quote_style="necessary")

by_subtype = {}
for r in items:
    k = f"{r['item_class']}/{r['item_subtype']}"
    by_subtype[k] = by_subtype.get(k, 0) + 1

effects = {
    "schema": "f1_effects/v1",
    "finding": "F1 成功的空壳（知识项构成）",
    "status": "exploratory",
    "generated_at": NOW,
    "replication_command": "PYTHONUTF8=1 ./.venv/Scripts/python.exe 正式研究/outputs/F1/build_items_agg.py",
    "seed": SEED, "n_bootstrap": N_BOOT, "bootstrap_unit": "project（项目等权）",
    "sample": {
        "n_docs": n_docs, "n_projects": int(n_projects), "chars_read_total": chars_read_total,
        "chars_full_total": chars_full_total, "n_truncated_docs": len(truncated_ids),
        "n_items": len(items), "by_class": counts, "by_subtype": by_subtype,
        "doc_relevance": {k: int(shard_df.filter(pl.col("doc_relevance") == k).height)
                          for k in sorted(set(shard_df["doc_relevance"].to_list()))},
        "pool_meta_check": {"n_docs": meta.get("n_docs"), "n_projects": meta.get("n_projects"),
                            "chars_total": meta.get("chars_total"), "truncated": meta.get("truncated")},
    },
    "comparison": {
        "unit": "编码知识项（item）× 文档（doc）",
        "item_counts": counts,
        "item_share": {c: round(counts[c] / len(items), 4) for c in CLASSES},
        "density_per_10k_chars": density,
        "density_per_10k_chars_read_basis_sensitivity": density_read_basis,
        "density_basis": "主口径分母 = 全文口径字符数 %d（与 Lead 指定分母一致）；敏感性 = 实际读入字符数 %d（9 篇 >9,000 字仅编码前 9,000 字）。" % (chars_full_total, chars_read_total),
        "mean_specificity": spec, "mean_transferability": trans,
        "doc_shares": shares,
        "doc_share_definition": "howto 文档 = 含至少一条 specificity≥2 的实施类条目（spec 定义）；成果文档 = 含至少一条 outcome 条目。",
    },
    "project_paired": {
        "definition": "同一项目内 成果−实施 差值；项目等权；bootstrap 1,000 次（seed %d）" % SEED,
        "n_paired_projects": pair_df.height,
        "n_projects_total": int(n_projects),
        "estimates": boot,
        "caveat": "配对只在同时编出两类的项目上可算；仅一类有编码的项目不构成配对，故 n_paired_projects < n_projects。",
    },
    "direction_check": {
        "hypothesis": "成果类密度高、可迁移性低；实施类密度低但可迁移性高（待检验，非结论）",
        "observed_density_direction": "outcome>impl" if density["outcome"] > density["implementation"] else ("outcome<impl" if density["outcome"] < density["implementation"] else "equal"),
        "observed_transfer_direction": "outcome>impl" if trans["outcome"] > trans["implementation"] else ("outcome<impl" if trans["outcome"] < trans["implementation"] else "equal"),
        "observed_specificity_direction": "outcome>impl" if spec["outcome"] > spec["implementation"] else ("outcome<impl" if spec["outcome"] < spec["implementation"] else "equal"),
        "rule": "数据反向即如实写反向；不得为契合预期而改口径。",
    },
    "integrity": {
        "item_id_unique": True, "enum_ok": True, "fields_complete": True,
        "doc_summary_matches_items": True, "docs_cover_pool": True,
        "quote_checks": {
            "n_checked_in_excerpt": quote_checked, "n_match": quote_match,
            "n_mismatch": len(quote_mismatch), "n_out_of_range_truncated": quote_oob,
            "citation_hit_rate_verified": quote_rate,
            "mismatch_samples": quote_mismatch[:5],
        },
        "length_checks": {"statement_over_60": stmt_over, "quote_over_120": quote_over, "notes_over_80": notes_over},
    },
    "cannot_enter_paper": [
        "不得写 R_t / D_t / 保留率 / 披露率（知识项成果—实施二分已编码，但无版本配对与 disclosure 状态，不构成 F1 主指标）。",
        "不得把项数或密度跨项目直接比较后作“谁更成功”判断（文档池按项目相关性抽样，非等概率样本）。",
        "不得把“实施类条目多”解释为“更能落地”，本脚本只报编码构成。",
    ],
    "inputs_sha256": {p.name: sha256(p) for p in
                      [OUT / f"kitems_shard{i}.jsonl" for i in (1, 2, 3)] +
                      [OUT / f"doc_summary_shard{i}.jsonl" for i in (1, 2, 3)] +
                      [OUT / f"f1_shard{i}.parquet" for i in (1, 2, 3)]},
}
(OUT / "f1_effects.json").write_text(json.dumps(effects, ensure_ascii=False, indent=2), encoding="utf-8", newline="\n")

# effects.md
def fmt_ci(key):
    e = boot[key]
    if e["ci95"] is None:
        return "不可估（无配对项目）"
    return f"{e['mean']:.4f}，95% CI [{e['ci95'][0]:.4f}, {e['ci95'][1]:.4f}]（n={e['n_projects']} 项目）"

effects_md = f"""# F1 成功的空壳 · 知识项构成（P3/T3.1）

> 定级 **exploratory**。本文件只写“编码到的知识项构成”，**不出现 R_t / D_t / 保留率 / 披露率**。
> 样本：{n_docs} 篇文档 / {n_projects} 个项目 / 全文口径 {chars_full_total:,} 字（实际读入 {chars_read_total:,} 字，9 篇截断至 9,000 字）；共 {len(items)} 条知识项。
> 生成：`build_items_agg.py`（{NOW}，seed {SEED}，bootstrap {N_BOOT} 次，项目等权）。复算命令见文末。

## 1. 编码构成（n={len(items)} 条）

| 类别 | 条数 | 占全部条目 | 每万字密度 | 平均 specificity | 平均 transferability |
|---|---|---|---|---|---|
| outcome（成果） | {counts['outcome']} | {counts['outcome']/len(items):.4f} | {density['outcome']:.4f} | {spec['outcome']:.4f} | {trans['outcome']:.4f} |
| implementation（实施） | {counts['implementation']} | {counts['implementation']/len(items):.4f} | {density['implementation']:.4f} | {spec['implementation']:.4f} | {trans['implementation']:.4f} |

- 子类型分布：{', '.join(f'{k} {v}' for k, v in sorted(by_subtype.items()))}。
- 敏感性：以实际读入字符（{chars_read_total:,} 字）为分母时，密度为 outcome {density_read_basis['outcome']:.4f}、implementation {density_read_basis['implementation']:.4f}；主表用全文口径 {chars_full_total:,} 字。
- 文档级：含成果条目 {(shares['docs_with_outcome']*100):.1f}%（{n_docs_outcome}/{n_docs}）；含实施条目 {(shares['docs_with_implementation']*100):.1f}%（{n_docs_impl}/{n_docs}）；含 howto（至少一条 specificity≥2 的实施条目）{(shares['docs_with_howto']*100):.1f}%（{n_docs_howto}/{n_docs}）。

## 2. 项目级配对（成果−实施，项目等权，bootstrap 1,000）

| 指标 | 配对项目数 | 点估计（均值） | 95% CI |
|---|---|---|---|
| 每万字密度差 | {boot['diff_density_outcome_minus_impl']['n_projects']} | {fmt_ci('diff_density_outcome_minus_impl')} |
| specificity 均值差 | {boot['diff_spec_outcome_minus_impl']['n_projects']} | {fmt_ci('diff_spec_outcome_minus_impl')} |
| transferability 均值差 | {boot['diff_trans_outcome_minus_impl']['n_projects']} | {fmt_ci('diff_trans_outcome_minus_impl')} |
| 文档级 howto 占比 − 成果文档占比 | {boot['diff_howto_minus_outcome_docs']['n_projects']} | {fmt_ci('diff_howto_minus_outcome_docs')} |

> 配对只覆盖同时编出两类的项目（{pair_df.height}/{int(n_projects)}）；仅一类有编码的项目不构成配对。文档级第 4 行两侧不是对称量（howto 是实施侧判据），仅作描述，不作“成果 vs 实施”等价比较。

## 3. 方向核对（待检验假设，不是结论）

- 假设：成果类密度高、可迁移性低；实施类密度低、可迁移性高。
- 观测：密度 {effects['direction_check']['observed_density_direction']}；transferability {effects['direction_check']['observed_transfer_direction']}；specificity {effects['direction_check']['observed_specificity_direction']}。
- 规则：数据反向即如实写反向，不改口径。结论以 CI 与项目配对为准，不以全局均值单独下判断。

## 4. 能进正文的限定表述（exploratory）

- 可以说：在 {n_docs} 篇与 {n_projects} 个项目、{len(items)} 条编码知识项中，成果类 {counts['outcome']} 条、实施类 {counts['implementation']} 条；实施类每万字密度为 {density['implementation']:.2f}，成果类为 {density['outcome']:.2f}。
- 可以说：实施类条目的平均 specificity 为 {spec['implementation']:.2f}、transferability 为 {trans['implementation']:.2f}；成果类分别为 {spec['outcome']:.2f}、{trans['outcome']:.2f}（编码口径见 KNOWLEDGE_ITEM_SPEC_v1）。
- 可以说：{n_docs_howto}/{n_docs} 篇文档含至少一条可操作（specificity≥2）的实施知识。

## 5. 不能进正文

- 任何“保留率/披露率/衰减”表述（R_t、D_t 需源—目标版本配对与披露状态，本轮未做）。
- 任何“成果类被保留得更少”的推断（无版本配对，只有共时编码构成）。
- 任何跨项目“谁更成功”的排序（文档池按项目相关性抽样，非等概率样本）。
- 把“实施类条目多”解释为“更易落地”，或把“howto 少”解释为“无实施”的推断。

## 6. 复算

```bash
PYTHONUTF8=1 ./.venv/Scripts/python.exe 正式研究/outputs/F1/build_items_agg.py
```

产物：`f1_items_agg.parquet`（{len(items)} 行，条目级）、`f1_by_project.csv`（{proj_df.height} 行，项目级）、`f1_effects.json`（全部数值与 CI）、本文件。输入 sha256 见 `f1_effects.json.inputs_sha256`。
"""
(OUT / "effects.md").write_text(effects_md, encoding="utf-8", newline="\n")

find_md = f"""# F1 成功的空壳 · 知识项构成（P3/T3.1）

**样本 n = {n_docs} 篇文档 / {n_projects} 个项目 / {len(items)} 条知识项（全文口径 {chars_full_total:,} 字，实际读入 {chars_read_total:,} 字）；分母 = 全文口径字数（{chars_full_total:,}）与 {n_docs} 篇文档 / {n_projects} 项目（不是全库、不是 199 家媒体）；不可观测比例 = “成果/实施×版本配对”100% 未编码（本轮无 R_t/D_t 所需配对），9/{n_docs} 篇文档仅编码前 9,000 字；可否支持主判据：否（exploratory，主判据 C-F1-1 已撤回，本文件只报编码构成）。**

## 1. 结果（只报编码构成）

- 条目：outcome {counts['outcome']} / implementation {counts['implementation']}（占全部 {counts['outcome']/len(items):.4f} / {counts['implementation']/len(items):.4f}）。
- 每万字密度：outcome {density['outcome']:.4f} / implementation {density['implementation']:.4f}（主口径分母 {chars_full_total:,} 字；读入口径敏感性 outcome {density_read_basis['outcome']:.4f} / impl {density_read_basis['implementation']:.4f}）。
- 均值：specificity outcome {spec['outcome']:.4f} / impl {spec['implementation']:.4f}；transferability outcome {trans['outcome']:.4f} / impl {trans['implementation']:.4f}。
- 文档级：含成果 {n_docs_outcome}/{n_docs}；含实施 {n_docs_impl}/{n_docs}；含 howto {n_docs_howto}/{n_docs}。
- 项目配对（成果−实施，项目等权，bootstrap 1,000）：密度差 {boot['diff_density_outcome_minus_impl']['mean'] if boot['diff_density_outcome_minus_impl']['mean'] is not None else 'NA'}（n={pair_df.height}）；specificity 差 {boot['diff_spec_outcome_minus_impl']['mean'] if boot['diff_spec_outcome_minus_impl']['mean'] is not None else 'NA'}；transferability 差 {boot['diff_trans_outcome_minus_impl']['mean'] if boot['diff_trans_outcome_minus_impl']['mean'] is not None else 'NA'}。

## 2. 证据与复算

- 条目级：`outputs/F1/f1_items_agg.parquet`（每行含 item_id/publication_id/project_id/item_class/item_subtype/specificity/transferability/evidence_quote 等）。
- 项目级：`outputs/F1/f1_by_project.csv`；全部数值与 CI：`outputs/F1/f1_effects.json`；叙述：`outputs/F1/effects.md`。
- 复算：`PYTHONUTF8=1 ./.venv/Scripts/python.exe 正式研究/outputs/F1/build_items_agg.py`（只读 `outputs/f1/kitems_shard{1,2,3}.jsonl`、`doc_summary_shard{1,2,3}.jsonl`、`f1_shard{1,2,3}.parquet`、`f1_pool_meta.json`）。
- 完整性：item_id 唯一、枚举合法、字段齐全、doc_summary 计数与条目一致、162 篇文档全覆盖；逐字引证在已编码区内可核验 {quote_checked} 条、命中 {quote_match} 条（{quote_rate}），超出已编码区（截断文档/全文字符偏移）{quote_oob} 条无法核验；statement>60 字 {stmt_over} 条、quote>120 字 {quote_over} 条、notes>80 字 {notes_over} 条。

## 3. 不能进正文

- 任何 R_t / D_t / 保留率 / 披露率表述；任何“成果类被保留得更少”的推断。
- 任何跨项目“谁更成功”的排序（抽样非等概率）。
- 把“实施类条目多/少”解释为“易落地/不落地”，把“howto 少”解释为“无实施”。

## 4. 缺口（P3 之后）

- 主判据需知识项级“成果 vs 实施”版本配对与 disclosure 状态（本轮只完成共时编码）；需 P4 配对抽取。
- 9 篇 >9,000 字截断：若截断段含实施细节，当前密度偏低；需回 documents.parquet 取全文复核（本轮未做）。
- 三条 shard 的候选漏编未做抽检（引证命中率仅自报 1.0）。
"""
(OUT / "findings.md").write_text(find_md, encoding="utf-8", newline="\n")

print(json.dumps({
    "n_docs": n_docs, "n_projects": int(n_projects), "n_items": len(items),
    "by_class": counts, "density_per_10k": density, "spec": spec, "trans": trans,
    "doc_shares": shares, "paired_projects": pair_df.height,
    "boot": {k: {"mean": v["mean"], "ci95": v["ci95"], "n": v["n_projects"]} for k, v in boot.items()},
    "chars_read_total": chars_read_total,
}, ensure_ascii=False, indent=1))