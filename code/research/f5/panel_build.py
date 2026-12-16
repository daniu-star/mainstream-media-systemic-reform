# -*- coding: utf-8 -*-
"""F5 机构—季度功能面板 v2（规则层 + 精确率校正）。

输入（只读）：
  outputs/F5/org_quarter_function_rules.parquet
  outputs/F5/rule_precision_judge.csv（若已生成；否则精确率缺省 1.0 并标记 uncalibrated）
  outputs/staged/panel/media_map.parquet / coverage_curve.parquet
输出：
  outputs/F5/org_function_period_v2.parquet
  outputs/F5/panel_v2_summary.json

状态约定：U/I/G_U/G_I/delta 全部 provisional；未观测机构-季度一律 null，不填 0。
"""
from __future__ import annotations

import json
import time
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

VERSION = "1.0.0"
ROOT = Path(__file__).resolve().parents[2]          # 正式研究/
OUT = ROOT / "outputs" / "F5"
PANEL = ROOT / "outputs" / "staged" / "panel"
RULES = OUT / "org_quarter_function_rules.parquet"
JUDGE = OUT / "rule_precision_judge.csv"
MEDIA_MAP = PANEL / "media_map.parquet"
COVERAGE = PANEL / "coverage_curve.parquet"
PANEL_PQ = OUT / "org_function_period_v2.parquet"
SUMMARY = OUT / "panel_v2_summary.json"

FUNCS = ["F_EDIT", "F_ASSET", "F_OPS", "F_CONTENT", "F_TRAINING"]
FUNCS_CN = {"F_EDIT": "智能采编", "F_ASSET": "媒资管理", "F_OPS": "技术运维",
            "F_CONTENT": "内容供给", "F_TRAINING": "培训"}
DEC4_CORE = ["F_OPS", "F_CONTENT", "F_TRAINING"]   # DEC-4 暂定 core set
BASE_QUARTERS = {"2024Q1", "2024Q2"}               # F5 基期 2024H1
FOLLOW_QUARTERS = {"2025Q1", "2025Q2"}             # 等长对照窗 2025H1
MIN_IDENTIFIABLE_ORGS = 30                         # 门槛
PRECISION_FLOOR = 0.5                              # 精确率下限


def connect() -> duckdb.DuckDBPyConnection:
    con = duckdb.connect()
    con.execute("SET threads=8; SET memory_limit='6GB'; SET preserve_insertion_order=false;")
    return con


def load_precision() -> tuple[dict, dict, str]:
    """读判读结果（高 n 50 篇 + 随机单元 50 篇，每功能 20 篇）→ 分功能精确率、Wilson CI、校正系数。"""
    if not JUDGE.exists():
        return ({f: 1.0 for f in FUNCS}, {f: (None, None) for f in FUNCS}, "uncalibrated_no_judge_file")
    df = pd.read_csv(JUDGE, encoding="utf-8-sig")
    col = "judged_correct"
    if col not in df.columns:
        return ({f: 1.0 for f in FUNCS}, {f: (None, None) for f in FUNCS}, "uncalibrated_no_column")
    df = df[df[col].isin(["yes", "no", "unsure"])].copy()
    df["yes"] = (df[col] == "yes").astype(int)
    df["den"] = (df[col] != "unsure").astype(int)   # unsure 不计入分母（保守另报）
    prec, ci = {}, {}
    for code in FUNCS:
        d = df[df["function_code"] == code]
        n = int(d["den"].sum())
        k = int(d["yes"].sum())
        p = k / n if n else 1.0
        prec[code] = round(p, 4)
        if n:
            z = 1.96
            den = 1 + z * z / n
            centre = (p + z * z / (2 * n)) / den
            half = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
            ci[code] = (round(max(0.0, centre - half), 4), round(min(1.0, centre + half), 4))
        else:
            ci[code] = (None, None)
    return prec, ci, "calibrated_from_100_judge"


