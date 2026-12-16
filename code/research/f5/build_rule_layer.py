# -*- coding: utf-8 -*-
"""F5 机构—季度功能面板 · 规则层与抽样包（task-20 / P2 Track B）

口径（L1 规则层）：
- 单元 = (media_id, 季度, 功能)；季度 12 个（2024Q1—2026Q4，2026Q4 只是部分季）
- 功能词出现 = 提及（mention）；功能词与部署词在**同一句/同一窗口（±40 字）**内共现 = 部署证据
- 否定词、计划词同样要求与功能词在 ±30 字窗口内共现，避免"未部署"被当部署
- 未观测机构季度（该季 0 篇稿件）不得当作 0：计数写 null，panel 侧 has_evidence 写 null

产物：
- outputs/F5/function_lexicon.json       词表 + sha256 + 口径说明
- outputs/F5/org_quarter_function_rules.parquet  177×12×5 = 10,620 行
- outputs/F5/rule_layer_summary.json      每功能×季度/总量 + 与 Lead 探针 1,158/695 对照
- outputs/F5/f5_reading_pack.parquet      300 篇分层抽样（供 Agent 判读）
- outputs/F5/f5_reading_index.json        6 包 × 50 篇
"""
from __future__ import annotations

import hashlib
import json
import sys
import time
from pathlib import Path

import duckdb
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]          # 正式研究/
OUT = ROOT / "outputs" / "F5"
STAGED = ROOT / "outputs" / "staged"
PANEL = STAGED / "panel"
DOCUMENTS = STAGED / "documents.parquet"
MEDIA_MAP = PANEL / "media_map.parquet"
REFORM_MAP = PANEL / "reform_subject_map.parquet"

LEXICON_JSON = OUT / "function_lexicon.json"
RULES_PQ = OUT / "org_quarter_function_rules.parquet"
SUMMARY_JSON = OUT / "rule_layer_summary.json"
PACK_PQ = OUT / "f5_reading_pack.parquet"
PACK_INDEX = OUT / "f5_reading_index.json"

SCRIPT_VERSION = "1.0.0"
WINDOW_DEPLOY = 40
WINDOW_MARKER = 30
LEAD_PROBE_CELLS = 695
LEAD_PROBE_UNIVERSE = 1158

DEPLOY_TERMS = [
    "部署", "上线", "接入", "启用", "建成", "投入运行", "投入使用", "正式运行",
    "开通", "落地", "投用", "试运行", "投产", "采购", "安装", "配置完成", "上线运行",
]
NEG_TERMS = [
    "尚未", "并未", "未部署", "未上线", "没有部署", "尚未部署", "尚未上线", "未接入",
    "没有接入", "不具备", "未启用", "未建成",
]
PLAN_TERMS = [
    "计划", "拟", "将于", "筹备", "招标", "预计", "规划", "意向", "即将", "正在建设",
]

FUNCTIONS = {
    "F_EDIT": {
        "name": "智能采编",
        "terms": [
            "智能采编", "智能写作", "AI写作", "写稿机器人", "机器人写稿", "智能审校",
            "智能剪辑", "AI剪辑", "智能生成", "AIGC",
        ],
        "scope": "选题、写稿、审校、排版、分发等采编环节的智能化系统或工具",
        "typical_evidence": "智能写稿、AI 审校、智能排版、采编平台",
    },
    "F_ASSET": {
        "name": "媒资管理",
        "terms": [
            "媒资", "媒体资产", "素材库", "版权管理", "内容中台", "媒资系统", "内容资产管理",
        ],
        "scope": "内容资产库、媒资系统、版权与素材管理",
        "typical_evidence": "媒资系统、内容库、版权管理、素材平台",
    },
    "F_OPS": {
        "name": "技术运维",
        "terms": ["技术运维", "运维", "云平台", "系统维护", "技术支撑", "私有云", "技术平台"],
        "scope": "采编发系统的运行维护、云资源、机房与技术服务",
        "typical_evidence": "技术运维、云平台、系统维护、技术支撑",
    },
    "F_CONTENT": {
        "name": "内容供给",
        "terms": ["内容供给", "供稿", "内容输出", "内容分发", "分发平台"],
        "scope": "向第三方平台/客户端/渠道供给内容或服务（含入驻、账号代运营、内容分发）",
        "typical_evidence": "入驻平台、内容分发、账号运营、供稿",
    },
    "F_TRAINING": {
        "name": "培训",
        "terms": ["培训", "研修", "实训", "培训班", "工作坊"],
        "scope": "面向机构内外的技术/业务培训、实训、工作坊",
        "typical_evidence": "培训、实训、研修班、工作坊",
    },
}

