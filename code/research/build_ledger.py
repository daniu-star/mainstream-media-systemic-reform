# -*- coding: utf-8 -*-
"""构建统一事件账本（task-22 / gate_G1 C6）。

输入（只读）：
    outputs/extract/events_shard<N>.jsonl     —— v1.1 抽取结果（缺的自动跳过）
    outputs/extract/doc_level_shard<N>.jsonl  —— v1.1 文档级判定（缺的自动跳过）
    outputs/extract/p2_pool.parquet           —— 614 篇输入池（body_excerpt / publish_date / dup_group_id）
    outputs/extract/pilot_shards.parquet      —— P1 池 63 篇（完整 body_text，供遗留文件与全文核验）
    outputs/staged/documents.parquet          —— 全库正文（截断文档回取全文，按需懒加载）

输出：
    outputs/staged/events.parquet        —— 事件级账本（24 字段 + 审计列）
    outputs/staged/doc_level.parquet     —— 文档级账本（8 字段 + 审计列）
    outputs/staged/fact_ledger.parquet   —— 事实级账本（按 fact_key 聚合）
    outputs/validate/recite_failures.csv —— 引证回原文失败的行（已从账本剔除，源 jsonl 不动）
    outputs/validate/ledger_build_report.json

纪律（task-22 硬约束）：
  * 不修改任何源 jsonl；剔除只体现在 `excluded_reason` 与 recite_failures.csv；
  * 不把 unknown 当 0：缺失一律 null/NaN，只有真实出现的 0 才是 0；
  * 不把 publicity 当采用：publicity 只是"被告知"，`reception_class` 单列，不并入 adopted；
  * 全流程幂等：shard 陆续到位时可反复一键复跑，输出先写临时文件再原子替换。
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ledger_schema as S  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
EX = ROOT / "outputs" / "extract"
STAGED = ROOT / "outputs" / "staged"
VAL = ROOT / "outputs" / "validate"
DOCS = STAGED / "documents.parquet"

AUDIT_COLS = [
    "shard", "schema_version", "source_file", "source_row",
    "excluded_reason", "exclude_detail",
    "match_basis", "match_detail",
    "n_missing_core", "enum_violations", "unknown_fields",
    "event_month", "publish_date", "pub_shard",
    "reception_class", "is_adoption_type", "is_innovation_type",
    "in_ledger",
    "dup_group_id_source",  # 源 jsonl 里的 dup_group_id（文档级 content_sha256 前 12），仅审计用
]
# v1.2：fact_group_key 是派生列（quote_group_key），不属于 spec 的 24 字段，
# 但必须落进事件账本（C3 唯一性检查与 F2 去重都要用），故显式追加在 audit 列之前。
EVENT_COLS = list(S.EVENT_FIELDS_V11) + ["fact_group_key"] + AUDIT_COLS

DOC_AUDIT_COLS = ["shard", "source_file", "source_row", "n_events_actual",
                  "n_events_counted", "n_events_match", "excluded_reason"]
DOC_COLS = list(S.DOC_LEVEL_FIELDS) + DOC_AUDIT_COLS

FACT_COLS = [
    # v1.2 主键与旧键并存：fact_group_key（归一化引证哈希）去重，fact_key 人读标签
    "fact_group_key", "fact_key", "fact_keys",
    "project_id", "n_evidence", "evidence_ids", "publication_ids",
    "event_types", "event_type_primary", "statuses", "subject_roles",
    "receiver_granularities", "receiver_names", "providers", "directions",
    "evidence_tiers", "first_event_date", "last_event_date", "first_publish_date",
    "dup_group_ids", "dup_group_id", "n_docs", "n_named_external_adoption_evidence",
    "has_adoption", "max_confidence", "needs_review",
]


# ---------------------------------------------------------------- 输入装载
def load_pool(extract_dir: Path) -> pd.DataFrame:
    """输入池：p2_pool（body_excerpt）+ pilot_shards（完整正文）+ publish_date 合并。"""
    frames = []
    p2 = extract_dir / "p2_pool.parquet"
    if p2.exists():
        df = pd.read_parquet(p2, columns=["publication_id", "shard", "publish_date",
                                          "body_excerpt", "truncated", "dup_group_id"])
        df["pool_source"] = "p2_pool"
        frames.append(df)
    pilot = extract_dir / "pilot_shards.parquet"
    if pilot.exists():
        cols = pd.read_parquet(pilot).columns
        df = pd.read_parquet(pilot, columns=[c for c in
                                             ["publication_id", "shard", "publish_date",
                                              "body_text", "truncated"] if c in cols])
        df = df.rename(columns={"body_text": "body_excerpt"})
        if "truncated" not in df.columns:
            df["truncated"] = False
        if "dup_group_id" not in df.columns:
            df["dup_group_id"] = None
        df["pool_source"] = "pilot_shards"
        frames.append(df)
    if not frames:
        return pd.DataFrame(columns=["publication_id", "shard", "publish_date", "body_excerpt",
                                     "truncated", "dup_group_id", "pool_source"])
    pool = pd.concat(frames, ignore_index=True)
    pool = pool.sort_values(["publication_id", "pool_source"], ascending=[True, False])
    pool = pool.drop_duplicates("publication_id", keep="first").reset_index(drop=True)
    pool["publication_id"] = pd.to_numeric(pool["publication_id"], errors="coerce").astype("Int64")
    return pool


def fetch_fulltext(pub_ids: list[int], documents: Path = DOCS) -> dict:
    """按需从全库正文取全文（v1.1 §4：截断文档必须回主库取全文）。不可用则返回 {}。"""
    if not pub_ids or not documents.exists():
        return {}
    try:
        import duckdb
    except ImportError:
        return {}
    ids = sorted({int(x) for x in pub_ids})
    con = duckdb.connect()
    try:
        df = con.sql(
            "select publication_id, body_text from read_parquet(?) where publication_id in "
            f"({','.join('?' * len(ids))})",
            params=[documents.as_posix(), *ids],
        ).df()
    except Exception:  # 大表查询失败不应阻断账本构建
        return {}
    finally:
        con.close()
    return {int(r.publication_id): r.body_text for r in df.itertuples(index=False)}


def _reception_class(rec: dict) -> str:
    """接收方性质：self / collective / named / unknown（F2 只认 named 且 subject_role=adopter）。"""
    role = (rec.get("subject_role") or "").lower()
    gran = (rec.get("receiver_granularity") or "").lower()
    if role == "applicant_self":
        return "self"
    if gran == "collective":
        return "collective"
    if gran == "named" and rec.get("receiver_org_name"):
        return "named"
    return "unknown"


# ---------------------------------------------------------------- 事件账本
def build_events(extract_dir: Path, pool: pd.DataFrame, documents: Path = DOCS) -> tuple[pd.DataFrame, list[dict], dict]:
    """读全部 v1.1 events shard → 归一 → 引证回原文核验 → 事件账本 + 失败明细 + 报告段。"""
    files = S.shard_files(extract_dir, "events_shard")
    excerpt = dict(zip(pool.publication_id.astype("Int64"), pool.body_excerpt))
    pub_date = dict(zip(pool.publication_id.astype("Int64"), pool.publish_date))
    pub_shard = dict(zip(pool.publication_id.astype("Int64"), pool.shard))

    rows: list[dict] = []
    failures: list[dict] = []
    shard_report: dict[str, dict] = {}
    skipped: list[dict] = []

    for n in sorted(files):
        path = files[n]
        raw_rows, bad_lines = S.load_jsonl_strict(path)
        version = S.classify_schema_version(raw_rows)
        entry = {
            "file": path.name, "schema_version": version,
            "n_rows": len(raw_rows), "bad_lines": bad_lines[:5], "n_bad_lines": len(bad_lines),
            "used": version == "v1.1",
        }
        if version != "v1.1":
            entry["skipped_reason"] = f"schema={version}（v1.1 需同时具备 fact_key 与 subject_role）"
            skipped.append({"file": path.name, "version": version, "n_rows": len(raw_rows)})
            shard_report[f"shard{n}"] = entry
            continue
        for i, raw in enumerate(raw_rows, 1):
            rec, missing, viol = S.normalize_event(raw, path.name, i)
            pub = rec.get("publication_id")
            text_excer = excerpt.get(pub) if isinstance(pub, int) else None
            ok, basis, detail = S.verify_citation(rec, text_excer, None)
            rec.update({
                "shard": n, "schema_version": version,
                "source_file": path.name, "source_row": i,
                "excluded_reason": "" if ok else "citation_mismatch",
                "exclude_detail": "" if ok else "excerpt_mismatch;awaiting_fulltext",
                "match_basis": basis, "match_detail": detail,
                "n_missing_core": len(missing),
                "enum_violations": viol,
                "unknown_fields": missing,
                "event_month": S.month_of(rec.get("event_date")),
                "publish_date": str(pub_date.get(pub)) if pub in pub_date and pd.notna(pub_date.get(pub)) else None,
                "pub_shard": int(pub_shard[pub]) if pub in pub_shard and pd.notna(pub_shard.get(pub)) else None,
                "reception_class": _reception_class(rec),
                "is_adoption_type": rec.get("event_type") in S.ADOPTION_TYPES,
                "is_innovation_type": rec.get("event_type") in S.INNOVATION_TYPES,
                "in_ledger": ok,
                "_citation_ok": ok,
            })
            rows.append(rec)
        entry["n_events"] = len(raw_rows)
        shard_report[f"shard{n}"] = entry

    # ---- 全文重试：只对 excerpt 未中或 truncated 的文档取全文，避免 2.7GB 全表反复扫
    need_full = [r["publication_id"] for r in rows
                 if not r.get("_citation_ok") and isinstance(r.get("publication_id"), int)]
    truncated_pubs = set(pool.loc[pool.truncated.fillna(False).astype(bool), "publication_id"].astype("Int64"))
    need_full += [r["publication_id"] for r in rows
                  if r.get("publication_id") in truncated_pubs and r.get("_citation_ok")]
    fulltext = fetch_fulltext(sorted(set(need_full)), documents) if need_full else {}

    for r in rows:
        if r.get("_citation_ok"):
            continue
        pub = r.get("publication_id")
        ok, basis, detail = S.verify_citation(r, None, fulltext.get(pub) if isinstance(pub, int) else None)
        r["match_basis"], r["match_detail"] = basis, detail
        r["_citation_ok"] = ok
        r["excluded_reason"] = "" if ok else "citation_mismatch"
        r["exclude_detail"] = "" if ok else f"citation_mismatch:{detail}"
        r["in_ledger"] = ok
        if not ok:
            failures.append({
                "publication_id": pub, "event_id": r.get("event_id"),
                "project_id": r.get("project_id"), "event_type": r.get("event_type"),
                "source_file": r.get("source_file"), "source_row": r.get("source_row"),
                "quote_char_start": r.get("quote_char_start"),
                "quote_char_end": r.get("quote_char_end"),
                "evidence_quote": r.get("evidence_quote"),
                "detail": detail,
                "excerpt_len": len(excerpt.get(pub) or "") if isinstance(pub, int) else 0,
                "fulltext_len": len(fulltext.get(pub) or "") if isinstance(pub, int) else 0,
                "fulltext_available": bool(isinstance(pub, int) and fulltext.get(pub)),
            })

    # ---- event_id 重复：不物理删（源文件不动），但标记 excluded_reason 以免重复计数
    df = pd.DataFrame(rows, columns=EVENT_COLS + ["_citation_ok"])
    if len(df):
        dup_mask = df["event_id"].duplicated(keep="first") & (df["excluded_reason"] == "")
        df.loc[dup_mask, "excluded_reason"] = "duplicate_event_id"
        df.loc[dup_mask, "in_ledger"] = False
        df.loc[dup_mask, "exclude_detail"] = "event_id 在多个 shard/行重复出现，保留首次"
    df = df.drop(columns=["_citation_ok"])

    report = {
        "shards_found": sorted(files),
        "shards": shard_report,
        "skipped_files": skipped,
        "n_rows_total": int(len(df)),
        "n_events_in_ledger": int((df["excluded_reason"] == "").sum()) if len(df) else 0,
        "n_recite_failures": len(failures),
        "n_duplicate_event_id": int((df["excluded_reason"] == "duplicate_event_id").sum()) if len(df) else 0,
        "citation_hit_rate": (
            round(float((df["excluded_reason"] != "citation_mismatch").mean()), 4) if len(df) else None
        ),
        "match_basis_counts": (df["match_basis"].value_counts().to_dict() if len(df) else {}),
    }
    return df[EVENT_COLS], failures, report


def build_doc_level(extract_dir: Path, events: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """读 doc_level shard；与事件账本对齐 n_events；报告覆盖缺口。"""
    files = S.shard_files(extract_dir, "doc_level_shard")
    rows: list[dict] = []
    shard_report: dict[str, dict] = {}
    for n in sorted(files):
        raw_rows, bad_lines = S.load_jsonl_strict(files[n])
        version = S.classify_doc_level_version(raw_rows)
        shard_report[f"shard{n}"] = {"file": files[n].name, "n_rows": len(raw_rows),
                                     "n_bad_lines": len(bad_lines),
                                     "schema_version": version,
                                     "used": version == "v1.1"}
        if version != "v1.1":
            continue
        for i, raw in enumerate(raw_rows, 1):
            rows.append({
                "publication_id": S.as_int(raw.get("publication_id")),
                "projects_mentioned": [S.as_text(x) for x in S.as_list(raw.get("projects_mentioned")) if S.as_text(x)],
                "doc_relevance": (S.as_text(raw.get("doc_relevance")) or "").lower() or None,
                "relevance_reason": S.as_text(raw.get("relevance_reason")),
                "is_duplicate_reprint": bool(raw.get("is_duplicate_reprint")) if raw.get("is_duplicate_reprint") is not None else None,
                "dup_group_id": S.as_text(raw.get("dup_group_id")),
                "has_adoption_language": bool(raw.get("has_adoption_language")) if raw.get("has_adoption_language") is not None else None,
                "n_events": S.as_int(raw.get("n_events")),
                "shard": n, "source_file": files[n].name, "source_row": i,
                "excluded_reason": "",
            })

    df = pd.DataFrame(rows, columns=DOC_COLS)
    if len(df):
        counted = events[(events["excluded_reason"] == "")].groupby("publication_id").size()
        actual = events.groupby("publication_id").size()
        df["n_events_counted"] = df["publication_id"].map(counted).fillna(0).astype(int)
        df["n_events_actual"] = df["publication_id"].map(actual).fillna(0).astype(int)
        df["n_events_match"] = df["n_events"].fillna(-1).astype(int) == df["n_events_actual"]
        dup_mask = df["publication_id"].duplicated(keep="first")
        df.loc[dup_mask, "excluded_reason"] = "duplicate_publication_row"
    else:
        df["n_events_counted"] = pd.Series(dtype=int)
        df["n_events_actual"] = pd.Series(dtype=int)
        df["n_events_match"] = pd.Series(dtype=bool)

    ev_pubs = set(events["publication_id"].dropna().astype("Int64")) if len(events) else set()
    doc_pubs = set(df["publication_id"].dropna().astype("Int64")) if len(df) else set()
    report = {
        "shards_found": sorted(files),
        "shards": shard_report,
        "n_doc_rows": int(len(df)),
        "n_unique_docs": int(len(doc_pubs)),
        "n_event_docs_without_doc_level": len(ev_pubs - doc_pubs),
        "n_doc_level_without_event": len(doc_pubs - ev_pubs),
        "n_events_count_mismatch": int((~df["n_events_match"]).sum()) if len(df) else 0,
        "by_doc_relevance": df["doc_relevance"].value_counts().to_dict() if len(df) else {},
    }
    return df[DOC_COLS], report


# ---------------------------------------------------------------- 主流程
def build(extract_dir: Path = EX, staged_dir: Path = STAGED,
          validate_dir: Path = VAL, documents: Path = DOCS) -> dict:
    """一键构建三张账本 + 报告；任意阶段缺输入都产出结构合法的空账本（幂等）。"""
    t0 = datetime.now(timezone.utc)
    staged_dir, validate_dir = Path(staged_dir), Path(validate_dir)
    staged_dir.mkdir(parents=True, exist_ok=True)
    validate_dir.mkdir(parents=True, exist_ok=True)
    extract_dir = Path(extract_dir)

    pool = load_pool(extract_dir)
    events, failures, ev_report = build_events(extract_dir, pool, documents)
    doc_level, doc_report = build_doc_level(extract_dir, events)
    facts = S.aggregate_facts(events) if len(events) else pd.DataFrame(columns=FACT_COLS)
    if len(facts):
        facts = facts[FACT_COLS]

    # ---- 去重口径：原始行数 vs fact 数（解决"跨篇转载重复计为多次部署"）
    def _type_counts(df: pd.DataFrame, col: str) -> dict:
        return df[col].value_counts().to_dict() if len(df) and col in df else {}

    adoption_rows = events[events["is_adoption_type"]] if len(events) else events
    adoption_facts = facts[facts["has_adoption"]] if len(facts) else facts
    dedupe = {
        "note": "部署类事件按 fact_key 去重后计数；原始行数保留以便审计，不得直接当独立采用数。",
        "adoption_rows_raw": int(len(adoption_rows)),
        "adoption_facts_dedup": int(len(adoption_facts)),
        "adoption_rows_within_facts": int(adoption_facts["n_evidence"].sum()) if len(adoption_facts) else 0,
        "by_event_type_rows": _type_counts(events, "event_type"),
        "by_event_type_facts": _type_counts(facts, "event_type_primary"),
        "n_facts": int(len(facts)),
        "n_rows": int(len(events)),
    }

    # ---- 接收方性质盘点（F2 只认 named 且 subject_role=adopter）
    reception = {}
    if len(events):
        ev = events[events["excluded_reason"] == ""]
        reception = {
            "by_class": ev["reception_class"].value_counts().to_dict(),
            "by_class_x_type": (ev.groupby(["reception_class", "event_type"]).size()
                                .reset_index(name="n").to_dict("records")),
            "adoption_named_external": int(((ev["reception_class"] == "named")
                                            & (ev["subject_role"] == "adopter")).sum()),
            "adoption_named_external_facts": int((facts["n_named_external_adoption_evidence"] > 0).sum()) if len(facts) else 0,
        }

    # ---- 落盘
    S.write_parquet_atomic(events, staged_dir / "events.parquet")
    S.write_parquet_atomic(doc_level, staged_dir / "doc_level.parquet")
    S.write_parquet_atomic(facts, staged_dir / "fact_ledger.parquet")
    fail_df = pd.DataFrame(failures, columns=["publication_id", "event_id", "project_id", "event_type",
                                              "source_file", "source_row", "quote_char_start",
                                              "quote_char_end", "evidence_quote", "detail",
                                              "excerpt_len", "fulltext_len", "fulltext_available"])
    fail_path = validate_dir / "recite_failures.csv"
    fail_df.to_csv(fail_path, index=False, encoding="utf-8", lineterminator="\n")

    t1 = datetime.now(timezone.utc)
    report = {
        "generated_at": t0.isoformat(timespec="seconds"),
        "spec_version": S.SPEC_VERSION,
        "extract_dir": str(extract_dir),
        "pool": {
            "n_docs": int(len(pool)),
            "with_body_excerpt": int(pool["body_excerpt"].notna().sum()) if len(pool) else 0,
            "n_truncated": int(pool["truncated"].fillna(False).astype(bool).sum()) if len(pool) else 0,
            "by_source": pool["pool_source"].value_counts().to_dict() if len(pool) else {},
        },
        "events": ev_report,
        "doc_level": doc_report,
        "dedupe": dedupe,
        "reception": reception,
        "outputs": {
            "events": str(staged_dir / "events.parquet"),
            "doc_level": str(staged_dir / "doc_level.parquet"),
            "fact_ledger": str(staged_dir / "fact_ledger.parquet"),
            "recite_failures": str(fail_path),
        },
        "source_hashes": {p.name: S.sha256_file(p) for p in S.shard_files(extract_dir, "events_shard").values()},
        "runtime_seconds": round((t1 - t0).total_seconds(), 2),
        "status": "empty_input" if not len(events) else "ok",
    }
    (validate_dir / "ledger_build_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report


def main() -> None:
    ap = argparse.ArgumentParser(description="构建统一事件账本（v1.1）")
    ap.add_argument("--extract-dir", default=str(EX))
    ap.add_argument("--staged-dir", default=str(STAGED))
    ap.add_argument("--validate-dir", default=str(VAL))
    ap.add_argument("--documents", default=str(DOCS))
    a = ap.parse_args()
    rep = build(Path(a.extract_dir), Path(a.staged_dir), Path(a.validate_dir), Path(a.documents))
    ev = rep["events"]
    print(json.dumps({
        "status": rep["status"],
        "shards_found": ev["shards_found"],
        "skipped_files": ev["skipped_files"],
        "n_rows": ev["n_rows_total"],
        "n_events_in_ledger": ev["n_events_in_ledger"],
        "citation_hit_rate": ev["citation_hit_rate"],
        "n_recite_failures": ev["n_recite_failures"],
        "doc_level_rows": rep["doc_level"]["n_doc_rows"],
        "n_facts": rep["dedupe"]["n_facts"],
        "runtime_seconds": rep["runtime_seconds"],
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