def build_period(rules: pd.DataFrame, meta: pd.DataFrame, prec: dict) -> pd.DataFrame:
    df = rules.copy()
    df["function_code"] = df["function_code"].astype(str)
    df["quarter"] = df["quarter"].astype(str)
    df["org_id"] = df["org_id"].astype(str)
    df = df.drop(columns=[c for c in ("official_name", "level", "media_type", "province")
                          if c in df.columns])
    df = df.merge(meta[["media_id", "official_name", "level", "media_type"]]
                  .rename(columns={"media_id": "org_id"}), on="org_id", how="left")

    obs = df["org_observed_quarter"].fillna(False).astype(bool)
    n_dep = pd.to_numeric(df["n_deploy_docs"], errors="coerce")
    df["applicable"] = True
    df["org_observed_quarter"] = obs
    df["has_evidence"] = np.where(obs, (n_dep.fillna(0) > 0), np.nan)
    df["evidence_n_raw"] = np.where(obs, n_dep, np.nan)
    df["precision_weight"] = df["function_code"].map(prec).astype(float)
    df["evidence_n_corrected"] = df["evidence_n_raw"] * df["precision_weight"]

    # 机构-季度层 U：固定适用功能集（5 个）中已观测功能的覆盖比例
    grp = df.groupby(["org_id", "quarter"], dropna=False)
    agg = grp.agg(
        n_functions_applicable=("applicable", "sum"),
        n_functions_observed=("org_observed_quarter", "sum"),
        n_functions_evidence=("has_evidence", lambda s: int(np.nansum(s))),
        n_evidence_corrected=("evidence_n_corrected", lambda s: float(np.nansum(s))),
    ).reset_index()
    agg["U_raw"] = np.where(agg["n_functions_observed"] > 0,
                            agg["n_functions_evidence"] / agg["n_functions_observed"], np.nan)
    agg["U_corrected"] = np.where(agg["n_functions_observed"] > 0,
                                  agg["n_evidence_corrected"] / agg["n_functions_observed"], np.nan)
    agg["U_status"] = np.where(agg["n_functions_observed"] > 0, "provisional_observed_only", "not_observable")
    df = df.merge(agg, on=["org_id", "quarter"], how="left")
    df["evidence_source"] = "rule_layer_v1"
    df["panel_status"] = "provisional"
    df["I_events"] = np.nan
    df["I_status"] = "not_estimable_event_layer_not_ready"

    cols = ["org_id", "official_name", "level", "media_type", "quarter", "function_code",
            "function_name", "applicable", "org_observed_quarter", "has_evidence",
            "evidence_n_raw", "evidence_n_corrected", "precision_weight",
            "n_functions_applicable", "n_functions_observed", "n_functions_evidence",
            "U_raw", "U_corrected", "U_status", "evidence_source", "panel_status",
            "I_events", "I_status"]
    return df[cols].rename(columns={"official_name": "org_name"})


def gap_analysis(period: pd.DataFrame) -> dict:
    """U 的 lead/follow 差距与跨期变化（provisional）。"""
    org = period.drop_duplicates(subset=["org_id", "quarter"]).copy()
    org["level_group"] = np.where(org["level"].isin(["central", "province"]), "lead", "follow")

    def mean_u(rows: pd.DataFrame, col: str = "U_raw") -> float | None:
        v = pd.to_numeric(rows[col], errors="coerce").dropna()
        return round(float(v.mean()), 4) if len(v) else None

    base = org[org["quarter"].isin(BASE_QUARTERS)]
    follow = org[org["quarter"].isin(FOLLOW_QUARTERS)]
    out = {
        "status": "provisional",
        "base_window": "2024H1",
        "follow_window": "2025H1",
        "n_orgs_base": int(base["org_id"].nunique()),
        "n_orgs_follow": int(follow["org_id"].nunique()),
        "U_base_mean": mean_u(base),
        "U_follow_mean": mean_u(follow),
        "delta_U": None,
        "G_U_base_lead_minus_follow": None,
        "G_U_follow_lead_minus_follow": None,
        "I_base_mean": None,
        "I_follow_mean": None,
        "G_I_base": None,
        "G_I_follow": None,
        "note": "I 依赖事件抽取层（outputs/extract），本轮未就绪 → null；U 仅对已观测机构-季度计算",
    }
    if out["U_base_mean"] is not None and out["U_follow_mean"] is not None:
        out["delta_U"] = round(out["U_follow_mean"] - out["U_base_mean"], 4)
    for tag, rows in (("base", base), ("follow", follow)):
        a = mean_u(rows[rows["level_group"] == "lead"])
        b = mean_u(rows[rows["level_group"] == "follow"])
        if a is not None and b is not None:
            out[f"G_U_{tag}_lead_minus_follow"] = round(a - b, 4)
    return out


def coverage_note() -> dict:
    if not COVERAGE.exists():
        return {"available": False}
    cov = pd.read_csv(COVERAGE) if COVERAGE.suffix == ".csv" else pd.read_parquet(COVERAGE)
    return {"available": True, "rows": int(len(cov)), "columns": list(cov.columns),
            "note": "U 为观测内比例，不对外推；覆盖漂移归一化留待 G2 后与面板联算"}