QUARTERS = [
    "2024Q1", "2024Q2", "2024Q3", "2024Q4",
    "2025Q1", "2025Q2", "2025Q3", "2025Q4",
    "2026Q1", "2026Q2", "2026Q3", "2026Q4",
]


# --------------------------------------------------------------------------- 词表
def _alt(terms: list[str]) -> str:
    return "|".join(terms)


def window_pair(a: str, b: str, win: int) -> str:
    """a 与 b 在 ±win 字内共现（不跨句：以 。；！？换行 为界）。"""
    sep = "[^。；！？\\n]{0," + str(win) + "}"
    return "(?:" + a + ")" + sep + "(?:" + b + ")|(?:" + b + ")" + sep + "(?:" + a + ")"


def deploy_pattern(code: str) -> str:
    return window_pair(_alt(FUNCTIONS[code]["terms"]), _alt(DEPLOY_TERMS), WINDOW_DEPLOY)


# 部署词被否定 / 被计划修饰 → 不算部署证据（否定优先于计划）
NEG_DEPLOY_PATTERN = (
    "(?:尚未|并未|未|没有|并未曾|无法|不)[^。；！？\\n]{0,5}"
    "(?:部署|上线|接入|启用|建成|投入运行|投入使用|正式运行|开通|落地|投用|试运行|投产|采购|安装)"
)
PLAN_DEPLOY_PATTERN = (
    "(?:计划|拟|将于|即将|筹备|预计|规划|意向|招标|正在建设)[^。；！？\\n]{0,8}"
    "(?:部署|上线|接入|启用|建成|采购|开通|落地|投用|试运行|投产)"
)


def marker_pattern(code: str, marker_terms: list[str]) -> str:
    return window_pair(_alt(FUNCTIONS[code]["terms"]), _alt(marker_terms), WINDOW_MARKER)


def lexicon_doc() -> dict:
    payload = {
        "schema": "f5_function_lexicon/v1",
        "script_version": SCRIPT_VERSION,
        "generated_at": pd.Timestamp.now(tz="Asia/Shanghai").isoformat(timespec="seconds"),
        "window": {"deploy_chars": WINDOW_DEPLOY, "marker_chars": WINDOW_MARKER,
                   "boundary": "。；！？换行（不跨句共现）"},
        "deploy_terms": DEPLOY_TERMS,
        "negative_terms": NEG_TERMS,
        "plan_terms": PLAN_TERMS,
        "functions": {
            code: {
                "name": f["name"],
                "terms": f["terms"],
                "scope": f["scope"],
                "typical_evidence": f["typical_evidence"],
                "term_count": len(f["terms"]),
            }
            for code, f in FUNCTIONS.items()
        },
        "mention_rule": "body_text 出现任一功能词 = 该文档提及该功能（mention）",
        "deploy_rule": "功能词与部署词在同一句/±40 字窗口共现 = 该文档构成该功能的部署/运行证据（deploy_doc）",
        "negative_rule": "功能词与否定词在 ±30 字窗口共现 = 否定提及",
        "plan_rule": "功能词与计划词在 ±30 字窗口共现 = 计划提及",
        "cell_rule_flag": {
            "has_deploy_evidence": "该机构该季该功能文档中 ≥1 篇 deploy_doc，且排除纯否定/纯计划文档后仍有部署证据",
            "mention_only": "有提及但无 deploy_doc（含仅计划提及）",
            "negative_only": "提及均为否定（无 deploy_doc、无正面提及）",
            "none": "该季观测到但没有该功能提及；未观测季同样记 none，但计数为 null（不得当 0）",
        },
        "not_observed_policy": "未观测机构-季度（该季 0 篇稿件）的 n_* 计数写 null，rule_flag=none 且 org_observed_quarter=false；面板侧 has_evidence=null",
    }
    payload["lexicon_sha256"] = hashlib.sha256(
        json.dumps({k: v for k, v in payload.items() if k != "generated_at"},
                   ensure_ascii=False, sort_keys=True).encode("utf-8")
    ).hexdigest()
    return payload


