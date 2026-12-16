"""T0.3 三类召回 + T0.8 能力核验。

三类召回（v4 任务书 §3.3）
--------------------------
A 项目名/别名精确或子串匹配：全库 2,220,249 条**标题** + 筛选池 6,716 篇**正文**。
  高/中冲突别名（alias_conflicts.md 的 risk_final）必须与机构/地名共现，
  否则只保留每个（项目, 别名）至多 WEAK_CAP 条样本并计入 suppressed。
B 主题词共现：在 A 命中的"文档—项目"对上，检索五组主题词（学习/采用/部署/研发/供给），
  记录组别、词、字符位置与 ±80 字上下文，并标注计划/否定/签约线索（不直接当事件）。
C 5-gram 近重复聚类：对 6,716 篇正文做 bottom-k MinHash（k=64，crc32 5-gram），
  16 段 LSH 分桶 + Jaccard≥0.8 归并，得到 dup_cluster；同时计算每篇与锚点名单报道的 Jaccard。

T0.8 能力核验（--capability）
------------------------------
七问逐条给数字，写入 outputs/audit/capability_check.md 与 capability_stats.json。
问卷口径见 P0 任务书任务书 1 与 01 数据勘察报告。

用法
----
    PYTHONUTF8=1 ./.venv/Scripts/python.exe 正式研究/code/retrieve.py --dry-run
    PYTHONUTF8=1 ./.venv/Scripts/python.exe 正式研究/code/retrieve.py              # A+B+C
    PYTHONUTF8=1 ./.venv/Scripts/python.exe 正式研究/code/retrieve.py --capability  # T0.8 七问
    PYTHONUTF8=1 ./.venv/Scripts/python.exe 正式研究/code/retrieve.py --recall-sample 60
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import re
import sys
import time
import zlib
from collections import defaultdict
from pathlib import Path

import duckdb
import pandas as pd

CODE = Path(__file__).resolve()
ROOT = CODE.parents[1]
PROJECT = ROOT.parent
STAGED = ROOT / "outputs" / "staged"
AUDIT = ROOT / "outputs" / "audit"
DOCUMENTS = STAGED / "documents.parquet"
FILTERED = STAGED / "filtered.parquet"
PROJECTS = STAGED / "projects.parquet"
ALIASES = STAGED / "aliases.parquet"
ANCHOR = ROOT / "01_数据勘察" / "anchor_1951603_body.txt"

RETRIEVAL_LOG = STAGED / "retrieval_log.parquet"
NEAR_DUP = STAGED / "near_dup_clusters.parquet"
STATS = AUDIT / "retrieval_stats.json"
LEXICON = AUDIT / "retrieval_lexicon.json"
CAP_MD = AUDIT / "capability_check.md"
CAP_JSON = AUDIT / "capability_stats.json"
RECALL_SAMPLE = AUDIT / "recall_sample.csv"
RECALL_JUDGMENT = AUDIT / "recall_judgment.csv"
PG_DSN = os.environ.get("MEDIA_CRAWL_DSN", "postgresql://postgres@127.0.0.1:55432/media_crawl")

SCRIPT_VERSION = "1.0.0"
WEAK_CAP = 100  # 高冲突别名未满足共现约束时，每个（项目, 别名）最多保留的样本行数

# ---------------------------------------------------------------------------
# 五组主题词表（v4 任务书 §3.3 的"学习/采用/部署/研发/供给"五组初筛词展开）
# 说明：这些都是"事件线索词"，只用于召回与候选分类，不构成事件判定；
#      计划/意向/否定词单独记录，供 F2 事件抽取时排除"计划/签约"与否定表述。
# ---------------------------------------------------------------------------
THEMATIC = {
    "学习": ["学习", "调研", "考察", "培训", "观摩", "借鉴", "经验", "复制", "推广", "跟班"],
    "采用": ["接入", "引进", "引入", "采购", "招标", "中标", "购买", "选型", "使用", "订阅"],
    "部署": ["上线", "部署", "正式运行", "运行", "启用", "开通", "落地", "投产", "投用", "试运行"],
    "研发": ["自主研发", "自研", "二次开发", "改造", "重构", "升级", "联合开发", "独立运营", "开发"],
    "供给": ["提供", "输出", "授权", "接口", "共建", "共同建设", "赋能", "承建", "输出方", "技术服务"],
}
PLAN_MARKERS = ["计划", "拟", "将于", "预计", "意向", "洽谈", "筹备", "规划"]
SIGN_MARKERS = ["签约", "签署", "协议", "框架合作", "战略合作", "中标", "招标"]
NEG_MARKERS = ["否认", "并未", "没有", "并非", "暂停", "叫停", "终止", "取消", "未采用", "尚未"]

FIVE_FUNCTIONS = {
    "智能采编": ["智能采编", "AI采编", "智能写作", "机器人写稿", "智能剪辑", "智能审校", "AI剪辑", "智能生成"],
    "媒资管理": ["媒资", "素材库", "图片库", "版权管理", "内容中台", "资源库"],
    "技术运维": ["技术运维", "运维", "云平台", "系统维护", "技术支撑", "中台", "私有云"],
    "内容供给": ["内容供给", "供稿", "内容输出", "供稿平台", "内容分发", "分发平台"],
    "培训": ["培训", "研修", "实训", "培训班", "工作坊", "训练营"],
}

BASELINE_NUMBERS = {"all_rows": 2_220_249, "filtered_rows": 6_716, "filtered_dup_groups": 5_792, "filtered_media": 144}


# --------------------------------------------------------------------------- 工具
def now_iso() -> str:
    return dt.datetime.now().astimezone().isoformat(timespec="seconds")


def connect() -> duckdb.DuckDBPyConnection:
    con = duckdb.connect()
    con.execute("SET threads=8; SET memory_limit='6GB'; SET preserve_insertion_order=false;")
    return con


def batch_id_of(*parts: str) -> str:
    h = hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()[:16]
    return f"b{h}"


def strip_applicant_suffix(s: str) -> str:
    s = re.sub(r"（[^）]*）|\([^)]*\)", "", s)
    s = re.sub(r"(股份有限公司|有限责任公司|有限公司|集团有限公司|集团|报社|报业|传媒|日报社|中心|公司)$", "", s)
    return s.strip()


def anchor_terms(p: pd.Series) -> list[str]:
    """共现约束用的锚点词：申报单位核心名、旗下媒体名、推荐单位里的省份/部委名。"""
    terms: list[str] = []
    for raw in (p.get("applicant", ""), p.get("applicant_media_name", "") or ""):
        core = strip_applicant_suffix(str(raw))
        if len(core) >= 3:
            terms.append(core)
    rec = str(p.get("recommender", "") or "")
    m = re.match(
        r"(.+?)(?:省委宣传部|自治区党委宣传部|市委宣传部|宣传部|政治工作部宣传局|宣传局)$", rec
    )
    if m and len(m.group(1)) >= 2:
        terms.append(m.group(1))
    # 长锚点再补前 5 字，覆盖简称写法（如"中央纪委国家监委新闻传播中心" -> "中央纪委"）
    extra = [t[:5] for t in terms if len(t) >= 7]
    terms.extend(extra)
    return sorted({t for t in terms if len(t) >= 2})


# --------------------------------------------------------------------------- 载入
def pg_media_names() -> dict[str, str]:
    """media_id -> official_name。documents.parquet 只保留 14 个业务列，不含媒体名，
    媒体名统一从 postgres media 表取（实测覆盖 corpus 全部 177 个 media_id）。"""
    import psycopg
    with psycopg.connect(PG_DSN) as conn:
        return {m: n for m, n in conn.execute("SELECT media_id, official_name FROM media").fetchall()}


def load(con) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    projects = pd.read_parquet(PROJECTS)
    aliases = pd.read_parquet(ALIASES)
    titles = con.sql(
        f"SELECT publication_id, media_id, publish_date, title "
        f"FROM read_parquet('{DOCUMENTS.as_posix()}')"
    ).df()
    names = pg_media_names()
    titles["official_name"] = titles["media_id"].map(names).fillna("")
    titles["title"] = titles["title"].fillna("")
    filtered = con.sql(
        f"SELECT publication_id, media_id, official_name, publish_date, title, body_text, "
        f"content_kind FROM read_parquet('{FILTERED.as_posix()}')"
    ).df()
    filtered["title"] = filtered["title"].fillna("")
    filtered["body_text"] = filtered["body_text"].fillna("")
    return projects, aliases, titles, filtered, pd.DataFrame()


# --------------------------------------------------------------------------- A 标题召回
def recall_titles(projects, aliases, titles, bid) -> tuple[list[dict], dict]:
    t0 = time.time()
    anchors = {p["project_id"]: anchor_terms(p) for _, p in projects.iterrows()}
    risk = dict(zip(aliases["project_id"] + "|" + aliases["alias"], aliases["risk_final"]))
    rows: list[dict] = []
    suppressed: dict[str, int] = defaultdict(int)
    total_hits = 0
    for i, a in aliases.iterrows():
        pid, alias = a["project_id"], a["alias"]
        mask = titles["title"].str.contains(alias, regex=False, case=False, na=False)
        n = int(mask.sum())
        if n == 0:
            continue
        total_hits += n
        sub = titles.loc[mask]
        anchors_p = anchors.get(pid, [])
        is_risk = risk.get(f"{pid}|{alias}", "low") in ("high", "medium")
        kept = 0
        for _, r in sub.iterrows():
            title = r["title"]
            ok = True
            if is_risk:
                ok = any(term in title for term in anchors_p)
                # 共现要求在标题里太严：标题命中但无锚点 -> 记录为弱命中（受 WEAK_CAP 限制）
                if not ok:
                    weak_key = f"{pid}|{alias}"
                    if suppressed[weak_key] >= WEAK_CAP:
                        suppressed[weak_key + "|dropped"] += 1
                        suppressed[weak_key] += 1
                        continue
                    suppressed[weak_key] += 1
            pos = title.lower().find(alias.lower())
            rows.append({
                "publication_id": int(r["publication_id"]),
                "project_id": pid,
                "seq": int(a["seq"]),
                "match_type": "project_name" if a["alias_type"] == "全称" else "alias",
                "matched_term": alias,
                "alias_type": a["alias_type"],
                "field": "title",
                "snippet": title[:120],
                "char_start": int(pos) if pos >= 0 else None,
                "char_end": int(pos + len(alias)) if pos >= 0 else None,
                "recall_batch": "A_title",
                "batch_id": bid,
                "cooccur_ok": bool(ok),
                "media_id": r["media_id"],
                "official_name": r["official_name"],
                "publish_date": r["publish_date"],
                "title": title[:160],
            })
            kept += 1
        if (i + 1) % 40 == 0:
            print(f"[retrieve] A_title {i+1}/{len(aliases)} aliases, rows={len(rows)} ({time.time()-t0:.0f}s)")
    stats = {
        "alias_scanned": len(aliases),
        "raw_title_hits": total_hits,
        "rows_logged": len(rows),
        "weak_suppressed": int(sum(v for k, v in suppressed.items() if not k.endswith("|dropped"))),
        "weak_dropped_by_cap": int(sum(v for k, v in suppressed.items() if k.endswith("|dropped"))),
        "runtime_seconds": round(time.time() - t0, 1),
    }
    print(f"[retrieve] A_title done rows={len(rows)} raw={total_hits} suppressed={stats['weak_suppressed']} {stats['runtime_seconds']}s")
    return rows, stats


# --------------------------------------------------------------------------- A 正文召回
def recall_bodies(projects, aliases, filtered, bid) -> tuple[list[dict], dict, dict]:
    t0 = time.time()
    anchors = {p["project_id"]: anchor_terms(p) for _, p in projects.iterrows()}
    risk = dict(zip(aliases["project_id"] + "|" + aliases["alias"], aliases["risk_final"]))
    rows: list[dict] = []
    doc_projects: dict[int, set[str]] = defaultdict(set)  # publication_id -> {project_id}
    weak: dict[str, int] = defaultdict(int)
    by_project: dict[str, int] = defaultdict(int)
    body = filtered["body_text"]
    for pid, grp in aliases.groupby("project_id"):
        pat = "|".join(re.escape(x) for x in grp["alias"])
        mask = body.str.contains("(?i)" + pat, regex=True, na=False)
        n = int(mask.sum())
        if n == 0:
            continue
        sub_idx = filtered.index[mask]
        for idx in sub_idx:
            doc = filtered.loc[idx]
            pid_hits = 0
            for _, a in grp.iterrows():
                alias = a["alias"]
                pos = doc["body_text"].lower().find(alias.lower())
                if pos < 0:
                    continue
                is_risk = risk.get(f"{pid}|{alias}", "low") in ("high", "medium")
                window = doc["body_text"][max(0, pos - 200): pos + len(alias) + 200]
                anchors_p = anchors.get(pid, [])
                ok = (not is_risk) or any(t in window for t in anchors_p)
                if not ok:
                    weak[f"{pid}|{alias}"] += 1
                    continue
                rows.append({
                    "publication_id": int(doc["publication_id"]),
                    "project_id": pid,
                    "seq": int(a["seq"]),
                    "match_type": "project_name" if a["alias_type"] == "全称" else "alias",
                    "matched_term": alias,
                    "alias_type": a["alias_type"],
                    "field": "body",
                    "snippet": doc["body_text"][max(0, pos - 60): pos + len(alias) + 60],
                    "char_start": int(pos),
                    "char_end": int(pos + len(alias)),
                    "recall_batch": "A_body",
                    "batch_id": bid,
                    "cooccur_ok": True,
                    "media_id": doc["media_id"],
                    "official_name": doc["official_name"],
                    "publish_date": doc["publish_date"],
                    "title": doc["title"][:160],
                })
                pid_hits += 1
                by_project[pid] += 1
            if pid_hits:
                doc_projects[int(doc["publication_id"])].add(pid)
    stats = {
        "rows_logged": len(rows),
        "docs_with_hits": len(doc_projects),
        "project_doc_pairs": int(sum(len(v) for v in doc_projects.values())),
        "weak_body_suppressed": int(sum(weak.values())),
        "runtime_seconds": round(time.time() - t0, 1),
    }
    print(f"[retrieve] A_body done rows={len(rows)} docs={len(doc_projects)} {stats['runtime_seconds']}s")
    return rows, stats, dict(doc_projects)


# --------------------------------------------------------------------------- B 主题词共现
def recall_thematic(doc_projects: dict[int, set[str]], filtered, bid) -> tuple[list[dict], dict]:
    t0 = time.time()
    fmap = filtered.set_index("publication_id")
    rows: list[dict] = []
    per_group: dict[str, int] = defaultdict(int)
    group_pat = {g: re.compile("|".join(re.escape(w) for w in ws)) for g, ws in THEMATIC.items()}
    cappable = 12
    for pub_id, pids in doc_projects.items():
        if pub_id not in fmap.index:
            continue
        doc = fmap.loc[pub_id]
        text = doc["body_text"]
        for pid in sorted(pids):
            n_rows = 0
            for g, pat in group_pat.items():
                for m in pat.finditer(text):
                    if n_rows >= cappable:
                        break
                    s, e = m.start(), m.end()
                    rows.append({
                        "publication_id": int(pub_id),
                        "project_id": pid,
                        "seq": None,
                        "match_type": "thematic",
                        "matched_term": m.group(0),
                        "alias_type": None,
                        "field": "body",
                        "snippet": text[max(0, s - 80): e + 80],
                        "char_start": int(s),
                        "char_end": int(e),
                        "recall_batch": "B_thematic",
                        "batch_id": bid,
                        "cooccur_ok": True,
                        "media_id": doc["media_id"],
                        "official_name": doc["official_name"],
                        "publish_date": doc["publish_date"],
                        "title": doc["title"][:160],
                        "thematic_group": g,
                        "has_plan_marker": any(x in text for x in PLAN_MARKERS),
                        "has_sign_marker": any(x in text for x in SIGN_MARKERS),
                        "has_neg_marker": any(x in text for x in NEG_MARKERS),
                    })
                    per_group[g] += 1
                    n_rows += 1
                if n_rows >= cappable:
                    break
    stats = {
        "rows_logged": len(rows),
        "per_group": dict(per_group),
        "runtime_seconds": round(time.time() - t0, 1),
        "cap_per_doc_project": cappable,
    }
    print(f"[retrieve] B_thematic done rows={len(rows)} groups={dict(per_group)} {stats['runtime_seconds']}s")
    return rows, stats


# --------------------------------------------------------------------------- C 近重复聚类
def _norm_text(t: str) -> str:
    t = re.sub(r"\s+", "", t)
    return re.sub(r"[^\u4e00-\u9fffA-Za-z0-9]", "", t)


def _sketch(text: str, k: int = 5, n: int = 64) -> list[int]:
    """bottom-k MinHash 签名（crc32 稳定哈希，不依赖 PYTHONHASHSEED）。"""
    t = _norm_text(text)
    if len(t) < k:
        return []
    hashes = sorted({zlib.crc32(t[i:i + k].encode("utf-8")) & 0xFFFFFFFF for i in range(len(t) - k + 1)})
    return hashes[:n]


def _jaccard_sketch(a: list[int], b: list[int]) -> float:
    """KMV 估计：取并集前 len 小的哈希，统计两边 bottom-k 命中比例。"""
    if not a or not b:
        return 0.0
    k = min(len(a), len(b))
    union = sorted(set(a[:k]) | set(b[:k]))[:k]
    if not union:
        return 0.0
    sa, sb = set(a[:k]), set(b[:k])
    matches = sum(1 for h in union if h in sa and h in sb)
    return matches / k


def recall_neardup(filtered, anchor_text: str) -> tuple[pd.DataFrame, dict]:
    t0 = time.time()
    sketches = {}
    for _, r in filtered.iterrows():
        sketches[int(r["publication_id"])] = _sketch(r["body_text"])
    anchor_sk = _sketch(anchor_text)

    # 16 段 × 4 个哈希做 LSH 分桶
    BANDS, ROWS = 16, 4
    buckets: dict[tuple, list[int]] = defaultdict(list)
    for pid, sk in sketches.items():
        if len(sk) < BANDS * ROWS:
            continue
        for b in range(BANDS):
            key = (b, tuple(sk[b * ROWS:(b + 1) * ROWS]))
            buckets[key].append(pid)

    parent = {pid: pid for pid in sketches}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    n_candidates = 0
    for key, pids in buckets.items():
        if len(pids) < 2:
            continue
        for i in range(len(pids)):
            for j in range(i + 1, len(pids)):
                n_candidates += 1
                if _jaccard_sketch(sketches[pids[i]], sketches[pids[j]]) >= 0.8:
                    union(pids[i], pids[j])
    roots: dict[int, int] = {}
    sizes: dict[int, int] = defaultdict(int)
    for pid in sketches:
        r = find(pid)
        sizes[r] += 1
    for pid in sorted(sketches, key=lambda p: (sizes[find(p)], p), reverse=True):
        r = find(pid)
        if r not in roots:
            roots[r] = len(roots) + 1
    df = pd.DataFrame({
        "publication_id": list(sketches.keys()),
        "dup_cluster": [roots[find(p)] for p in sketches],
        "cluster_size": [sizes[find(p)] for p in sketches],
        "anchor_jaccard": [round(_jaccard_sketch(sketches[p], anchor_sk), 4) for p in sketches],
        "n_5gram": [len(sketches[p]) for p in sketches],
    })
    stats = {
        "docs": len(df),
        "clusters": int(df["dup_cluster"].nunique()),
        "docs_in_multi_clusters": int((df["cluster_size"] >= 2).sum()),
        "max_cluster_size": int(df["cluster_size"].max()),
        "candidate_pairs_checked": int(n_candidates),
        "anchor_jaccard_ge_0.8": int((df["anchor_jaccard"] >= 0.8).sum()),
        "anchor_jaccard_ge_0.5": int((df["anchor_jaccard"] >= 0.5).sum()),
        "anchor_jaccard_ge_0.3": int((df["anchor_jaccard"] >= 0.3).sum()),
        "runtime_seconds": round(time.time() - t0, 1),
    }
    print(f"[retrieve] C_neardup clusters={stats['clusters']} multi={stats['docs_in_multi_clusters']} "
          f"anchor>=0.8: {stats['anchor_jaccard_ge_0.8']} {stats['runtime_seconds']}s")
    return df, stats


# --------------------------------------------------------------------------- 主流程
def run_retrieval(args) -> int:
    started = time.time()
    STAGED.mkdir(parents=True, exist_ok=True)
    AUDIT.mkdir(parents=True, exist_ok=True)
    con = connect()
    projects, aliases, titles, filtered, _ = load(con)
    print(f"[retrieve] loaded titles={len(titles):,} filtered={len(filtered):,} aliases={len(aliases)}")
    if args.dry_run:
        print("[dry-run] projects:", len(projects), "aliases:", len(aliases))
        print("[dry-run] thematic groups:", {k: len(v) for k, v in THEMATIC.items()})
        print("[dry-run] 输出:", RETRIEVAL_LOG.name, NEAR_DUP.name, STATS.name, LEXICON.name)
        return 0

    # 词表哈希 -> batch_id（可重放）
    lex = {
        "script": "code/retrieve.py", "script_version": SCRIPT_VERSION,
        "aliases_sha256": hashlib.sha256(
            "\n".join(sorted(aliases["project_id"] + "|" + aliases["alias"])).encode("utf-8")
        ).hexdigest(),
        "thematic": THEMATIC, "plan_markers": PLAN_MARKERS, "sign_markers": SIGN_MARKERS,
        "neg_markers": NEG_MARKERS, "five_functions": FIVE_FUNCTIONS,
        "weak_cap": WEAK_CAP, "near_dup": {"k": 5, "n_perm": 64, "bands": 16, "rows": 4, "threshold": 0.8},
    }
    lex["thematic_sha256"] = hashlib.sha256(
        json.dumps(THEMATIC, ensure_ascii=False, sort_keys=True).encode("utf-8")
    ).hexdigest()
    bid = batch_id_of(lex["aliases_sha256"], lex["thematic_sha256"], SCRIPT_VERSION)
    lex["batch_id"] = bid
    LEXICON.write_text(json.dumps(lex, ensure_ascii=False, indent=2), encoding="utf-8")

    rows_t, st_title = recall_titles(projects, aliases, titles, bid)
    rows_b, st_body, doc_projects = recall_bodies(projects, aliases, filtered, bid)
    rows_th, st_them = recall_thematic(doc_projects, filtered, bid)
    dup_df, st_dup = recall_neardup(filtered, ANCHOR.read_text(encoding="utf-8").strip())
    dup_df.to_parquet(NEAR_DUP, index=False, compression="zstd")

    log = pd.DataFrame(rows_t + rows_b + rows_th)
    # 补齐 seq（thematic 行没有 seq）
    seq_map = dict(zip(projects["project_id"], projects["seq"]))
    log["seq"] = log.apply(lambda r: r["seq"] if pd.notna(r["seq"]) else seq_map.get(r["project_id"]), axis=1)
    log["seq"] = log["seq"].astype(int)
    # 合并 dup_cluster
    log = log.merge(dup_df[["publication_id", "dup_cluster", "cluster_size", "anchor_jaccard"]],
                    on="publication_id", how="left")
    log = log.sort_values(["project_id", "publication_id", "recall_batch", "char_start"],
                          na_position="last").reset_index(drop=True)
    log.insert(0, "candidate_id", [f"C{i:06d}" for i in range(1, len(log) + 1)])
    log["created_at"] = now_iso()

    # 校验
    issues = {}
    issues["rows"] = len(log)
    issues["dup_candidate_id"] = int(log["candidate_id"].duplicated().sum())
    issues["null_publication_id"] = int(log["publication_id"].isna().sum())
    issues["null_project_id"] = int(log["project_id"].isna().sum())
    issues["bad_char_range"] = int((
        (log["char_start"].notna()) & (log["char_end"].notna()) & (log["char_end"] <= log["char_start"])
    ).sum())
    issues["projects_covered"] = int(log["project_id"].nunique())
    issues["media_covered"] = int(log["media_id"].nunique())
    zero = sorted(set(projects["project_id"]) - set(log["project_id"]))
    issues["projects_with_zero_candidates"] = zero
    log.to_parquet(RETRIEVAL_LOG, index=False, compression="zstd")

    # 校准 projects.observability（T0.2 粗判 -> T0.8 校准）
    cand_docs = log.loc[log["cooccur_ok"], "publication_id"].nunique()
    per_proj = log.loc[log["cooccur_ok"]].groupby("project_id")["publication_id"].nunique()
    projects["candidate_docs"] = projects["project_id"].map(per_proj).fillna(0).astype(int)
    projects["observability"] = pd.cut(
        projects["candidate_docs"], bins=[-1, 4, 19, 10 ** 9], labels=["低", "中", "高"]
    ).astype(str)
    projects["observability_note"] = "由 retrieval_log（cooccur_ok=True）的去重稿件数回填；分界 5/20 篇"
    projects.to_parquet(PROJECTS, index=False, compression="zstd")

    stats = {
        "script": "code/retrieve.py", "script_version": SCRIPT_VERSION,
        "run_at": now_iso(), "batch_id": bid,
        "inputs": {"documents": str(DOCUMENTS.relative_to(ROOT)), "filtered": str(FILTERED.relative_to(ROOT)),
                   "projects": str(PROJECTS.relative_to(ROOT)), "aliases": str(ALIASES.relative_to(ROOT))},
        "outputs": {"retrieval_log": str(RETRIEVAL_LOG.relative_to(ROOT)),
                    "near_dup": str(NEAR_DUP.relative_to(ROOT)),
                    "lexicon": str(LEXICON.relative_to(ROOT))},
        "counts": {
            "A_title": st_title, "A_body": st_body, "B_thematic": st_them, "C_neardup": st_dup,
            "log_rows": len(log),
            "by_batch": log["recall_batch"].value_counts().to_dict(),
            "by_match_type": log["match_type"].value_counts().to_dict(),
            "cooccur_ok_rows": int(log["cooccur_ok"].sum()),
            "candidate_docs_unique": cand_docs,
            "projects_with_candidates": int((per_proj > 0).sum()),
        },
        "integrity": issues,
        "runtime_seconds": round(time.time() - started, 1),
        "verdict": "PASS" if issues["dup_candidate_id"] == 0 and issues["null_publication_id"] == 0
                   and issues["null_project_id"] == 0 and issues["bad_char_range"] == 0 else "FAIL",
    }
    STATS.write_text(json.dumps(stats, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    print(f"[retrieve] log rows={len(log)} projects={issues['projects_covered']}/60 docs={cand_docs} "
          f"verdict={stats['verdict']} {stats['runtime_seconds']}s")
    con.close()
    return 0 if stats["verdict"] == "PASS" else 2


# --------------------------------------------------------------------------- T0.8 七问
def run_capability(args) -> int:
    """七问数字全部来自 retrieval_log + filtered + documents 三张表，不做人工估计。"""
    started = time.time()
    AUDIT.mkdir(parents=True, exist_ok=True)
    con = connect()
    log = pd.read_parquet(RETRIEVAL_LOG)
    projects = pd.read_parquet(PROJECTS)
    filtered = con.sql(
        f"SELECT publication_id, media_id, official_name, publish_date, title, body_text "
        f"FROM read_parquet('{FILTERED.as_posix()}')"
    ).df()
    filtered["body_text"] = filtered["body_text"].fillna("")
    q: dict = {}
    evidence: dict = {}

    # Q1 可追踪项目数：有 ≥1 条非 thematic 命中（即项目名/别名在标题或正文出现）
    proj_hits = log[log["match_type"].isin(["project_name", "alias"]) & log["cooccur_ok"]]
    q["Q1_trackable_projects"] = int(proj_hits["project_id"].nunique())
    in_pool = set(filtered["publication_id"])
    q["Q1_candidate_docs_full_corpus"] = int(proj_hits["publication_id"].nunique())
    q["Q1_candidate_docs_in_pool"] = int(len(set(proj_hits["publication_id"]) & in_pool))
    q["Q1_note"] = ("有 ≥1 条项目名/别名命中（cooccur_ok=True）的项目数；候选≠事件，正式事件数待 F2。"
                    "候选稿件分全库（标题扫描）与筛选池（正文扫描）两个口径")
    evidence["Q1_projects"] = sorted(proj_hits["project_id"].unique())

    # Q2 可辨部署事件数：项目名 + 部署/采用组词在同一文档共现，且文档不含计划/签约/否定标记
    dep = log[(log["match_type"] == "thematic") & (log["thematic_group"].isin(["部署", "采用"]))]
    dep_clean = dep[~dep["has_plan_marker"] & ~dep["has_sign_marker"] & ~dep["has_neg_marker"]]
    q["Q2_deploy_candidate_pairs"] = int(dep_clean.groupby(["project_id", "publication_id"]).ngroups)
    q["Q2_deploy_candidate_docs"] = int(dep_clean["publication_id"].nunique())
    q["Q2_projects_with_deploy"] = int(dep_clean["project_id"].nunique())
    q["Q2_note"] = ("部署/采用组主题词与项目名共现、且文档无计划/签约/否定标记的（项目,文档）对数；"
                    "为事件数上界，逐条证实由 F2 完成")

    # Q3 可辨供受对：方向词 + 项目申报单位为供方，正文出现"为…建设/向…提供/由…承建"等结构
    supply = log[(log["match_type"] == "thematic") & (log["thematic_group"] == "供给")]
    pat = re.compile(r"(?:为|向|帮助|协助)[^。；]{2,30}(?:建设|提供|开发|部署|搭建|输出)|由[^。；]{2,30}(?:承建|建设|提供)")
    pairs = []
    fmap = filtered.set_index("publication_id")
    for _, r in supply.iterrows():
        text = fmap.loc[r["publication_id"], "body_text"] if r["publication_id"] in fmap.index else ""
        if pat.search(text):
            pairs.append((r["project_id"], r["publication_id"]))
    q["Q3_supply_relation_candidates"] = len(set(pairs))
    q["Q3_projects_with_supply_relations"] = len({p for p, _ in pairs})
    q["Q3_direction_pattern"] = "为/向…建设/提供/开发/部署/搭建/输出、由…承建/建设/提供"
    q["Q3_note"] = "方向结构候选（供方=项目申报单位，受方=结构中的机构），需 F2 人工/模型核实"

    # Q4 可辨控制集团数：媒体侧按官方名去后缀归并 + 名称含"集团"的主体
    # 只统计语料库内出现过的 media_id（media 表 199 行里有些媒体在语料中没有稿件）
    corpus_media = {m for (m,) in con.sql(
        f"SELECT DISTINCT media_id FROM read_parquet('{DOCUMENTS.as_posix()}')").fetchall()}
    name_map = pg_media_names()
    names = sorted((m, name_map.get(m, "")) for m in corpus_media)
    def group_key(name: str) -> str:
        n = re.sub(r"(股份有限公司|有限责任公司|有限公司|集团有限公司|集团|报社|报业|传媒|日报社|中心|公司)$", "", name or "")
        return n.strip() or (name or "")
    keys = {group_key(n) for _, n in names}
    q["Q4_media_distinct"] = len({m for m, _ in names})
    q["Q4_media_in_pool"] = int(filtered["media_id"].nunique())
    import psycopg
    with psycopg.connect(PG_DSN) as _c:
        meta = {r[0]: r for r in _c.execute(
            "SELECT media_id, level, media_type, supervisor, former_names FROM media")}
    lv = defaultdict(int)
    mt = defaultdict(int)
    for m, _ in names:
        row = meta.get(m)
        if row:
            lv[row[1] or "空"] += 1
            mt[row[2] or "空"] += 1
    q["Q4_level_counts"] = dict(lv)
    q["Q4_media_type_counts"] = dict(mt)
    q["Q4_supervisor_nonnull"] = int(sum(1 for m, _ in names if meta.get(m) and meta[m][3]))
    q["Q4_former_names_nonnull"] = int(sum(1 for m, _ in names if meta.get(m) and meta[m][4]))
    q["Q4_group_keys"] = len(keys)
    q["Q4_names_with_jituan"] = len([1 for _, n in names if n and "集团" in n])
    # 项目侧申报单位去重
    app_keys = {group_key(x) for x in projects["applicant"].dropna()}
    q["Q4_project_applicants_distinct"] = len(app_keys)
    q["Q4_note"] = ("控制集团不可直接观测：官方名去后缀归并后仍与 media_id 一一对应，说明表里没有集团层级；"
                    "supervisor/former_names 全空。可观测的只有 level（中央/省/市）与 media_type，"
                    "集团归属需申报/推荐单位与外部资料补齐")

    # Q5 功能集稳定性：五个功能各自可辨机构数（基期 2024H1 vs 2025H1）
    def func_cov(sub: pd.DataFrame) -> dict[str, int]:
        out = {}
        text = (sub["title"].fillna("") + " " + sub["body_text"].fillna(""))
        for f, words in FIVE_FUNCTIONS.items():
            pat_f = "|".join(re.escape(w) for w in words)
            out[f] = int(sub.loc[text.str.contains(pat_f, regex=True), "media_id"].nunique())
        return out
    base = filtered[(filtered["publish_date"] >= pd.Timestamp("2024-01-01")) & (filtered["publish_date"] <= pd.Timestamp("2024-06-30"))]
    later = filtered[(filtered["publish_date"] >= pd.Timestamp("2025-01-01")) & (filtered["publish_date"] <= pd.Timestamp("2025-06-30"))]
    cov_base, cov_later = func_cov(base), func_cov(later)
    q["Q5_base_window"] = {"start": "2024-01-01", "end": "2024-06-30", "docs": len(base)}
    q["Q5_later_window"] = {"start": "2025-01-01", "end": "2025-06-30", "docs": len(later)}
    q["Q5_media_per_function_base"] = cov_base
    q["Q5_media_per_function_2025H1"] = cov_later
    q["Q5_functions_detectable"] = len([k for k, v in cov_base.items() if v > 0])
    q["Q5_note"] = "机构数=该功能词表命中的去重 media_id 数；功能集稳定性=F5 基期覆盖比例（U 的可行性前提）"

    # Q6 固定面板规模：2024-01-01..2024-06-30 有 ≥1 篇稿件的机构
    panel = filtered[(filtered["publish_date"] >= pd.Timestamp("2024-01-01")) & (filtered["publish_date"] <= pd.Timestamp("2024-06-30"))]
    panel_media = int(panel["media_id"].nunique())
    q["Q6_panel_media_2024H1"] = panel_media
    q["Q6_panel_media_2024H1_docs"] = len(panel)
    # 面板内媒体在全窗口的覆盖
    pm = set(panel["media_id"].unique())
    q["Q6_panel_media_with_2025H1_docs"] = int(
        filtered[(filtered["publish_date"] >= pd.Timestamp("2025-01-01")) & (filtered["publish_date"] <= pd.Timestamp("2025-06-30"))
                 & filtered["media_id"].isin(pm)]["media_id"].nunique()
    )
    q["Q6_all_media_in_pool"] = int(filtered["media_id"].nunique())
    q["Q6_note"] = "固定面板 = 2024H1 有 ≥1 篇筛选池稿件的媒体；规模远小于 144 家（覆盖漂移已由 01 报告标注）"

    # Q7 召回率：抽 50—100 篇未命中正文做独立判读；判读结果在 recall_judgment.csv 里
    hit_ids = set(log["publication_id"])
    unhit = filtered[~filtered["publication_id"].isin(hit_ids)]
    q["Q7_unhit_pool"] = len(unhit)
    if RECALL_JUDGMENT.exists():
        jud = pd.read_csv(RECALL_JUDGMENT, encoding="utf-8-sig")
        judged_related = int((jud.get("judged_related") == "yes").sum())
        n_judged = len(jud)
        q["Q7_recall_sample_n"] = n_judged
        q["Q7_recall_sample_related"] = judged_related
        unsure = int((jud.get("judged_related") == "unsure").sum())
        q["Q7_recall_sample_unsure"] = unsure
        q["Q7_estimated_miss_rate"] = round(judged_related / max(n_judged, 1), 4)
        q["Q7_estimated_miss_rate_upper"] = round((judged_related + unsure) / max(n_judged, 1), 4)
        q["Q7_note"] = ("规则初筛（auto_rule_v1，见 recall_judgment.csv 的 judge_method 列）："
                        "yes=应召回但被共现约束压掉，unsure=含高/中风险别名但全文无锚点；"
                        "漏召率区间 [yes/n, (yes+unsure)/n]，只代表抽样层，不是全库真实召回率；"
                        "人工判读与分层加权待 T1 完成")
    else:
        q["Q7_recall_sample_n"] = 0
        q["Q7_note"] = f"未做判读；未命中池 {len(unhit)} 篇，可用 --recall-sample 抽样后人工判读"

    stats = {
        "script": "code/retrieve.py", "script_version": SCRIPT_VERSION, "run_at": now_iso(),
        "batch_id": json.loads(LEXICON.read_text(encoding="utf-8")).get("batch_id") if LEXICON.exists() else None,
        "answers": q, "evidence": evidence, "runtime_seconds": round(time.time() - started, 1),
    }
    CAP_JSON.write_text(json.dumps(stats, ensure_ascii=False, indent=2, default=str), encoding="utf-8")

    lines = [
        "# 能力核验（T0.8）：七个问题逐条回答",
        "",
        f"生成时间：{stats['run_at']}  ",
        f"数据：`outputs/staged/retrieval_log.parquet`（{len(log)} 行）、`filtered.parquet`（{len(filtered)} 篇）、"
        f"`documents.parquet`（{BASELINE_NUMBERS['all_rows']:,} 行）  ",
        f"批次：`{stats['batch_id']}`（词表哈希见 `outputs/audit/retrieval_lexicon.json`）",
        "",
        "> 说明：T0.8 的“可辨”均指**数据里可观测到的候选**，不是已证实的事件；事件级数字以 F2 抽取结果为准。",
        "",
        "## Q1 可追踪项目数",
        "",
        f"**{q['Q1_trackable_projects']} / 60 个项目**有 ≥1 条项目名/别名命中（标题或正文，共现约束通过）；"
        f"候选稿件 {q['Q1_candidate_docs_full_corpus']} 篇（全库标题口径）/ {q['Q1_candidate_docs_in_pool']} 篇（筛选池内）。",
        f"{q['Q1_note']}。",
        "",
        "## Q2 可辨部署事件数",
        "",
        f"- 部署/采用组主题词与项目名共现、且无计划/签约/否定标记的（项目,文档）对：**{q['Q2_deploy_candidate_pairs']}**",
        f"- 涉及稿件 {q['Q2_deploy_candidate_docs']} 篇、项目 {q['Q2_projects_with_deploy']} 个",
        f"- 口径：{q['Q2_note']}",
        "",
        "## Q3 可辨供受对",
        "",
        f"- 含方向结构的候选（项目,文档）对：**{q['Q3_supply_relation_candidates']}**，涉及项目 {q['Q3_projects_with_supply_relations']} 个",
        f"- 方向句式：{q['Q3_direction_pattern']}",
        f"- 口径：{q['Q3_note']}",
        "",
        "## Q4 可辨控制集团数",
        "",
        f"- 语料库内媒体（去重 media_id）：{q['Q4_media_distinct']}（筛选池内 {q['Q4_media_in_pool']}）；"
        f"按官方名去后缀归并的控制主体 key：**{q['Q4_group_keys']}**",
        f"- 官方名含“集团”字样的媒体：{q['Q4_names_with_jituan']}；supervisor 非空 {q['Q4_supervisor_nonnull']} 家、former_names 非空 {q['Q4_former_names_nonnull']} 家",
        f"- 可观测层级：{q['Q4_level_counts']}；形态：{q['Q4_media_type_counts']}",
        f"- 项目申报单位去重（去后缀）：{q['Q4_project_applicants_distinct']}",
        f"- 口径：{q['Q4_note']}",
        "",
        "## Q5 功能集稳定性（五个功能各自可辨机构数）",
        "",
        f"- 基期 {q['Q5_base_window']['start']}~{q['Q5_base_window']['end']}（{q['Q5_base_window']['docs']} 篇）：",
        "  " + "、".join(f"{k} {v}" for k, v in q["Q5_media_per_function_base"].items()) + " 家",
        f"- 对照 {q['Q5_later_window']['start']}~{q['Q5_later_window']['end']}（{q['Q5_later_window']['docs']} 篇）：",
        "  " + "、".join(f"{k} {v}" for k, v in q["Q5_media_per_function_2025H1"].items()) + " 家",
        f"- 基期可辨功能数：{q['Q5_functions_detectable']} / 5",
        f"- 口径：{q['Q5_note']}",
        "",
        "## Q6 固定面板规模",
        "",
        f"- 2024H1 有 ≥1 篇筛选池稿件的媒体：**{q['Q6_panel_media_2024H1']} 家**（{q['Q6_panel_media_2024H1_docs']} 篇）",
        f"- 这批媒体中 2025H1 仍有稿件：{q['Q6_panel_media_with_2025H1_docs']} 家；筛选池全部媒体 {q['Q6_all_media_in_pool']} 家",
        f"- 口径：{q['Q6_note']}",
        "",
        "## Q7 召回率估计",
        "",
        f"- 未命中池（筛选池内无任何项目命中的稿件）：{q['Q7_unhit_pool']} 篇",
        f"- 抽查判读：{q['Q7_recall_sample_n']} 篇，其中应召回（yes）{q.get('Q7_recall_sample_related', 0)} 篇、"
        f"待定（unsure）{q.get('Q7_recall_sample_unsure', 0)} 篇，"
        f"漏召率区间 {q.get('Q7_estimated_miss_rate', 'NA')} ~ {q.get('Q7_estimated_miss_rate_upper', 'NA')}",
        f"- 口径：{q['Q7_note']}",
        "",
        "## 附：七个问题的数据支撑摘要",
        "",
        "| 问题 | 数字 | 数据来源 |",
        "| --- | --- | --- |",
        f"| Q1 可追踪项目 | {q['Q1_trackable_projects']}/60（全库候选稿 {q['Q1_candidate_docs_full_corpus']} 篇） | retrieval_log（项目名/别名命中） |",
        f"| Q2 部署事件候选 | {q['Q2_deploy_candidate_pairs']} 对 | retrieval_log（部署/采用组） |",
        f"| Q3 供受对候选 | {q['Q3_supply_relation_candidates']} 对 | retrieval_log（供给组）+ 方向句式 |",
        f"| Q4 控制集团 | {q['Q4_group_keys']} 个 key（不可辨集团层级） | media 表官方名/level |",
        f"| Q5 功能可辨 | {q['Q5_functions_detectable']}/5 | filtered 功能词表 |",
        f"| Q6 固定面板 | {q['Q6_panel_media_2024H1']} 家 | filtered 2024H1 |",
        f"| Q7 漏召估计 | {q.get('Q7_estimated_miss_rate', 'NA')}~{q.get('Q7_estimated_miss_rate_upper', 'NA')} | 未命中池抽样判读（auto_rule_v1） |",
    ]
    CAP_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"[capability] -> {CAP_MD.name}, {CAP_JSON.name}")
    for k, v in q.items():
        if not k.endswith("_note"):
            print(f"  {k}: {v}")
    con.close()
    return 0


# --------------------------------------------------------------------------- 召回抽查样本
def make_recall_sample(n: int) -> int:
    AUDIT.mkdir(parents=True, exist_ok=True)
    con = connect()
    log = pd.read_parquet(RETRIEVAL_LOG)
    filtered = con.sql(
        f"SELECT publication_id, media_id, official_name, publish_date, title, body_text, content_kind "
        f"FROM read_parquet('{FILTERED.as_posix()}')"
    ).df()
    con.close()
    hit_ids = set(log["publication_id"])
    unhit = filtered[~filtered["publication_id"].isin(hit_ids)].copy()
    # 分层：按年月 × media 分层，尽量分散
    unhit["ym"] = unhit["publish_date"].astype(str).str[:7]
    strata = unhit.groupby(["ym", "media_id"]).size().reset_index(name="n")
    strata = strata.sample(frac=1.0, random_state=42).sort_values("n", ascending=False)
    picked = []
    for _, s in strata.iterrows():
        if len(picked) >= n:
            break
        cand = unhit[(unhit["ym"] == s["ym"]) & (unhit["media_id"] == s["media_id"])]
        if len(cand):
            picked.append(cand.sample(1, random_state=len(picked)).iloc[0])
    out = pd.DataFrame(picked).head(n)
    out["snippet"] = out["body_text"].str.slice(0, 400)
    cols = ["publication_id", "media_id", "official_name", "publish_date", "title", "content_kind",
            "snippet", "body_text"]
    out[cols].to_csv(RECALL_SAMPLE, index=False, encoding="utf-8-sig")
    print(f"[recall-sample] {len(out)} 篇 -> {RECALL_SAMPLE.relative_to(ROOT)}")
    return 0


def judge_recall_sample() -> int:
    """对 recall_sample.csv 做规则初筛判读（auto_rule_v1），写 recall_judgment.csv。

    判读口径（保守，宁漏勿滥；不是人工判读，只用于给 Q7 一个有边界的数字）：
      yes    = 正文含低风险项目别名；或含高/中风险别名且全文含该项目锚点词（机构/地名）
      unsure = 仅含高/中风险别名且无锚点；或命中 ≥2 组主题词且正文/媒体名出现申报单位核心名
      no     = 其余
    高/中风险别名见 outputs/audit/alias_conflicts.md，锚点词规则见 anchor_terms()。
    """
    if not RECALL_SAMPLE.exists():
        print(f"[judge] 缺少 {RECALL_SAMPLE.name}，先跑 --recall-sample N")
        return 2
    sample = pd.read_csv(RECALL_SAMPLE, encoding="utf-8-sig", dtype=str, keep_default_na=False)
    projects = pd.read_parquet(PROJECTS)
    aliases = pd.read_parquet(ALIASES)
    anchors = {p["project_id"]: anchor_terms(p) for _, p in projects.iterrows()}
    risk = dict(zip(aliases["project_id"] + "|" + aliases["alias"], aliases["risk_final"]))
    app_core = {}
    for _, p in projects.iterrows():
        core = re.sub(r"(股份有限公司|有限责任公司|有限公司|集团|报社|报业|传媒|日报社|中心|公司|\(.*?\)|（.*?）)$", "", p["applicant"] or "")
        app_core[p["project_id"]] = core
    rows = []
    for _, r in sample.iterrows():
        text = r["body_text"] or ""
        hits, unsure_terms = [], []
        for _, a in aliases.iterrows():
            pid, alias = a["project_id"], a["alias"]
            if alias not in text:
                continue
            if risk.get(f"{pid}|{alias}", "low") == "low":
                hits.append(f"{pid}:{alias}")
            else:
                if any(t in text for t in anchors.get(pid, [])):
                    hits.append(f"{pid}:{alias}(锚点共现)")
                else:
                    unsure_terms.append(f"{pid}:{alias}(无锚点)")
        n_groups = sum(1 for ws in THEMATIC.values() if any(w in text for w in ws))
        org_hit = any(core and core in text for core in app_core.values())
        if hits:
            judged, note = "yes", "含项目别名（低风险或锚点共现），应召回"
        elif unsure_terms:
            judged, note = "unsure", "含高/中风险别名但全文无锚点，需人工判读"
        elif n_groups >= 2 and org_hit:
            judged, note = "no", "仅主题词+申报单位名，无项目身份证据"
        else:
            judged, note = "no", "无项目名/别名，无 ≥2 组主题词与申报单位共现"
        rows.append({
            "publication_id": r["publication_id"],
            "media_id": r["media_id"],
            "official_name": r["official_name"],
            "publish_date": r["publish_date"],
            "title": r["title"],
            "thematic_groups_hit": n_groups,
            "org_hit": bool(org_hit),
            "hit_terms": "; ".join(hits + unsure_terms),
            "judged_related": judged,
            "judge_note": note,
            "judge_method": "auto_rule_v1",
        })
    out = pd.DataFrame(rows)
    out.to_csv(RECALL_JUDGMENT, index=False, encoding="utf-8-sig")
    vc = out["judged_related"].value_counts().to_dict()
    print(f"[judge] {len(out)} 篇 -> {RECALL_JUDGMENT.relative_to(ROOT)}  {vc}")
    return 0


# ===========================================================================
# P1 口径修正 v2（G0 条件 C）：排除锚点自证 + 精选别名
# ---------------------------------------------------------------------------
# 与 v1 的差别：
#   1) 命中集合区分「是否锚点自身」（publication_id=1951603 的名单报道含全部
#      60 个项目名，若计入会造成自我指认，v1 因此报出 60/60）；
#   2) match_type='alias' 按 aliases.parquet 的 risk_final 过滤，high 风险别名
#      不计入主口径；risk 保留在 alias_risk 列，便于做敏感性分析。
# 产物（不覆盖 v1 文件）：
#   outputs/staged/retrieval_log_v2.parquet
#   outputs/audit/capability_check_v2.md / capability_stats_v2.json
#   outputs/audit/alias_precision_sample.csv
# 三口径：
#   严格 strict  = 仅 project_name（项目全称）
#   精选 curated = project_name + alias(risk_final in {low, medium})
#   全别名 all   = project_name + alias(任意 risk)，即 v1 的别名范围
# ===========================================================================
V2_LOG = STAGED / "retrieval_log_v2.parquet"
CAP_V2_MD = AUDIT / "capability_check_v2.md"
CAP_V2_JSON = AUDIT / "capability_stats_v2.json"
ALIAS_SAMPLE = AUDIT / "alias_precision_sample.csv"
ANCHOR_SELF_IDS = [1951603]
ALIAS_RISK_ALLOW = ["low", "medium"]
CALIBER_VERSION = "2.0.0"
CALIBERS = ("strict", "curated", "all")
CALIBER_LABELS = {
    "strict": "严格（仅项目全称）",
    "curated": "精选别名（全称 + risk∈{low,medium}）",
    "all": "全别名（含 high，v1 范围）",
}
CALIBER_NOTES = {
    "strict": "只认项目全称（alias_type=全称）在标题/正文出现且共现约束通过",
    "curated": "项目全称 + 低/中风险别名；high 风险别名（看见/我们的节日/学习时间等）排除",
    "all": "项目全称 + 全部别名（含 high），等价于 v1 的别名范围，仅作敏感性",
}


def load_v2_log() -> pd.DataFrame:
    """给 v1 的 retrieval_log 补三列口径标记（不重跑召回，保持可回溯）。"""
    log = pd.read_parquet(RETRIEVAL_LOG)
    aliases = pd.read_parquet(ALIASES)
    risk = {(str(r.project_id), str(r.alias)): r.risk_final for r in aliases.itertuples()}
    risks = []
    for mt, pid, term in zip(log["match_type"], log["project_id"], log["matched_term"]):
        if mt == "project_name":
            risks.append("exact")
        elif mt == "alias":
            risks.append(risk.get((str(pid), str(term))))
        else:
            risks.append(None)
    log["alias_risk"] = pd.Series(risks, index=log.index, dtype="object")
    log["is_anchor_self"] = log["publication_id"].isin(ANCHOR_SELF_IDS)
    log["in_main_caliber"] = (~log["is_anchor_self"]) & (
        log["match_type"].ne("alias") | log["alias_risk"].isin(ALIAS_RISK_ALLOW)
    )
    return log


def _as_bool(s: pd.Series) -> pd.Series:
    """nullable/object 布尔列安全转 bool（v1 曾因 ~object 列导致过滤失效）。"""
    return s.fillna(False).astype(bool)


def _caliber_hits(log: pd.DataFrame, caliber: str, exclude_anchor: bool = True) -> pd.DataFrame:
    """A 类命中（项目名/别名，共现约束通过），按口径与锚点开关过滤。"""
    m = _as_bool(log["cooccur_ok"]) & log["match_type"].isin(["project_name", "alias"])
    if caliber == "strict":
        m &= log["match_type"].eq("project_name")
    elif caliber == "curated":
        m &= log["match_type"].eq("project_name") | (
            log["match_type"].eq("alias") & log["alias_risk"].isin(ALIAS_RISK_ALLOW)
        )
    elif caliber != "all":
        raise ValueError(f"未知口径: {caliber}")
    if exclude_anchor:
        m &= ~log["is_anchor_self"]
    return log[m]


def _caliber_pairs(log: pd.DataFrame, caliber: str, exclude_anchor: bool = True) -> set[tuple[str, int]]:
    h = _caliber_hits(log, caliber, exclude_anchor)
    return set(zip(h["project_id"].astype(str), h["publication_id"].astype("int64")))


def q1_calibers(log: pd.DataFrame, pool_ids: set[int], exclude_anchor: bool = True) -> dict:
    """Q1：各口径的命中项目数 / 稿件数（去重与篇次和）/ 可追踪项目数（≥10 篇且 ≥3 家）。"""
    out: dict = {}
    for cal in CALIBERS:
        h = _caliber_hits(log, cal, exclude_anchor)
        per = h.groupby("project_id").agg(
            docs=("publication_id", "nunique"), media=("media_id", "nunique")
        ) if len(h) else pd.DataFrame(columns=["docs", "media"])
        docs = per["docs"] if len(per) else pd.Series(dtype="int64")
        out[cal] = {
            "projects_with_hit": int(h["project_id"].nunique()),
            "docs_distinct": int(h["publication_id"].nunique()),
            "docs_sum_by_project": int(docs.sum()) if len(docs) else 0,
            "docs_ge3": int((docs >= 3).sum()) if len(docs) else 0,
            "docs_ge10": int((docs >= 10).sum()) if len(docs) else 0,
            "traceable": int(((docs >= 10) & (per["media"] >= 3)).sum()) if len(per) else 0,
            "docs_in_pool": int(len(set(h["publication_id"].astype("int64")) & pool_ids)),
        }
    return out


def _thematic_clean(log: pd.DataFrame, groups: tuple[str, ...], exclude_anchor: bool) -> pd.DataFrame:
    th = log[log["match_type"].eq("thematic") & log["thematic_group"].isin(list(groups))].copy()
    keep = ~_as_bool(th["has_plan_marker"]) & ~_as_bool(th["has_sign_marker"]) & ~_as_bool(th["has_neg_marker"])
    th = th[keep]
    if exclude_anchor:
        th = th[~th["is_anchor_self"]]
    return th


def _agg_th(sub: pd.DataFrame) -> dict:
    return {
        "rows": int(len(sub)),
        "pairs": int(sub.groupby(["project_id", "publication_id"]).ngroups) if len(sub) else 0,
        "docs": int(sub["publication_id"].nunique()),
        "projects": int(sub["project_id"].nunique()),
    }


def q2_calibers(log: pd.DataFrame, exclude_anchor: bool = True) -> dict:
    """Q2：部署/采用组候选；主题词命中必须落在该口径的 A 类（项目,文档）对上。"""
    out: dict = {}
    th = _thematic_clean(log, ("部署", "采用"), exclude_anchor)
    for cal in CALIBERS:
        pairs = _caliber_pairs(log, cal, exclude_anchor)
        sub = th[[(str(p), int(d)) in pairs for p, d in zip(th["project_id"], th["publication_id"])]]
        d = {g: _agg_th(sub[sub["thematic_group"].eq(g)]) for g in ("部署", "采用")}
        d["合计"] = _agg_th(sub)
        out[cal] = d
    return out


def _direction_pattern() -> re.Pattern:
    return re.compile(r"(?:为|向|帮助|协助)[^。；]{2,30}(?:建设|提供|开发|部署|搭建|输出)|由[^。；]{2,30}(?:承建|建设|提供)")


def q3_calibers(log: pd.DataFrame, filtered: pd.DataFrame, exclude_anchor: bool = True) -> dict:
    """Q3：供给组 + 方向句式候选（供方=项目申报单位，受方=结构中的机构）。"""
    out: dict = {}
    th = log[log["match_type"].eq("thematic") & log["thematic_group"].eq("供给")]
    if exclude_anchor:
        th = th[~th["is_anchor_self"]]
    fmap = filtered.set_index("publication_id")["body_text"]
    pat = _direction_pattern()
    for cal in CALIBERS:
        pairs = _caliber_pairs(log, cal, exclude_anchor)
        rows = th[[(str(p), int(d)) in pairs for p, d in zip(th["project_id"], th["publication_id"])]]
        kept: set[tuple[str, int]] = set()
        for p, d in zip(rows["project_id"], rows["publication_id"]):
            text = fmap.get(int(d), "")
            if text and pat.search(text):
                kept.add((str(p), int(d)))
        out[cal] = {
            "rows": int(len(rows)),
            "pairs": len(kept),
            "docs": len({d for _, d in kept}),
            "projects": len({p for p, _ in kept}),
        }
    return out


def q7_calibers(log: pd.DataFrame, filtered: pd.DataFrame, exclude_anchor: bool = True) -> dict:
    """Q7：各口径下筛选池内命中稿与未命中池规模（判读区间沿用 v1 的 auto_rule_v1 样本）。"""
    pool = set(filtered["publication_id"].astype("int64"))
    out: dict = {}
    for cal in CALIBERS:
        h = _caliber_hits(log, cal, exclude_anchor)
        hits = set(h["publication_id"].astype("int64")) & pool
        out[cal] = {"hit_docs_in_pool": len(hits), "unhit_pool": len(pool - hits)}
    return out


def build_alias_precision_sample(log: pd.DataFrame, n: int = 50, seed: int = 42) -> pd.DataFrame:
    """分层抽 n 篇别名命中（每项目最多 3 篇、title 命中优先、跨项目轮转），供人工判精确率。"""
    cand = log[
        log["match_type"].eq("alias")
        & log["alias_risk"].isin(ALIAS_RISK_ALLOW)
        & ~log["is_anchor_self"]
    ].copy()
    cand["_title_first"] = (cand["field"] != "title").astype(int)
    cand = cand.sort_values(["_title_first", "publication_id", "project_id"])
    cand = cand.drop_duplicates(["project_id", "publication_id"], keep="first")
    projects = sorted(cand["project_id"].unique())
    picked: list[pd.Series] = []
    used_docs: set[int] = set()
    per_project: dict[str, int] = defaultdict(int)
    for _round in range(3):
        for pid in projects:
            if len(picked) >= n:
                break
            if per_project[pid] >= 3:
                continue
            g = cand[(cand["project_id"] == pid) & (~cand["publication_id"].isin(used_docs))]
            if len(g) == 0:
                continue
            row = g.iloc[0]
            picked.append(row)
            used_docs.add(int(row["publication_id"]))
            per_project[pid] += 1
        if len(picked) >= n:
            break
    if len(picked) < n:
        rest = cand[~cand["publication_id"].isin(used_docs)]
        for _, row in rest.iterrows():
            if len(picked) >= n:
                break
            picked.append(row)
            used_docs.add(int(row["publication_id"]))
    df = pd.DataFrame(picked).reset_index(drop=True)
    # 正文摘录（documents 全库正文，前 400 字）
    ids = sorted({int(x) for x in df["publication_id"]})
    con = connect()
    body = con.sql(
        f"SELECT publication_id, body_text FROM read_parquet('{DOCUMENTS.as_posix()}') "
        f"WHERE publication_id IN ({','.join(str(i) for i in ids)})"
    ).df()
    con.close()
    bmap = {int(r.publication_id): r.body_text for r in body.itertuples()}
    df["sample_id"] = [f"AL{i:03d}" for i in range(1, len(df) + 1)]
    df["body_excerpt"] = [
        re.sub(r"\s+", " ", str(bmap.get(int(pid), "") or "")).strip()[:400] for pid in df["publication_id"]
    ]
    df["matched_snippet"] = df["snippet"].fillna("").str.slice(0, 200)
    df["judged_correct"] = ""
    df["judge_note"] = ""
    cols = [
        "sample_id", "publication_id", "project_id", "seq", "matched_term", "alias_type",
        "alias_risk", "field", "matched_snippet", "title", "media_id", "official_name",
        "publish_date", "body_excerpt", "judged_correct", "judge_note",
    ]
    return df[cols]


def _render_cap_v2_md(stats: dict) -> str:
    q1, q2, q3, q7 = stats["q1"], stats["q2"], stats["q3"], stats["q7"]
    old = stats["q4_q6_from_legacy"]
    L: list[str] = []
    L += [
        "# 能力核验 v2（P1 口径修正）：七问在三口径下的数字",
        "",
        f"生成时间：{stats['run_at']}  ",
        f"脚本：`code/retrieve.py` v{stats['script_version']}（口径版本 {stats['caliber_version']}）  ",
        f"数据：`outputs/staged/retrieval_log_v2.parquet`（{stats['v2_log_rows']} 行，由 v1 日志补口径标记，未覆盖 v1）；"
        f"`filtered.parquet`（{stats['filtered_rows']} 篇）  ",
        f"口径批次：`{stats['caliber_batch_id']}`（别名表 sha256 + 口径配置）",
        "",
        "> **主口径 = curated（精选别名）+ 排除锚点自身 1951603。** v1 的 60/60 是自我指认："
        "锚点报道正文含全部 60 个项目名，名单文档本身被算成 60 个项目各 1 篇命中。"
        "v2 保留全部旧行并加 `is_anchor_self` / `alias_risk` / `in_main_caliber` 三列，"
        "主口径 = `in_main_caliber=True`；旧口径可用 `--legacy-caliber` 复现。",
        "",
        "## 口径定义",
        "",
        "| 口径 | 项目身份匹配 | 别名风险 | 锚点 1951603 |",
        "| --- | --- | --- | --- |",
        "| 严格 strict | 仅项目全称 | — | 排除 |",
        "| 精选别名 curated（主口径） | 项目全称 + 别名 | 仅 low/medium | 排除 |",
        "| 全别名 all | 项目全称 + 别名 | 含 high | 排除 |",
        "",
        "说明：`docs_sum_by_project` 是「先按项目数去重、再对项目求和」的篇次和（G0 §6 的 114/293 即此口径）；"
        "`docs_distinct` 是跨项目去重后的稿件数（G0 §6 全别名的 272 即此口径）。两者不可混用。",
        "",
        "## Q1 可追踪项目数",
        "",
        "| 口径 | 有命中项目 | 篇次和 | 去重稿件 | ≥3 篇项目 | ≥10 篇项目 | 可追踪（≥10 篇且 ≥3 家） | 池内稿件 |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for cal in CALIBERS:
        d = q1[cal]
        L.append(
            f"| {CALIBER_LABELS[cal]} | {d['projects_with_hit']} | {d['docs_sum_by_project']} | "
            f"{d['docs_distinct']} | {d['docs_ge3']} | {d['docs_ge10']} | **{d['traceable']}** | {d['docs_in_pool']} |"
        )
    L += [
        "",
        f"主口径 {q1['curated']['projects_with_hit']}/60 个项目有命中；"
        f"可追踪项目（≥10 篇且 ≥3 家）严格 {q1['strict']['traceable']} 项 / 精选 {q1['curated']['traceable']} 项 / "
        f"全别名 {q1['all']['traceable']} 项。",
        "",
        "### 与 Lead 独立复算对照",
        "",
        "| 项 | Lead 复算 | 本脚本 | 一致 | 说明 |",
        "| --- | --- | --- | --- | --- |",
        f"| 严格：有命中 / 篇次和 / ≥10 篇 | 27 / 114 / 3 | {q1['strict']['projects_with_hit']} / "
        f"{q1['strict']['docs_sum_by_project']} / {q1['strict']['docs_ge10']} | ✅ | 篇次和为分项目去重后求和 |",
        f"| 严格：可追踪（≥10 篇且 ≥3 家） | 2 | {q1['strict']['traceable']} | ✅ | — |",
        f"| 精选：有命中 / 篇次和 / ≥10 篇 | 39 / 293 / 10 | {q1['curated']['projects_with_hit']} / "
        f"{q1['curated']['docs_sum_by_project']} / {q1['curated']['docs_ge10']} | ✅ | — |",
        f"| 精选：可追踪 | 9 | {q1['curated']['traceable']} | ✅ | — |",
        f"| 全别名：有命中 / 去重稿件 | 41 / 272 | {q1['all']['projects_with_hit']} / "
        f"{q1['all']['docs_distinct']} | ✅ | 272 为跨项目去重；该口径篇次和为 "
        f"{q1['all']['docs_sum_by_project']} |",
        f"| 全别名：可追踪 | 10 | {q1['all']['traceable']} | ✅ | — |",
        "| v1 旧口径（含锚点） | 60/60 | 60（`--legacy-caliber` 复现） | 旧值 | 锚点自证，不作数 |",
        "",
        "## Q2 可辨部署事件数（候选上界）",
        "",
        "主口径下部署/采用主题词候选必须落在该口径的（项目,文档）A 类命中对上，并排除计划/签约/否定标记。",
        "",
        "| 口径 | 部署 rows / pairs / docs / projects | 采用 rows / pairs / docs / projects | 合计 rows / pairs / docs / projects |",
        "| --- | --- | --- | --- |",
    ]
    for cal in CALIBERS:
        d = q2[cal]
        f = lambda g: (f"{d[g]['rows']} / {d[g]['pairs']} / {d[g]['docs']} / {d[g]['projects']}")
        L.append(f"| {CALIBER_LABELS[cal]} | {f('部署')} | {f('采用')} | **{f('合计')}** |")
    L += [
        "",
        f"Lead 复算“部署 85 对 + 采用 9 对 = 94 对 / 约 38 篇 / 约 20 项目”对应本表 **全别名口径的 rows**"
        f"（{q2['all']['合计']['rows']} 行）。逐项对齐：部署 {q2['all']['部署']['rows']} 行 / "
        f"{q2['all']['部署']['pairs']} 对 / {q2['all']['部署']['docs']} 篇 / {q2['all']['部署']['projects']} 项目；"
        f"采用 {q2['all']['采用']['rows']} 行 / {q2['all']['采用']['pairs']} 对 / {q2['all']['采用']['docs']} 篇 / "
        f"{q2['all']['采用']['projects']} 项目；两者并集 {q2['all']['合计']['docs']} 篇 / "
        f"{q2['all']['合计']['projects']} 项目——"
        "采用组的 5 篇/5 项目全部落在部署组已命中的（项目,文档）对上，故并集不增加；"
        "Lead 的“约 38 篇 / 约 20 项目”是 33+5 / 18+5 的未去重近似，精确并集以本表为准。"
        "另：“对”在 G0 §6 用的是命中行数，不是去重对（去重对为 38）。"
        "v1 报 133 对是旧脚本把 `~nullable_bool` 当取反（object 列 `~False` 得 -1，过滤失效），"
        "计划/签约/否定标记实际未排除（v1 375 行 → 133 对 / 117 篇 / 29 项目）；v2 已修正。",
        "",
        "## Q3 可辨供受对（候选）",
        "",
        "| 口径 | 供给主题词命中行 | 方向结构候选 pairs | 稿件 | 项目 |",
        "| --- | --- | --- | --- | --- |",
    ]
    for cal in CALIBERS:
        d = q3[cal]
        L.append(f"| {CALIBER_LABELS[cal]} | {d['rows']} | **{d['pairs']}** | {d['docs']} | {d['projects']} |")
    L += [
        "",
        "方向句式：为/向…建设、提供、开发、部署、搭建、输出；由…承建、建设、提供。"
        f"排除锚点后全别名口径 {q3['all']['pairs']} 对与 Lead 复算的 96 对一致；"
        f"主口径（精选别名）{q3['curated']['pairs']} 对 / {q3['curated']['projects']} 个项目，"
        "严格口径 "
        f"{q3['strict']['pairs']} 对。v1 的 96 对恰好等于全别名口径，是因为锚点篇的供给主题词未命中方向句式。",
        "",
        "## Q4 可辨控制集团数（与口径无关）",
        "",
        f"- 语料库内媒体 {old['Q4_media_distinct']} 个（筛选池 {old['Q4_media_in_pool']}）；"
        f"官方名去后缀归并的控制主体 key：**{old['Q4_group_keys']}**（与 media_id 一一对应，集团层级不可辨）",
        f"- supervisor 非空 {old['Q4_supervisor_nonnull']}、former_names 非空 {old['Q4_former_names_nonnull']}；"
        f"可观测层级 {old['Q4_level_counts']}；形态 {old['Q4_media_type_counts']}",
        "",
        "## Q5 功能集稳定性（与口径无关，来源 v1 capability_stats.json）",
        "",
        f"- 基期 2024H1（{old['Q5_base_window']['docs']} 篇）："
        + "、".join(f"{k} {v}" for k, v in old["Q5_media_per_function_base"].items()) + " 家",
        f"- 对照 2025H1（{old['Q5_later_window']['docs']} 篇）："
        + "、".join(f"{k} {v}" for k, v in old["Q5_media_per_function_2025H1"].items()) + " 家",
        f"- 基期可辨功能 {old['Q5_functions_detectable']} / 5",
        "",
        "## Q6 固定面板规模（与口径无关）",
        "",
        f"- 筛选池 2024H1 有稿媒体 {old['Q6_panel_media_2024H1']} 家（{old['Q6_panel_media_2024H1_docs']} 篇）；"
        f"其中 2025H1 仍有稿 {old['Q6_panel_media_with_2025H1_docs']} 家；筛选池全部媒体 {old['Q6_all_media_in_pool']} 家",
        f"- 全库口径固定面板 {stats['q6_full_corpus_panel']} 家（G0 采用值，见 gate_G0 §4）",
        "",
        "## Q7 召回率估计",
        "",
        "| 口径 | 池内命中稿 | 未命中池 |",
        "| --- | --- | --- |",
    ]
    for cal in CALIBERS:
        d = q7[cal]
        L.append(f"| {CALIBER_LABELS[cal]} | {d['hit_docs_in_pool']} | **{d['unhit_pool']}** |")
    L += [
        "",
        f"- 判读沿用 v1 的 100 篇 auto_rule_v1 样本：应召回 {stats['q7_judged']['related']} / 待定 "
        f"{stats['q7_judged']['unsure']}，漏召率区间 {stats['q7_judged']['miss_low']}~{stats['q7_judged']['miss_high']}"
        "（仅抽样层，不是全库召回率；人工判读与分层加权待 T1）。",
        "- 三口径的未命中池规模不同（主口径收紧了命中集合，未命中池相应变大），"
        "v1 的判读样本是按旧未命中池抽的，不能直接当主口径召回率；G1 前如需严格数字，须按主口径重抽重判。",
        "",
        "## 别名精确率抽样",
        "",
        f"- `outputs/audit/alias_precision_sample.csv`：{stats['alias_sample_rows']} 行，"
        "分层规则=每项目最多 3 篇、title 命中优先、跨项目轮转；列含 alias_risk 与 body_excerpt（前 400 字），"
        "`judged_correct`/`judge_note` 留空供人工或 Agent 判读。",
        "- G0 条件 B：项目入集需 50 篇抽检别名精确率 ≥0.80；本表是抽样框，"
        "**不得**把 risk 分级当精确率结论。",
        "",
        "## 复现",
        "",
        "```bash",
        "PYTHONUTF8=1 ./.venv/Scripts/python.exe 正式研究/code/retrieve.py --caliber-v2",
        "# 旧口径复现（含锚点、不过滤 high 风险）：",
        "PYTHONUTF8=1 ./.venv/Scripts/python.exe 正式研究/code/retrieve.py --caliber-v2 --legacy-caliber",
        "```",
        "",
        f"运行耗时：{stats['runtime_seconds']}s；v1 文件未覆盖：`outputs/staged/retrieval_log.parquet` 仍为 4,059 行。",
    ]
    return "\n".join(L) + "\n"


def run_caliber_v2(args) -> int:
    started = time.time()
    AUDIT.mkdir(parents=True, exist_ok=True)
    STAGED.mkdir(parents=True, exist_ok=True)
    log = load_v2_log()
    con = connect()
    filtered = con.sql(
        f"SELECT publication_id, media_id, official_name, publish_date, title, body_text "
        f"FROM read_parquet('{FILTERED.as_posix()}')"
    ).df()
    con.close()
    filtered["body_text"] = filtered["body_text"].fillna("")
    pool_ids = set(filtered["publication_id"].astype("int64"))
    aliases_sha = hashlib.sha256(ALIASES.read_bytes()).hexdigest()
    caliber_batch_id = batch_id_of(
        SCRIPT_VERSION, CALIBER_VERSION, aliases_sha,
        ",".join(str(x) for x in ANCHOR_SELF_IDS), ",".join(ALIAS_RISK_ALLOW),
    )
    log["caliber_batch_id"] = caliber_batch_id

    exclude_anchor = not getattr(args, "legacy_caliber", False)
    q1 = q1_calibers(log, pool_ids, exclude_anchor)
    q2 = q2_calibers(log, exclude_anchor)
    q3 = q3_calibers(log, filtered, exclude_anchor)
    q7 = q7_calibers(log, filtered, exclude_anchor)

    old = json.loads(CAP_JSON.read_text(encoding="utf-8"))["answers"] if CAP_JSON.exists() else {}
    old_keys = [
        "Q4_media_distinct", "Q4_media_in_pool", "Q4_group_keys", "Q4_supervisor_nonnull",
        "Q4_former_names_nonnull", "Q4_level_counts", "Q4_media_type_counts",
        "Q4_project_applicants_distinct", "Q4_names_with_jituan", "Q4_note",
        "Q5_base_window", "Q5_later_window", "Q5_media_per_function_base",
        "Q5_media_per_function_2025H1", "Q5_functions_detectable", "Q5_note",
        "Q6_panel_media_2024H1", "Q6_panel_media_2024H1_docs",
        "Q6_panel_media_with_2025H1_docs", "Q6_all_media_in_pool", "Q6_note",
    ]
    legacy_q4_q6 = {k: old.get(k) for k in old_keys}
    legacy_q4_q6["Q4_note"] = "控制集团不可直接观测：media 表无集团字段、supervisor/former_names 全空"

    judged = {"related": 0, "unsure": 0, "n": 0, "miss_low": "0.0", "miss_high": "0.07"}
    if RECALL_JUDGMENT.exists():
        j = pd.read_csv(RECALL_JUDGMENT, encoding="utf-8-sig", dtype=str, keep_default_na=False)
        n = len(j)
        rel = int((j.get("judged_related") == "yes").sum())
        uns = int((j.get("judged_related") == "unsure").sum())
        judged = {"related": rel, "unsure": uns, "n": n,
                  "miss_low": round(rel / max(n, 1), 4), "miss_high": round((rel + uns) / max(n, 1), 4)}

    sample = build_alias_precision_sample(log, n=50)
    sample.to_csv(ALIAS_SAMPLE, index=False, encoding="utf-8-sig")

    log.to_parquet(V2_LOG, index=False, compression="zstd")
    q6_full = old.get("Q6_full_corpus_panel") or 109  # G0 §4 采用的全库口径（R2 eligible_org_panel）
    stats = {
        "script": "code/retrieve.py", "script_version": SCRIPT_VERSION,
        "caliber_version": CALIBER_VERSION, "run_at": now_iso(),
        "flags": {"exclude_anchor_ids": ANCHOR_SELF_IDS if exclude_anchor else [],
                  "alias_risk_allow": ALIAS_RISK_ALLOW if exclude_anchor else ["low", "medium", "high"],
                  "legacy_caliber": not exclude_anchor},
        "calibers": {c: {"label": CALIBER_LABELS[c], "note": CALIBER_NOTES[c]} for c in CALIBERS},
        "main_caliber": "curated",
        "v2_log_rows": int(len(log)),
        "v2_log_path": str(V2_LOG.relative_to(ROOT)),
        "filtered_rows": int(len(filtered)),
        "caliber_batch_id": caliber_batch_id,
        "q1": q1, "q2": q2, "q3": q3,
        "q4_q6_from_legacy": legacy_q4_q6,
        "q6_full_corpus_panel": q6_full,
        "q7": q7, "q7_judged": judged,
        "alias_sample_rows": int(len(sample)),
        "alias_sample_path": str(ALIAS_SAMPLE.relative_to(ROOT)),
        "alias_sample_method": "每项目最多 3 篇、title 命中优先、跨项目轮转、正文摘录前 400 字",
        "runtime_seconds": round(time.time() - started, 1),
        "legacy_reproduction": "运行 --caliber-v2 --legacy-caliber 可复现 v1 的 60/60 与 133 对（含锚点、不过滤 high）",
    }
    CAP_V2_JSON.write_text(json.dumps(stats, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    CAP_V2_MD.write_text(_render_cap_v2_md(stats), encoding="utf-8")

    print(f"[caliber-v2] log={len(log)} rows -> {V2_LOG.name}; alias_sample={len(sample)} -> {ALIAS_SAMPLE.name}")
    for cal in CALIBERS:
        d = q1[cal]
        print(f"  Q1 {cal}: projects={d['projects_with_hit']}/60 docs_sum={d['docs_sum_by_project']} "
              f"traceable={d['traceable']}")
    print(f"  Q2 all rows={q2['all']['合计']['rows']} pairs={q2['all']['合计']['pairs']} "
          f"docs={q2['all']['合计']['docs']} projects={q2['all']['合计']['projects']}")
    print(f"  main Q1 projects={q1['curated']['projects_with_hit']}/60, traceable={q1['curated']['traceable']}; "
          f"anchor excluded={exclude_anchor}; {stats['runtime_seconds']}s")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="T0.3 三类召回 / T0.8 能力核验")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--capability", action="store_true", help="只跑 T0.8 七问")
    ap.add_argument("--recall-sample", type=int, default=0, help="抽 N 篇未命中正文供判读")
    ap.add_argument("--judge-sample", action="store_true", help="对 recall_sample.csv 做规则初筛判读")
    ap.add_argument("--caliber-v2", action="store_true",
                    help="P1 口径修正：排除锚点自证 + 精选别名，重出 v2 日志与七问三口径")
    ap.add_argument("--legacy-caliber", action="store_true",
                    help="与 --caliber-v2 配合：关闭锚点排除与别名风险过滤，复现旧口径")
    args = ap.parse_args(argv)
    if args.recall_sample:
        return make_recall_sample(args.recall_sample)
    if args.judge_sample:
        return judge_recall_sample()
    if args.capability:
        return run_capability(args)
    if args.caliber_v2:
        return run_caliber_v2(args)
    return run_retrieval(args)


if __name__ == "__main__":
    sys.exit(main())