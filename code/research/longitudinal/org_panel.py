"""org_panel.py — 组织面板与两张映射表（T0.5 / P0-B）。

严格分开两张映射表（analysis_plan v1 data_contract.org_units）：
- media_map.parquet          刊发机构 media_id 一侧（F1—F4 的观测主体）
- reform_subject_map.parquet 改革主体 reform_subject_id 一侧（F5 的观测主体），
                            与 media_id 的关联只作 link_status，绝不合并成同一主键。

产出：
- outputs/staged/panel/media_map.parquet
- outputs/staged/panel/reform_subject_map.parquet
- outputs/staged/panel/eligible_org_panel.parquet     2024H1 有稿机构固定主面板（F5 main）
- outputs/staged/panel/org_function_period.parquet    reform_subject × 固定 5 功能 × 季度
- outputs/staged/panel/project_clock.parquet          项目认可日/部署日两套时钟

口径纪律：
- 覆盖漂移（D5）：主面板固定为 2024H1 有稿机构，后期新增机构不得进入主面板（只入敏感性标记）；
- unknown ≠ 0：库外机构 n_docs=null；尚无抽取证据的功能/创新一律 null，不填 0/False；
- 锚点日期一律来自 projects registry（认可日=名单发布日），缺失记 null，不用运行日兜底；
- 功能集从 config/analysis_plan.yaml 读取并记录 function_set_source，不硬编码。
"""
from __future__ import annotations

import datetime as _dt
import hashlib
import json
import os
import re
import sys
from pathlib import Path

import duckdb
import pandas as pd

from .calendar import (
    CALENDAR_VERSION, MONTHS, PANEL_DIR, PROJECT_ROOT, QUARTERS_FULL,
    RESEARCH_ROOT, WINDOW_END, WINDOW_START, quarter_of,
)
from .cohort_windows import project_clock_table, followup, DAY_BINS

DOCUMENTS = RESEARCH_ROOT / "outputs" / "staged" / "documents.parquet"
PROJECTS = RESEARCH_ROOT / "outputs" / "staged" / "projects.parquet"
ALIASES = RESEARCH_ROOT / "outputs" / "staged" / "aliases.parquet"
MEDIA_CSV = PROJECT_ROOT / "data" / "delivery" / "20261123_0345" / "media.csv"
PLAN = RESEARCH_ROOT / "config" / "analysis_plan.yaml"
PLAN_V0 = RESEARCH_ROOT / "config" / "analysis_plan_v0.yaml"

ALL_QUARTERS = [f"{y}Q{q}" for y in (2024, 2025, 2026) for q in (1, 2, 3, 4)]  # 12 季
PARTIAL_QUARTER = "2026Q4"
BASE_H1 = ("2024-01", "2024-06")          # F5 主面板基期：2024H1 有稿
BASE_FULL = ("2024-01", "2024-12")        # 敏感性：2024 全年有稿


def _now() -> str:
    return _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _connect() -> duckdb.DuckDBPyConnection:
    con = duckdb.connect()
    con.execute("SET threads=8")
    con.execute("SET memory_limit='6GB'")
    return con


# --------------------------------------------------------------------------- #
# 配置：固定 5 功能集（从 analysis_plan.yaml 读，v0 兜底；不硬编码）
# --------------------------------------------------------------------------- #
_F_EDIT = {"id": "F_EDIT", "name": "智能采编"}
_F_ASSET = {"id": "F_ASSET", "name": "媒资管理"}
_F_OPS = {"id": "F_OPS", "name": "技术运维"}
_F_CONTENT = {"id": "F_CONTENT", "name": "内容供给"}
_F_TRAINING = {"id": "F_TRAINING", "name": "培训"}
_V0_FALLBACK = [_F_EDIT, _F_ASSET, _F_OPS, _F_CONTENT, _F_TRAINING]