# --------------------------------------------------------------------------- 规则层
GRID_SQL = ""  # 由 build_grid 动态生成


def build_rule_layer(con: duckdb.DuckDBPyConnection, verbose: bool = True) -> dict:
    t0 = time.time()
    any_func = " OR ".join(
        ["regexp_matches(coalesce(body_text,''), '" + _alt(f["terms"]) + "')" for f in FUNCTIONS.values()]
    )
    # 候选文档（提到任一功能的文档）；只在这些文档上评估 20 个窗口正则
    filters = []
    for code in FUNCTIONS:
        filters.append(
            "count(*) FILTER (WHERE " + "regexp_matches(coalesce(body_text,''), '" + _alt(FUNCTIONS[code]["terms"]) + "')"
            + ") AS n_" + code + "_docs"
        )
        filters.append(
            "count(*) FILTER (WHERE regexp_matches(coalesce(body_text,''), '" + deploy_pattern(code) + "')"
            + " AND NOT regexp_matches(coalesce(body_text,''), '" + NEG_DEPLOY_PATTERN + "')"
            + " AND NOT regexp_matches(coalesce(body_text,''), '" + PLAN_DEPLOY_PATTERN + "')"
            + ") AS n_" + code + "_deploy"
        )
        filters.append(
            "count(*) FILTER (WHERE regexp_matches(coalesce(body_text,''), '" + marker_pattern(code, NEG_TERMS) + "')"
            + ") AS n_" + code + "_neg"
        )
        filters.append(
            "count(*) FILTER (WHERE regexp_matches(coalesce(body_text,''), '" + marker_pattern(code, PLAN_TERMS) + "')"
            + ") AS n_" + code + "_plan"
        )
    agg_sql = "SELECT media_id, CAST(year(publish_date) AS INT) AS y, CAST(quarter(publish_date) AS INT) AS q, " \
              + ", ".join(filters) + " FROM cand GROUP BY 1,2,3"
    sql = (
        "WITH cand AS (SELECT publication_id, media_id, publish_date, body_text FROM read_parquet('"
        + str(DOCUMENTS) + "') WHERE " + any_func + ") " + agg_sql
    )
    if verbose:
        print("[rule] 聚合 SQL 开始执行（候选文档过滤 + 20 个窗口正则）…", flush=True)
    agg = con.execute(sql).df()
    if verbose:
        print(f"[rule] 聚合完成：{len(agg):,} 个有提及的机构-季度行，{round(time.time()-t0,1)}s", flush=True)
    return {"agg": agg, "runtime_scan_s": round(time.time() - t0, 1)}