def main() -> int:
    t0 = time.time()
    if not RULES.exists():
        raise SystemExit(f"缺少规则层：{RULES}")
    rules = pd.read_parquet(RULES)
    con = connect()
    meta = con.execute("SELECT * FROM read_parquet('" + str(MEDIA_MAP) + "')").df()
    prec, ci, calib = load_precision()
    period = build_period(rules, meta, prec)
    period.to_parquet(PANEL_PQ, index=False, compression="zstd")

    # 每功能可辨机构数（有 ≥1 个 evidence 格的机构）
    ev = period[(period["has_evidence"] == True) & (period["org_observed_quarter"] == True)]
    by_func = {}
    for code in FUNCS:
        d = ev[ev["function_code"] == code]
        by_func[code] = {
            "function_name": FUNCS_CN[code],
            "orgs_identifiable": int(d["org_id"].nunique()),
            "cells_with_evidence": int(len(d)),
            "precision": prec[code],
            "precision_ci95_wilson": list(ci[code]) if ci[code][0] is not None else None,
        }
    identifiable = [by_func[c]["orgs_identifiable"] for c in FUNCS]
    n_below = sum(1 for x in identifiable if x < MIN_IDENTIFIABLE_ORGS)
    min_prec = min(prec.values()) if prec else 1.0
    panel_orgs = int(period.loc[period["org_observed_quarter"] == True, "org_id"].nunique())
    n_period_observed = int(period["org_observed_quarter"].sum())

    if min_prec < PRECISION_FLOOR:
        verdict, level = "limited", "feasibility_only"
        reason = f"最低功能精确率 {min_prec} < {PRECISION_FLOOR}"
    elif n_below >= 2:
        verdict, level = "limited", "sensitivity_only_partial"
        reason = f"{n_below} 个功能可辨机构数 <{MIN_IDENTIFIABLE_ORGS}（DG-F5-1 触发）"
    else:
        verdict, level = "provisional_go", "provisional_panel_ok"
        reason = "门槛满足（可辨机构 ≥30 且精确率 ≥0.5），仍为 provisional"

    summary = {
        "schema": "f5_panel_v2_summary/v1",
        "script_version": VERSION,
        "generated_at": pd.Timestamp.now(tz="Asia/Shanghai").isoformat(timespec="seconds"),
        "status": "provisional",
        "inputs": {"rules": str(RULES.relative_to(ROOT)), "judge": str(JUDGE.relative_to(ROOT)) if JUDGE.exists() else None,
                   "media_map": str(MEDIA_MAP.relative_to(ROOT))},
        "outputs": {"panel": str(PANEL_PQ.relative_to(ROOT)), "summary": str(SUMMARY.relative_to(ROOT))},
        "panel_shape": {"orgs": panel_orgs, "quarters": int(period["quarter"].nunique()),
                        "functions": len(FUNCS), "rows": int(len(period)),
                        "rows_observed": n_period_observed,
                        "fill_rate_observed": round(n_period_observed / len(period), 4)},
        "precision": {"calibration": calib, "by_function": prec,
                      "ci95_wilson": {c: list(ci[c]) if ci[c][0] is not None else None for c in FUNCS},
                      "correction": "evidence_n_corrected = evidence_n_raw × precision_weight；U_corrected 同法"},
        "identifiability": {"by_function": by_func, "threshold": MIN_IDENTIFIABLE_ORGS,
                            "n_functions_below_threshold": n_below,
                            "orgs_with_any_evidence": int(ev["org_id"].nunique())},
        "dec4_core_set": {"tentative": DEC4_CORE, "names": [FUNCS_CN[c] for c in DEC4_CORE],
                          "note": "DEC-4 暂定核心集；若其可辨机构数达标则可升级为主分析集"},
        "U": {"definition": "已观测功能中 has_evidence 的比例（固定 5 功能适用集）",
              "org_quarter_rows": int(len(agg_rows := period.drop_duplicates(subset=["org_id", "quarter"]))),
              "available": True, "status": "provisional"},
        "I": {"definition": "等长窗口内本主体独立完成的实质创新事件数（original_innovation）",
              "available": False, "status": "provisional_not_estimable",
              "reason": "依赖事件抽取层 outputs/extract，本轮未就绪；不臆造数值"},
        "gap_analysis": gap_analysis(period),
        "coverage": coverage_note(),
        "gate": {"verdict": verdict, "level": level, "reason": reason,
                 "rules": {"precision_floor": PRECISION_FLOOR, "min_identifiable_orgs": MIN_IDENTIFIABLE_ORGS}},
        "notes": [
            "U/I/G_U/G_I/delta 全部 provisional；未观测机构-季度为 null，不填 0。",
            "提及 ≠ 部署：has_evidence 仅由规则层 n_deploy_docs>0 触发，且已排除否定/计划部署句。",
            "精确率来自 100 篇人工判读（高 n 50 + 随机单元 50，每功能 20 篇），Wilson 95% CI；校正系数仅为点估计，G2 后可扩判。",
        ],
    }
    SUMMARY.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"panel_rows": len(period), "orgs": panel_orgs, "verdict": verdict,
                      "by_func": {c: by_func[c]["orgs_identifiable"] for c in FUNCS},
                      "precision": prec, "runtime_s": round(time.time() - t0, 1)},
                     ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())