def load_function_set() -> tuple[list[dict], str]:
    """读取冻结的 F5 功能集：analysis_plan.yaml → v0 yaml → 内置 v0 预设（记来源）。"""
    for path, src in ((PLAN, "config/analysis_plan.yaml"), (PLAN_V0, "config/analysis_plan_v0.yaml")):
        if not path.exists():
            continue
        text = path.read_text(encoding="utf-8")
        block = re.search(r"functions:\s*\n(.*?)\n\s*rationale_set:", text, re.S)
        if not block:
            block = re.search(r"function_set:\s*\n(.*?)\n\s*ex_ante_grouping:", text, re.S)
        if not block:
            continue
        seg = block.group(1)
        pairs = re.findall(r"id:\s*(F_[A-Z]+)\s*\n\s*name:\s*([^\n#]+)", seg)
        if len(pairs) >= 3:
            funcs = [{"id": i, "name": n.strip()} for i, n in pairs]
            return funcs, f"{src}#function_set.functions"
    return [dict(f) for f in _V0_FALLBACK], "builtin_v0_preset(F_EDIT..F_TRAINING)"


# --------------------------------------------------------------------------- #
# 输入
# --------------------------------------------------------------------------- #
def load_projects(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    return con.execute(f"SELECT * FROM '{PROJECTS}'").fetchdf()


def load_aliases(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    if not ALIASES.exists():
        return pd.DataFrame(columns=["project_id", "alias", "risk_curated"])
    return con.execute(f"SELECT * FROM '{ALIASES}'").fetchdf()


def load_media_pool() -> pd.DataFrame:
    return pd.read_csv(MEDIA_CSV, encoding="utf-8-sig", dtype=str)


def media_quarter_docs(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    """媒体 × 季度 稿件数（只含在库内出现过的媒体；零稿季由网格显式补 0）。"""
    return con.execute(f"""
        SELECT media_id,
               substr(ym, 1, 4) || 'Q'
                 || CAST(CAST(CEIL(CAST(substr(ym, 6, 2) AS INT) / 3.0) AS INT) AS VARCHAR)
                 AS quarter_id,
               count(*) AS n_docs
        FROM '{DOCUMENTS}'
        GROUP BY 1, 2
    """).fetchdf()


def media_month_docs(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    return con.execute(f"""
        SELECT media_id, ym AS month_id, count(*) AS n_docs,
               min(publish_date) AS first_doc_date, max(publish_date) AS last_doc_date
        FROM '{DOCUMENTS}'
        GROUP BY 1, 2
    """).fetchdf()


def anchor_dates(con: duckdb.DuckDBPyConnection, projects: pd.DataFrame) -> pd.DataFrame:
    """从 recognition_source 的 publication_id 解析认可日（名单/公告发布日）。"""
    ids = []
    for s in projects.get("recognition_source", pd.Series(dtype=str)).fillna(""):
        m = re.search(r"publication_id=(\d+)", str(s))
        ids.append(int(m.group(1)) if m else None)
    pub_ids = sorted({i for i in ids if i is not None})
    out = pd.DataFrame({"project_id": projects.project_id, "anchor_publication_id": ids})
    if pub_ids:
        q = con.execute(f"""
            SELECT publication_id, publish_date, media_id AS anchor_media_id, title
            FROM '{DOCUMENTS}' WHERE publication_id IN ({",".join(str(i) for i in pub_ids)})
        """).fetchdf()
        out = out.merge(q, left_on="anchor_publication_id", right_on="publication_id",
                        how="left")
        out = out.rename(columns={"publish_date": "recognized_date",
                                  "title": "anchor_publication_title"})
    else:
        out["recognized_date"] = None
    out["recognized_date"] = out["recognized_date"].apply(_as_date)
    return out


def _as_date(x):
    """Timestamp/datetime/date/NaT → datetime.date | None（null 一律 None，不兜底）。"""
    if x is None:
        return None
    if isinstance(x, _dt.datetime):        # 含 pandas.Timestamp
        return x.date()
    if isinstance(x, _dt.date):
        return x
    try:
        if pd.isna(x):
            return None
    except (TypeError, ValueError):
        pass
    return None


# --------------------------------------------------------------------------- #
# 表 1：media_map（刊发机构一侧）
# --------------------------------------------------------------------------- #
def build_media_map(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    pool = load_media_pool().copy()
    mm = media_month_docs(con)
    total = mm.groupby("media_id").agg(n_docs_total=("n_docs", "sum"),
                                      first_doc_date=("first_doc_date", "min"),
                                      last_doc_date=("last_doc_date", "max"),
                                      n_months_with_doc=("n_docs", "size")).reset_index()
    base_h1 = (mm[mm.month_id.between(*BASE_H1)].groupby("media_id")["n_docs"].sum()
               .rename("n_docs_2024h1").reset_index())
    base_full = (mm[mm.month_id.between(*BASE_FULL)].groupby("media_id")["n_docs"].sum()
                 .rename("n_docs_2024full").reset_index())
    proj = load_projects(con)
    as_app = (proj.dropna(subset=["applicant_media_id"])
              .groupby("applicant_media_id")["project_id"]
              .agg(["size", lambda s: ",".join(sorted(s))]).reset_index())
    as_app.columns = ["media_id", "n_projects_applicant", "projects_as_applicant"]
    pool = pool.drop_duplicates("media_id")
    g = pool.merge(total, on="media_id", how="left") \
            .merge(base_h1, on="media_id", how="left") \
            .merge(base_full, on="media_id", how="left") \
            .merge(as_app, on="media_id", how="left")

    g["in_media_pool"] = True
    g["in_library"] = g["n_docs_total"].notna()           # 全期是否出现过稿件
    # 库内媒体：窗口内无稿季是"观测到的 0"；库外媒体：整列 null（未观测，绝不填 0）
    for c in ("n_docs_2024h1", "n_docs_2024full"):
        g[c] = g[c].fillna(0.0).where(g.in_library)
    g["is_eligible_2024h1"] = g["n_docs_2024h1"].fillna(0).gt(0) & g["in_library"]
    g["is_eligible_2024full"] = g["n_docs_2024full"].fillna(0).gt(0) & g["in_library"]
    for c in ("n_docs_total", "n_docs_2024h1", "n_docs_2024full", "n_months_with_doc"):
        g[c] = g[c].astype("Int64")
    g["n_projects_applicant"] = g["n_projects_applicant"].fillna(0).astype("Int64")
    g["projects_as_applicant"] = g["projects_as_applicant"].fillna("")
    g["coverage_flag"] = "out_of_library"
    g.loc[g.in_library, "coverage_flag"] = "in_library"
    g["media_clock_anchor"] = pd.to_datetime(g["first_doc_date"])   # 首次观测=左截断
    g["first_doc_date"] = pd.to_datetime(g["first_doc_date"])
    g["last_doc_date"] = pd.to_datetime(g["last_doc_date"])
    g["calendar_version"] = CALENDAR_VERSION
    g["generated_at"] = _now()
    g["n_rows"] = len(g)
    cols = ["media_id", "official_name", "media_type", "level", "level_status", "region",
            "province", "city", "supervisor", "press_no", "inclusion_reason",
            "in_media_pool", "in_library", "coverage_flag",
            "n_docs_total", "n_docs_2024h1", "n_docs_2024full", "n_months_with_doc",
            "first_doc_date", "last_doc_date", "n_projects_applicant", "projects_as_applicant",
            "is_eligible_2024h1", "is_eligible_2024full",
            "calendar_version", "generated_at", "n_rows"]
    return g[cols].sort_values("media_id").reset_index(drop=True)


# --------------------------------------------------------------------------- #
# 表 2：reform_subject_map（改革主体一侧，与 media_id 只作链接）
# --------------------------------------------------------------------------- #
def _subject_id(name: str) -> str:
    h = hashlib.sha1(name.strip().encode("utf-8")).hexdigest()[:12]
    return f"RS_{h}"


def build_reform_subject_map(con: duckdb.DuckDBPyConnection,
                             media_map: pd.DataFrame) -> pd.DataFrame:
    proj = load_projects(con)
    ali = load_aliases(con)

    app = proj[["project_id", "project_name", "applicant", "applicant_media_id",
                "applicant_media_name", "map_method", "map_score", "category",
                "category_short"]].copy()
    app = app.rename(columns={"applicant": "subject_name"})
    app["subject_role"] = "applicant"
    rec = proj[["project_id", "project_name", "recommender"]].copy()
    rec = rec.rename(columns={"recommender": "subject_name"})
    rec["subject_role"] = "recommender"
    rec[["applicant_media_id", "applicant_media_name", "map_method", "map_score",
         "category", "category_short"]] = None

    rows = pd.concat([app, rec], ignore_index=True)
    rows["subject_name"] = rows.subject_name.fillna("").str.strip()
    rows = rows[rows.subject_name != ""]
    # 名称归一：仅去空白与括号半角差异，不改语义（更名/合并须走 decisions.md）
    rows["subject_id"] = rows.subject_name.map(_subject_id)

    pieces = []
    for sid, grp in rows.groupby("subject_id"):
        name = grp.subject_name.iloc[0]
        is_app = bool((grp.subject_role == "applicant").any())
        is_rec = bool((grp.subject_role == "recommender").any())
        app_ids = sorted(grp.loc[grp.subject_role == "applicant", "project_id"].tolist())
        rec_ids = sorted(grp.loc[grp.subject_role == "recommender", "project_id"].tolist())
        cats = sorted({c for c in grp.category.dropna().tolist()})
        mids = grp.applicant_media_id.dropna().unique().tolist()
        methods = grp.map_method.dropna().unique().tolist()
        scores = grp.map_score.dropna().tolist()
        media_id = mids[0] if len(mids) == 1 else None
        if len(mids) > 1:
            link_status = "multi_media_conflict"
        elif len(mids) == 1:
            link_status = "linked"
        else:
            link_status = "unlinked"
        pieces.append({
            "reform_subject_id": sid,
            "subject_name": name,
            "is_applicant": is_app,
            "is_recommender": is_rec,
            "is_f5_subject": is_app,                 # F5 单位：改革主体（有项目的申报单位）
            "n_projects_applicant": len(app_ids),
            "n_projects_recommender": len(rec_ids),
            "project_ids_applicant": ",".join(app_ids),
            "project_ids_recommender": ",".join(rec_ids),
            "categories": ",".join(cats),
            "link_status": link_status,
            "linked_media_ids": ",".join(mids),
            "link_methods": ",".join(str(m) for m in methods),
            "link_scores": ",".join(str(s) for s in scores),
            "n_aliases": int(ali[ali.project_id.isin(app_ids + rec_ids)].shape[0]) if len(ali) else 0,
        })
    sm = pd.DataFrame(pieces)

    # 与 media_map 的关联只作旁路信息（绝不把 media_id 变成 subject 主键）
    link = sm.merge(media_map[["media_id", "official_name", "in_library",
                               "n_docs_total", "is_eligible_2024h1"]],
                    left_on="linked_media_ids", right_on="media_id", how="left")
    link = link[["reform_subject_id", "media_id", "official_name", "in_library",
                 "n_docs_total", "is_eligible_2024h1"]].rename(columns={
                     "media_id": "linked_media_id_matched",
                     "official_name": "linked_media_name",
                     "in_library": "linked_media_in_library",
                     "n_docs_total": "linked_media_docs_total",
                     "is_eligible_2024h1": "linked_media_eligible_2024h1"})
    sm = sm.merge(link, on="reform_subject_id", how="left")
    sm["subject_observed"] = sm.linked_media_in_library        # null = 无法观测（不填 False）
    sm["subject_observed"] = sm.subject_observed.astype("boolean")
    sm["calendar_version"] = CALENDAR_VERSION
    sm["generated_at"] = _now()
    sm["n_rows"] = len(sm)
    cols = ["reform_subject_id", "subject_name", "is_applicant", "is_recommender",
            "is_f5_subject", "n_projects_applicant", "n_projects_recommender",
            "project_ids_applicant", "project_ids_recommender", "categories",
            "link_status", "linked_media_ids", "linked_media_id_matched", "linked_media_name",
            "linked_media_in_library", "linked_media_docs_total",
            "linked_media_eligible_2024h1", "subject_observed",
            "link_methods", "link_scores", "n_aliases",
            "calendar_version", "generated_at", "n_rows"]
    return sm[cols].sort_values("reform_subject_id").reset_index(drop=True)


# --------------------------------------------------------------------------- #
# 表 3：org_function_period（reform_subject × 固定功能 × 季度）
# --------------------------------------------------------------------------- #
def build_org_function_period(con: duckdb.DuckDBPyConnection,
                              subject_map: pd.DataFrame,
                              function_set: list[dict],
                              function_set_source: str) -> pd.DataFrame:
    subjects = subject_map[subject_map.is_f5_subject][
        ["reform_subject_id", "subject_name", "linked_media_id_matched",
         "linked_media_in_library"]].copy()
    # 季度可观测：该主体映射媒体的季度是否有稿（无映射 → null，不填 False）
    mq = media_quarter_docs(con)
    rows = []
    for _, s in subjects.iterrows():
        media_id = s.linked_media_id_matched
        sub_docs = None
        if isinstance(media_id, str) and media_id and (s.linked_media_in_library == True):
            sub_docs = mq[mq.media_id == media_id].set_index("quarter_id")["n_docs"]
        for q in ALL_QUARTERS:
            n_docs = None
            if sub_docs is not None:
                n_docs = int(sub_docs.get(q, 0))
            observed = None
            if sub_docs is not None:
                observed = (n_docs > 0)          # plan 规则：org-quarter 可观测=该季≥1 篇
            for f in function_set:
                rows.append({
                    "reform_subject_id": s.reform_subject_id,
                    "subject_name": s.subject_name,
                    "function_id": f["id"],
                    "function_name": f["name"],
                    "quarter_id": q,
                    "quarter_status": "partial" if q == PARTIAL_QUARTER else "complete",
                    "in_main_analysis": q != PARTIAL_QUARTER,
                    "applicable": True,                 # 默认适用；not_applicable 需明示证据
                    "not_applicable": False,
                    "unknown_applicability": False,
                    "has_evidence": None,               # 证据层未抽取 → null，不是 0/False
                    "evidence_count": None,
                    "deployment_status": None,
                    "U_component": None,                # 截至 t 有证据的功能数（待抽取）
                    "evidence_rule": "≥1 条原文引句+主体=机构+对象=该功能+部署/运行动词",
                    "evidence_layer_status": "not_yet_extracted(T0.9+)",
                    "media_id": media_id if isinstance(media_id, str) else None,
                    "n_docs_quarter": n_docs,
                    "org_observed_quarter": observed,
                })
    df = pd.DataFrame(rows)
    df["function_set_source"] = function_set_source
    df["function_denominator_default"] = len(function_set)
    df["calendar_version"] = CALENDAR_VERSION
    df["generated_at"] = _now()
    df["n_rows"] = len(df)
    return df.sort_values(["reform_subject_id", "quarter_id", "function_id"]).reset_index(drop=True)


# --------------------------------------------------------------------------- #
# 表 4：eligible_org_panel（2024H1 有稿机构固定主面板，F5 main）
# --------------------------------------------------------------------------- #
def build_eligible_org_panel(con: duckdb.DuckDBPyConnection,
                             media_map: pd.DataFrame) -> pd.DataFrame:
    lib = media_map[media_map.in_library].copy()          # 库外媒体不进面板（不可观测）
    mq = media_quarter_docs(con)
    grid = lib[["media_id", "official_name", "media_type", "level", "region", "province",
                "n_docs_2024h1", "n_docs_2024full", "is_eligible_2024h1",
                "is_eligible_2024full"]].merge(
        pd.DataFrame({"quarter_id": ALL_QUARTERS}), how="cross")
    g = grid.merge(mq, on=["media_id", "quarter_id"], how="left")
    g["n_docs"] = g.n_docs.fillna(0).astype("int64")      # 库内零稿季 = 观测到的 0
    g["has_doc"] = g.n_docs > 0
    g["org_observed_quarter"] = g.has_doc                # plan 规则（保守口径）
    g["quarter_status"] = g.quarter_id.map(
        lambda q: "partial" if q == PARTIAL_QUARTER else "complete")
    g["in_main_analysis"] = g.quarter_status == "complete"
    # 固定面板标记：进入主面板的身份在 2024H1 一次性确定，后期不因新增有稿而扩大
    g["panel_role"] = "sensitivity_time_varying"
    g.loc[g.is_eligible_2024h1, "panel_role"] = "main_fixed_2024h1"
    g.loc[g.is_eligible_2024h1 & ~g.is_eligible_2024full, "panel_role"] = "main_fixed_2024h1"
    # 2024H1 发稿量四分位（F5 lead/follow 的 fallback 分组依据；仅在主面板内计算）
    q = lib[lib.is_eligible_2024h1].set_index("media_id")["n_docs_2024h1"].astype("Int64")
    q = q[q.notna()]
    qval = None
    if len(q) >= 4:
        qval = pd.qcut(q.rank(method="first"), 4, labels=[1, 2, 3, 4]).astype("Int64")
    g["baseline_output_quartile"] = (g.media_id.map(qval).astype("Int64")
                                     if qval is not None else pd.array([pd.NA] * len(g), "Int64"))
    g["base_period"] = "2024H1(2024-01-01~2024-06-30)"
    g["coverage_rule"] = "main_fixed_2024h1：仅 2024H1 有稿机构；库外机构不入面板；无稿季记 0（观测到的零）"
    g["calendar_version"] = CALENDAR_VERSION
    g["generated_at"] = _now()
    g["n_rows"] = len(g)
    cols = ["media_id", "official_name", "media_type", "level", "region", "province",
            "quarter_id", "quarter_status", "in_main_analysis", "panel_role",
            "is_eligible_2024h1", "is_eligible_2024full", "n_docs", "has_doc",
            "org_observed_quarter", "n_docs_2024h1", "n_docs_2024full",
            "baseline_output_quartile", "base_period", "coverage_rule",
            "calendar_version", "generated_at", "n_rows"]
    return g[cols].sort_values(["media_id", "quarter_id"]).reset_index(drop=True)


# --------------------------------------------------------------------------- #
# 表 5：project_clock
# --------------------------------------------------------------------------- #
def build_project_clock(con: duckdb.DuckDBPyConnection,
                        projects: pd.DataFrame) -> pd.DataFrame:
    anchors = anchor_dates(con, projects)
    proj = projects[["project_id", "project_name", "category", "category_short",
                     "applicant", "recommender", "observability"]].copy()
    proj = proj.merge(anchors[["project_id", "recognized_date", "anchor_publication_id",
                               "anchor_publication_title", "anchor_media_id"]],
                      on="project_id", how="left")
    # 部署日：projects registry 尚无该列 → 一律 null（不拿运行日/首篇报道兜底）
    proj["deployed_date"] = None
    proj["recognized_date"] = proj["recognized_date"].apply(_as_date)
    proj["deployed_date"] = proj["deployed_date"].apply(_as_date)
    out = project_clock_table(proj, id_col="project_id",
                              recognize_col="recognized_date", deploy_col="deployed_date")
    out["anchor_date_source"] = "projects.recognition_source→publication_id 的 publish_date（名单/公告发布日）"
    out["deploy_date_status"] = "absent_in_projects_registry(T0.8 待补)；null 表示不可得，非 0"
    out["anchor_publication_id"] = out.project_id.map(
        proj.set_index("project_id").anchor_publication_id)
    out["category_short"] = out.project_id.map(proj.set_index("project_id").category_short)
    out["applicant"] = out.project_id.map(proj.set_index("project_id").applicant)
    out["observability"] = out.project_id.map(proj.set_index("project_id").observability)
    return out


# --------------------------------------------------------------------------- #
# 断言 + 落盘
# --------------------------------------------------------------------------- #
def assert_org_panels(media_map: pd.DataFrame, subject_map: pd.DataFrame,
                     org_fp: pd.DataFrame, eligible: pd.DataFrame,
                     clock: pd.DataFrame, function_set: list[dict]) -> dict:
    checks: dict[str, object] = {}
    # 两张映射表严格分开：media_map 主键 media_id，subject_map 主键 reform_subject_id
    assert media_map.media_id.is_unique, "media_map.media_id 必须唯一"
    assert subject_map.reform_subject_id.is_unique, "reform_subject_map 主键必须唯一"
    assert not set(media_map.columns) & {"reform_subject_id"}, "media_map 不得含改革主体主键"
    assert not set(subject_map.columns) & {"media_id"}, "subject_map 不得以 media_id 为主键"
    checks["media_rows"] = int(len(media_map))
    checks["subject_rows"] = int(len(subject_map))
    checks["f5_subjects"] = int(subject_map.is_f5_subject.sum())

    # F5 固定组不变：功能集必须恰为 5 项且 id 稳定
    assert len(function_set) == 5, f"固定功能集应为 5 项，实得 {len(function_set)}"
    ids = {f["id"] for f in function_set}
    assert ids == {"F_EDIT", "F_ASSET", "F_OPS", "F_CONTENT", "F_TRAINING"}, ids
    n_subj = checks["f5_subjects"]
    assert len(org_fp) == n_subj * 5 * 12, "org_function_period 应为 主体×5功能×12季"
    assert set(org_fp.function_id) == ids
    assert org_fp.has_evidence.isna().all(), "证据层未抽取前 has_evidence 必须全 null（不填 0）"
    checks["org_function_period_rows"] = int(len(org_fp))
    checks["org_function_period_quarters"] = int(org_fp.quarter_id.nunique())

    # eligible panel：主面板固定为 2024H1，后期新增机构不得进入
    main = eligible[eligible.panel_role == "main_fixed_2024h1"].media_id.unique()
    assert set(eligible[eligible.is_eligible_2024h1].media_id) == set(main)
    late_only = set(eligible[~eligible.is_eligible_2024h1].media_id)
    assert not (set(main) & late_only), "主面板与后期新增机构必须互斥（D5 覆盖漂移）"
    assert eligible[eligible.in_main_analysis].quarter_id.nunique() == 11
    checks["eligible_main_media"] = int(len(main))
    checks["eligible_panel_rows"] = int(len(eligible))
    checks["eligible_sensitivity_media"] = int(len(late_only))
    # 观测语义：库外不在面板；库内零稿季=0 而非 null
    assert eligible.n_docs.notna().all()
    assert set(eligible.media_id) <= set(media_map[media_map.in_library].media_id)
    out_lib = media_map[~media_map.in_library]
    assert out_lib.n_docs_total.isna().all(), "库外机构 n_docs 必须 null"
    checks["out_of_library_media"] = int(len(out_lib))

    # project_clock：认可日可估、部署日 null、窗口等长
    n_proj = clock.project_id.nunique()
    assert n_proj == 60, f"项目数应为 60，实得 {n_proj}"
    assert clock.recognized_in_window.all(), "认可日应全部落在研究窗口内"
    assert not clock.deployed_in_window.any(), "部署日缺失时不得伪造"
    assert clock["project_recognized_m6_estimable"].all(), "认可日起 6 月窗口应可估"
    assert clock["project_deployed_m6_start"].isna().all(), "部署窗口在缺日期时应全 null"
    checks["project_clock_rows"] = int(len(clock))
    checks["recognized_date"] = str(clock.recognized_date.dropna().unique().tolist())
    checks["ok"] = True
    return checks


def run(write: bool = True, out_dir: Path | None = None) -> dict:
    out_dir = out_dir or PANEL_DIR
    con = _connect()
    function_set, fs_source = load_function_set()
    projects = load_projects(con)

    media_map = build_media_map(con)
    subject_map = build_reform_subject_map(con, media_map)
    org_fp = build_org_function_period(con, subject_map, function_set, fs_source)
    eligible = build_eligible_org_panel(con, media_map)
    clock = build_project_clock(con, projects)
    checks = assert_org_panels(media_map, subject_map, org_fp, eligible, clock, function_set)
    checks["function_set"] = [f["id"] for f in function_set]
    checks["function_set_source"] = fs_source

    if write:
        out_dir.mkdir(parents=True, exist_ok=True)
        media_map.to_parquet(out_dir / "media_map.parquet", engine="pyarrow", index=False)
        subject_map.to_parquet(out_dir / "reform_subject_map.parquet", engine="pyarrow", index=False)
        org_fp.to_parquet(out_dir / "org_function_period.parquet", engine="pyarrow", index=False)
        eligible.to_parquet(out_dir / "eligible_org_panel.parquet", engine="pyarrow", index=False)
        clock.to_parquet(out_dir / "project_clock.parquet", engine="pyarrow", index=False)
    con.close()
    return checks


def main(argv: list[str] | None = None) -> int:
    if os.name == "nt":
        os.environ.setdefault("PYTHONUTF8", "1")
    c = run()
    print(f"[org_panel] media_map={c['media_rows']} subject_map={c['subject_rows']} "
          f"(f5={c['f5_subjects']})")
    print(f"[org_panel] org_function_period={c['org_function_period_rows']} "
          f"over {c['org_function_period_quarters']} quarters")
    print(f"[org_panel] eligible={c['eligible_panel_rows']} main_media={c['eligible_main_media']} "
          f"sensitivity_media={c['eligible_sensitivity_media']}")
    print(f"[org_panel] project_clock={c['project_clock_rows']} recognized={c['recognized_date']}")
    print(f"[org_panel] function_set={c['function_set']} source={c['function_set_source']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