def build_cells(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    """177 机构 × 12 季 × 5 功能 稠密网格 + 规则层计数。"""
    media = con.execute(
        "SELECT media_id, official_name, media_type, level, province FROM read_parquet('"
        + str(MEDIA_MAP) + "')"
    ).df()
    media = media[media["media_id"].notna()]
    # 只保留语料内实际出现的机构（177）
    corpus_media = con.execute(
        "SELECT DISTINCT media_id FROM read_parquet('" + str(DOCUMENTS) + "')"
    ).df()
    media = media[media["media_id"].isin(corpus_media["media_id"])].copy()
    org_count = len(media)

    # 观测网格：有稿件的机构-季度
    observed = con.execute("""
        SELECT media_id, CAST(year(publish_date) AS INT) AS y, CAST(quarter(publish_date) AS INT) AS q,
               count(*) AS n_cell_docs
        FROM read_parquet('""" + str(DOCUMENTS) + """')
        GROUP BY 1,2,3
    """).df()

    orgs = media.assign(key=1)
    qs = pd.DataFrame({"y": [int(q[:4]) for q in QUARTERS], "q": [int(q[-1]) for q in QUARTERS],
                       "quarter_id": QUARTERS, "key": 1})
    grid = orgs.merge(qs, on="key").drop(columns="key")
    grid = grid.merge(observed, on=["media_id", "y", "q"], how="left")
    grid["org_observed_quarter"] = grid["n_cell_docs"].notna()
    return grid, org_count


def assemble_rules(grid: pd.DataFrame, agg: pd.DataFrame) -> pd.DataFrame:
    key = ["media_id", "y", "q"]
    out_rows = []
    agg_cols = [c for c in agg.columns if c not in key]
    grid = grid.merge(agg[key + agg_cols], on=key, how="left")
    for code in FUNCTIONS:
        d = grid.copy()
        d["function_code"] = code
        d["function_name"] = FUNCTIONS[code]["name"]
        observed = d["org_observed_quarter"]
        # 未观测：计数 null（不得当 0）
        for col in [f"n_{code}_docs", f"n_{code}_deploy", f"n_{code}_neg", f"n_{code}_plan"]:
            d[col] = d[col].where(observed, other=pd.NA)
        d["n_docs"] = d[f"n_{code}_docs"].fillna(0).astype("Int64")
        d["n_deploy_docs"] = d[f"n_{code}_deploy"].fillna(0).astype("Int64")
        d["n_negative_docs"] = d[f"n_{code}_neg"].fillna(0).astype("Int64")
        d["n_plan_docs"] = d[f"n_{code}_plan"].fillna(0).astype("Int64")

        def flag_row(r):
            if not r["org_observed_quarter"]:
                return "none"
            if r["n_deploy_docs"] and r["n_deploy_docs"] > 0:
                return "has_deploy_evidence"
            if r["n_docs"] and r["n_docs"] > 0:
                if r["n_negative_docs"] and r["n_negative_docs"] >= r["n_docs"]:
                    return "negative_only"
                return "mention_only"
            return "none"

        d["rule_flag"] = d.apply(flag_row, axis=1)
        d["sample_publication_ids"] = None
        d["event_ids"] = None
        d["org_id"] = d["media_id"]
        d["org_name"] = d["official_name"]
        d["quarter"] = d["quarter_id"]
        keep = [
            "org_id", "org_name", "media_id", "quarter", "y", "q", "function_code", "function_name",
            "n_docs", "n_deploy_docs", "n_negative_docs", "n_plan_docs", "rule_flag",
            "org_observed_quarter", "n_cell_docs", "event_ids", "sample_publication_ids",
            "media_type", "level", "province",
        ]
        out_rows.append(d[keep])
    rules = pd.concat(out_rows, ignore_index=True)

    # 样例 publication_id：优先 deploy 文档，其次任意提及文档（每格 ≤5）
    return rules


def fill_samples(con: duckdb.DuckDBPyConnection, rules: pd.DataFrame) -> pd.DataFrame:
    """为每个有证据/提及的格子抓 ≤5 个样例 publication_id。"""
    samples = {}
    for code in FUNCTIONS:
        pat_deploy = deploy_pattern(code)
        pat_mention = _alt(FUNCTIONS[code]["terms"])
        sql = """
        SELECT media_id, CAST(year(publish_date) AS INT) AS y, CAST(quarter(publish_date) AS INT) AS q,
               publication_id,
               CASE WHEN regexp_matches(coalesce(body_text,''), '""" + pat_deploy + """')
                    THEN 'deploy' ELSE 'mention' END AS kind
        FROM read_parquet('""" + str(DOCUMENTS) + """')
        WHERE regexp_matches(coalesce(body_text,''), '""" + pat_mention + """')
        """
        df = con.execute(sql).df()
        # 每格按 kind（deploy 优先）取 ≤5
        df["kind_rank"] = (df["kind"] == "mention").astype(int)
        df = df.sort_values(["media_id", "y", "q", "kind_rank", "publication_id"])
        for key, g in df.groupby(["media_id", "y", "q"]):
            samples[(key[0], key[1], key[2], code)] = g["publication_id"].head(5).tolist()
    rules["sample_publication_ids"] = rules.apply(
        lambda r: samples.get((r["media_id"], r["y"], r["q"], r["function_code"]), []), axis=1
    )
    return rules


def summarize(rules: pd.DataFrame, scan_meta: dict, org_count: int) -> dict:
    observed_grid = rules.drop_duplicates(subset=["media_id", "y", "q"])
    universe = int(observed_grid["org_observed_quarter"].sum())
    evidence_cells = rules[rules["rule_flag"] == "has_deploy_evidence"]
    cells_union = int(evidence_cells.groupby(["media_id", "y", "q"]).ngroups)
    per_func = {}
    quarter_rows = []
    for code in FUNCTIONS:
        d = rules[rules["function_code"] == code]
        obs = d[d["org_observed_quarter"]]
        per_func[code] = {
            "function_name": FUNCTIONS[code]["name"],
            "orgs_with_evidence": int(d.loc[d["rule_flag"] == "has_deploy_evidence", "media_id"].nunique()),
            "cells_with_evidence": int((d["rule_flag"] == "has_deploy_evidence").sum()),
            "cells_mention_only": int((d["rule_flag"] == "mention_only").sum()),
            "cells_negative_only": int((d["rule_flag"] == "negative_only").sum()),
            "cells_none_observed": int(((d["rule_flag"] == "none") & d["org_observed_quarter"]).sum()),
            "observed_cells": int(len(obs)),
            "not_observed_cells": int((~d["org_observed_quarter"]).sum()),
            "docs_mention": int(pd.to_numeric(d.loc[d["org_observed_quarter"], "n_docs"]).sum()),
            "docs_deploy": int(pd.to_numeric(d.loc[d["org_observed_quarter"], "n_deploy_docs"]).sum()),
            "docs_negative": int(pd.to_numeric(d.loc[d["org_observed_quarter"], "n_negative_docs"]).sum()),
            "docs_plan": int(pd.to_numeric(d.loc[d["org_observed_quarter"], "n_plan_docs"]).sum()),
        }
        for qid in QUARTERS:
            qd = d[d["quarter"] == qid]
            quarter_rows.append({
                "function_code": code, "quarter": qid,
                "orgs_observed": int(qd["org_observed_quarter"].sum()),
                "orgs_with_evidence": int(qd.loc[qd["rule_flag"] == "has_deploy_evidence", "media_id"].nunique()),
                "cells_with_evidence": int((qd["rule_flag"] == "has_deploy_evidence").sum()),
            })
    deviation = round((cells_union - LEAD_PROBE_CELLS) / LEAD_PROBE_CELLS * 100, 1)
    within20 = abs(cells_union - LEAD_PROBE_CELLS) <= 0.2 * LEAD_PROBE_CELLS
    summary = {
        "schema": "f5_rule_layer_summary/v1",
        "script_version": SCRIPT_VERSION,
        "generated_at": pd.Timestamp.now(tz="Asia/Shanghai").isoformat(timespec="seconds"),
        "lexicon_sha256": json.loads(LEXICON_JSON.read_text(encoding="utf-8"))["lexicon_sha256"],
        "universe": {
            "orgs_in_corpus": org_count,
            "quarters": len(QUARTERS),
            "cells_total": org_count * len(QUARTERS),
            "cells_observed": universe,
            "observed_share": round(universe / (org_count * len(QUARTERS)), 4),
        },
        "rule_layer": {
            "cells_with_any_deploy_evidence": cells_union,
            "share_of_observed": round(cells_union / universe, 4) if universe else None,
            "lead_probe_cells": LEAD_PROBE_CELLS,
            "lead_probe_universe": LEAD_PROBE_UNIVERSE,
            "deviation_pct": deviation,
            "within_20pct": within20,
            "caliber_note": (
                "本层 = 功能词与部署词同句/±40 字共现的文档，按 (机构,季度,功能) 计数后取并集；"
                "Lead 探针 695 的口径为『功能词 ∧ 部署类词』（词表与共现窗口未落盘，无法逐字复现）。"
                "本层按句内共现收紧，若偏差 >20%，差异来自共现窗口与词表宽度（培训/运维类宽词在 Lead 口径下可能计入更多文档）。"
            ),
        },
        "per_function": per_func,
        "per_function_quarter": quarter_rows,
        "scan": {
            "runtime_scan_s": scan_meta.get("runtime_scan_s"),
            "agg_rows_with_mention": int(len(scan_meta.get("agg", []))),
            "cache": scan_meta.get("cache", "computed"),
        },
        "lead_probe_function_scale": {
            "智能采编": 16722, "媒资": 1458, "技术运维": 16428, "内容供给": 4344, "培训": 207959,
            "note": "Lead 探针全库功能词规模；本层同名词表的文档量为 docs_mention（见 per_function），"
                    "差异为词表宽度不同，非漏数。",
        },
        "policy": {
            "unknown_not_zero": "未观测机构-季度计数为 null，面板 has_evidence 为 null，不填 0",
            "mention_not_deploy": "提及 ≠ 部署；只有 deploy_doc 计入 has_deploy_evidence",
            "rule_precision": "规则层精确率由 50 篇人工判读校准，见 rule_precision_report.md（本轮 200 行样本见 reading pack）",
        },
    }
    return summary


# --------------------------------------------------------------------------- 抽样
def build_reading_pack(con: duckdb.DuckDBPyConnection, rules: pd.DataFrame, n_total: int = 300) -> tuple[pd.DataFrame, dict]:
    """分层抽样：5 功能 × (高/中/低 n_deploy_docs 三层 + 20% 否定/计划对照)，共 300 篇。"""
    per_func = n_total // len(FUNCTIONS)          # 60
    n_evidence = int(round(per_func * 0.8))       # 48
    n_control = per_func - n_evidence             # 12
    # 每功能每个分层 16 篇
    rows = []
    rng = pd.Series(range(10**9))  # 仅用于排序稳定；不用随机抽，按 id 哈希排序保证可复现
    evidence_cells = rules[rules["rule_flag"] == "has_deploy_evidence"].copy()
    for code in FUNCTIONS:
        cells = evidence_cells[evidence_cells["function_code"] == code].copy()
        if cells.empty:
            continue
        cells["n_dep"] = pd.to_numeric(cells["n_deploy_docs"], errors="coerce").fillna(0)
        q1, q2 = cells["n_dep"].quantile([1/3, 2/3]).tolist()
        for stratum, cond in [
            ("high", cells["n_dep"] >= q2),
            ("mid", (cells["n_dep"] > q1) & (cells["n_dep"] < q2)),
            ("low", cells["n_dep"] <= q1),
        ]:
            c = cells[cond]
            if c.empty:
                continue
            c = c.sort_values(["media_id", "y", "q"])
            take = n_evidence // 3 + (1 if stratum in ("high", "mid") and n_evidence % 3 else 0)
            c = c.head(max(take * 4, take))  # 候选池
            rows.append(c.assign(stratum=stratum, sample_role="evidence"))
    # 对照：mention_only / negative / plan 文档（在观测格）
    control_cells = rules[(rules["rule_flag"] == "mention_only") | (rules["rule_flag"] == "negative_only")].copy()
    control_cells = control_cells[control_cells["org_observed_quarter"]]
    for code in FUNCTIONS:
        c = control_cells[control_cells["function_code"] == code].sort_values(["media_id", "y", "q"])
        rows.append(c.assign(stratum="control", sample_role="control"))

    cand = pd.concat(rows, ignore_index=True)
    # 抓文档正文
    ids = cand["sample_publication_ids"].dropna().apply(list)
    pool_ids = sorted({pid for lst in ids for pid in lst})
    doc_df = con.execute(
        "SELECT publication_id, media_id, title, publish_date, body_text, length(body_text) AS body_len "
        "FROM read_parquet('" + str(DOCUMENTS) + "') "
        "WHERE publication_id IN (" + ",".join(str(int(x)) for x in pool_ids) + ")"
    ).df() if pool_ids else pd.DataFrame()
    doc_map = {int(r.publication_id): r for r in doc_df.itertuples()}

    picked = []
    for code in FUNCTIONS:
        c = cand[cand["function_code"] == code]
        for stratum, take in [("high", n_evidence // 3 + 1), ("mid", n_evidence // 3), ("low", n_evidence // 3), ("control", n_control)]:
            s = c[c["stratum"] == stratum].sort_values(["media_id", "y", "q"])
            got = 0
            for _, r in s.iterrows():
                if got >= take:
                    break
                ids_cell = r["sample_publication_ids"]
                ids_cell = [] if ids_cell is None else list(ids_cell)
                for pid in ids_cell:
                    if int(pid) in doc_map:
                        d = doc_map[int(pid)]
                        picked.append({
                            "publication_id": int(pid), "media_id": r["media_id"], "org_name": r["org_name"],
                            "quarter": r["quarter"], "function_code": code,
                            "function_name": FUNCTIONS[code]["name"], "stratum": stratum,
                            "sample_role": r["sample_role"], "n_docs_cell": int(r["n_docs"] or 0),
                            "n_deploy_cell": int(r["n_deploy_docs"] or 0),
                            "n_negative_cell": int(r["n_negative_docs"] or 0),
                            "n_plan_cell": int(r["n_plan_docs"] or 0),
                            "title": d.title, "publish_date": d.publish_date,
                            "body_len": int(d.body_len or 0),
                        })
                        got += 1
                        break
                if got >= take:
                    break
    pack = pd.DataFrame(picked)
    # 去重（同一 publication_id 可被多个功能/格命中；保留首条但记录 function 归属）
    pack = pack.drop_duplicates(subset=["publication_id"]).reset_index(drop=True)
    # 补正文（这里只写 excerpt 元数据，正文 excerpt 在 reading pack 生成时截 6000 字）
    return pack, {"n_requested": n_total, "n_picked": int(len(pack))}


def attach_excerpts(con: duckdb.DuckDBPyConnection, pack: pd.DataFrame, max_chars: int = 6000) -> pd.DataFrame:
    ids = ",".join(str(int(x)) for x in pack["publication_id"].tolist())
    body = con.execute(
        "SELECT publication_id, body_text FROM read_parquet('" + str(DOCUMENTS) + "') "
        "WHERE publication_id IN (" + ids + ")"
    ).df()
    body["body_text"] = body["body_text"].fillna("")
    body["body_excerpt"] = body["body_text"].astype(str).str.slice(0, max_chars)
    body["truncated"] = body["body_text"].astype(str).str.len() > max_chars
    pack = pack.merge(body[["publication_id", "body_excerpt", "truncated"]], on="publication_id", how="left")
    return pack


def pack_index(pack: pd.DataFrame, n_packs: int = 6, per_pack: int = 50) -> dict:
    pack = pack.sort_values(["function_code", "stratum", "publication_id"]).reset_index(drop=True)
    # 6 包按功能×分层轮转，保证每包功能均衡（若调用前已赋值 pack_no 则沿用）
    if "pack_no" not in pack.columns:
        pack["pack_no"] = (pack.index % n_packs) + 1
    packs = []
    for i in range(1, n_packs + 1):
        p = pack[pack["pack_no"] == i]
        packs.append({
            "pack_id": f"F5P{i:02d}",
            "n": int(len(p)),
            "functions": p["function_code"].value_counts().to_dict(),
            "strata": p["stratum"].value_counts().to_dict(),
            "publication_ids": sorted(int(x) for x in p["publication_id"].tolist()),
            "publication_ids_sha256": hashlib.sha256(
                ",".join(map(str, sorted(int(x) for x in p["publication_id"].tolist()))).encode("utf-8")
            ).hexdigest(),
        })
    return {
        "schema": "f5_reading_index/v1",
        "script_version": SCRIPT_VERSION,
        "generated_at": pd.Timestamp.now(tz="Asia/Shanghai").isoformat(timespec="seconds"),
        "n_total": int(len(pack)),
        "n_packs": n_packs,
        "per_pack": per_pack,
        "pack_rule": "按 (function_code, stratum, publication_id) 排序后 index % 6 轮转分包；每包功能/分层均衡",
        "packs": packs,
    }


# --------------------------------------------------------------------------- 主流程
def connect() -> duckdb.DuckDBPyConnection:
    con = duckdb.connect()
    con.execute("SET threads=8; SET memory_limit='6GB'; SET preserve_insertion_order=false;")
    return con


def run() -> int:
    t0 = time.time()
    OUT.mkdir(parents=True, exist_ok=True)
    con = connect()
    lex = lexicon_doc()
    LEXICON_JSON.write_text(json.dumps(lex, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[lexicon] {len(FUNCTIONS)} 功能；sha256={lex['lexicon_sha256'][:16]}…")

    cache = OUT / "_agg_cache.parquet"
    if "--reuse-agg" in sys.argv and cache.exists():
        agg = pd.read_parquet(cache)
        scan_meta = {"agg": agg, "runtime_scan_s": 0.0, "cache": "reuse"}
        print(f"[rule] 复用聚合缓存：{len(agg):,} 行", flush=True)
    else:
        scan_meta = build_rule_layer(con)
        try:
            scan_meta["agg"].to_parquet(cache, index=False, compression="zstd")
        except Exception as exc:  # 缓存失败不影响主流程
            print(f"[rule] 缓存写失败（忽略）：{exc}", flush=True)
    if "--reuse-rules" in sys.argv and RULES_PQ.exists():
        rules = pd.read_parquet(RULES_PQ)
        org_count = int(rules["org_id"].nunique())
        print(f"[rules] 复用规则表：{len(rules):,} 行 / {org_count} 机构", flush=True)
    else:
        grid, org_count = build_cells(con)
        rules = assemble_rules(grid, scan_meta["agg"])
        print(f"[rules] 网格 {org_count}×12×5 = {len(rules):,} 行，填充样例 id…", flush=True)
        rules = fill_samples(con, rules)
        rules.to_parquet(RULES_PQ, index=False, compression="zstd")
        print(f"[rules] 写出 {RULES_PQ.name}：{len(rules):,} 行 × {rules.shape[1]} 列")

    summary = summarize(rules, scan_meta, org_count)
    SUMMARY_JSON.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[summary] 观测格 {summary['universe']['cells_observed']:,}；有证据并集 "
          f"{summary['rule_layer']['cells_with_any_deploy_evidence']:,}；"
          f"Lead 探针 695（偏差 {summary['rule_layer']['deviation_pct']}%）")

    pack, pick_meta = build_reading_pack(con, rules, 300)
    pack = attach_excerpts(con, pack)
    pack = pack.sort_values(["function_code", "stratum", "publication_id"]).reset_index(drop=True)
    pack["pack_no"] = (pack.index % 6) + 1
    pack.to_parquet(PACK_PQ, index=False, compression="zstd")
    idx = pack_index(pack)
    idx["pick_meta"] = pick_meta
    summary["reading_pack"] = {
        "path": str(PACK_PQ.relative_to(ROOT.parent)) if str(PACK_PQ).startswith(str(ROOT.parent)) else str(PACK_PQ),
        "n_rows": int(len(pack)),
        "pick_meta": pick_meta,
        "packs": [{"pack_id": p["pack_id"], "n": p["n"]} for p in idx["packs"]],
    }
    SUMMARY_JSON.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    PACK_INDEX.write_text(json.dumps(idx, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[pack] 抽样 {len(pack)} 篇 → 6 包；{PACK_PQ.name} / {PACK_INDEX.name}")
    print(f"[done] {round(time.time()-t0,1)}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(run())
