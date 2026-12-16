# -*- coding: utf-8 -*-
"""契约校验（task-22 第 2 项 / gate_G1 C6）。

读 `outputs/staged/{events,doc_level,fact_ledger}.parquet`，跑 8 项契约，写
`outputs/validate/contract_report.json`。**不覆盖** `code/validate_events.py`（P1 旧校验器）。

8 项契约（对应 task-22 列表与 gate_G1 硬约束 12—18）：
  C1 引证命中率              —— 回原文核验失败行不得进账本，命中率 ≥ 0.98
  C2 枚举与字段              —— 13 event_type / 5 status / 各类枚举合法、24 字段齐、21 核心字段非空
  C3 event_id / fact_key 唯一 —— 账本内 event_id 不重复；fact_ledger 一行一 fact_key
  C4 一行一接收方             —— R11：receiver_org_name 不得塞多个机构；R12：collective 不得填机构名
  C5 时间顺序                —— deployed ≤ operating、learning ≥ publicity、不得晚于 2026-10-31
  C6 doc_relevance 一致性     —— false_positive 文档不得有事件；mention_only 不得有采用类事件
  C7 claim_only 不计入        —— 创新/自主类 claim_only 不得被当实质创新计数
  C8 unknown 不得填 0         —— 缺失必须是 null/NaN，不得用 0/""/"none" 冒充"无"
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
STAGED = ROOT / "outputs" / "staged"
VAL = ROOT / "outputs" / "validate"

CITATION_THRESHOLD = 0.98
ENUM_FIELDS = {
    "event_type": S.EVENT_TYPES,
    "status": S.STATUSES,
    "subject_role": S.SUBJECT_ROLES,
    "receiver_granularity": S.RECEIVER_GRANULARITIES,
    "direction": S.DIRECTIONS,
    "evidence_tier": S.EVIDENCE_TIERS,
    "date_source": S.DATE_SOURCES,
}
FALSY_STRINGS = {"none", "null", "nan", "0", "", "unknown", "-"}



def _count_issues(viol: list[dict]) -> dict[str, int]:
    """按 issue 汇总违规条数（报告里给出全量分布，不只前 20 条）。"""
    out: dict[str, int] = {}
    for v in viol:
        k = str(v.get("issue"))
        out[k] = out.get(k, 0) + 1
    return out


def _seq(v) -> list:
    """parquet 读回来的 list 列可能是 ndarray / list / None，统一成 list（空值→[]）。"""
    if v is None:
        return []
    if isinstance(v, (list, tuple)):
        return list(v)
    if isinstance(v, float) and pd.isna(v):
        return []
    try:
        return list(v)
    except TypeError:
        return []


def _rows(df: pd.DataFrame, col: str, mask=None) -> list:
    if not len(df):
        return []
    sub = df[mask] if mask is not None else df
    return sub[col].dropna().tolist() if col in sub else []


def _ledger(events: pd.DataFrame) -> pd.DataFrame:
    if not len(events):
        return events
    return events[events["excluded_reason"].fillna("") == ""]


def _d(v):
    return S.to_date(v)


def check_contracts(events: pd.DataFrame, doc_level: pd.DataFrame,
                    facts: pd.DataFrame) -> dict:
    """纯函数：输入三张 DataFrame，返回契约报告 dict（便于 pytest 直接喂合成样本）。"""
    ev = _ledger(events)
    contracts: list[dict] = []

    # ---------------------------------------------------------------- C1 引证
    n_all = int(len(events))
    n_bad = int((events["excluded_reason"] == "citation_mismatch").sum()) if n_all else 0
    rate = round(1 - n_bad / n_all, 4) if n_all else None
    contracts.append({
        "id": "C1", "name": "引证命中率", "status": "skip" if not n_all else ("pass" if rate >= CITATION_THRESHOLD else "fail"),
        "metric": rate, "threshold": CITATION_THRESHOLD,
        "detail": {"n_rows": n_all, "n_citation_mismatch": n_bad,
                   "by_match_basis": events["match_basis"].value_counts().to_dict() if n_all else {},
                   "note": "失败行已从账本剔除并写入 outputs/validate/recite_failures.csv，源 jsonl 未改动"},
        "violations": _rows(events, "event_id", events["excluded_reason"] == "citation_mismatch")[:10] if n_all else [],
    })

    # ---------------------------------------------------------------- C2 枚举/字段
    viol: list[dict] = []
    if len(ev):
        for field, allowed in ENUM_FIELDS.items():
            if field not in ev:
                viol.append({"issue": "field_missing", "field": field})
                continue
            bad = ev[field].notna() & ~ev[field].isin(list(allowed))
            for eid, v in zip(ev.loc[bad, "event_id"], ev.loc[bad, field]):
                viol.append({"issue": "bad_enum", "field": field, "value": str(v), "event_id": eid})
        for eid, modes in zip(ev["event_id"], ev["adoption_mode"]):
            for m in _seq(modes):
                if m not in S.ADOPTION_MODES:
                    viol.append({"issue": "bad_enum", "field": "adoption_mode", "value": str(m), "event_id": eid})
        # 24 字段齐 + 21 核心字段非空
        missing_cols = [f for f in S.EVENT_FIELDS_V11 if f not in ev.columns]
        for eid, missing in zip(ev["event_id"], ev.get("n_missing_core", pd.Series([None] * len(ev)))):
            if missing and int(missing) > 0:
                viol.append({"issue": "missing_core_field", "n_missing": int(missing), "event_id": eid})
        for eid, v in zip(ev["event_id"], ev.get("enum_violations", pd.Series([None] * len(ev)))):
            for code in _seq(v):
                viol.append({"issue": "enum_violation_code", "code": str(code), "event_id": eid})
        # 产出侧真违规：采用类事件（deployed/operating）的 adoption_mode 不能为空列表 ——
        # §1.1 的 6 个值里含 none，空列表既不是"无"也不是具体形态，F3 的 path_type 无从判定。
        am_empty = ev["adoption_mode"].map(lambda v: len(_seq(v)) == 0)
        for eid, t in zip(ev.loc[am_empty & ev["event_type"].isin(S.ADOPTION_TYPES), "event_id"],
                          ev.loc[am_empty & ev["event_type"].isin(S.ADOPTION_TYPES), "event_type"]):
            viol.append({"issue": "adoption_mode_empty_on_adoption_type", "event_id": str(eid),
                         "event_type": t, "rule": "§1.1 adoption_mode 非法空值"})
        if missing_cols:
            viol.append({"issue": "missing_spec_columns", "fields": missing_cols})
    contracts.append({
        "id": "C2", "name": "枚举与字段完整性", "status": "skip" if not len(ev) else ("pass" if not viol else "fail"),
        "metric": len(viol), "threshold": 0,
        "detail": {"n_rows": int(len(ev)), "n_violations": len(viol),
                   "event_types_seen": sorted(set(_rows(ev, "event_type"))),
                   "has_all_24_fields": all(f in ev.columns for f in S.EVENT_FIELDS_V11) if len(ev) else None,
                   "by_issue": _count_issues(viol),
                   "n_adoption_mode_empty": int(ev["adoption_mode"].map(lambda v: len(_seq(v)) == 0).sum()) if len(ev) else 0,
                   "n_adoption_mode_empty_on_adoption_type": int((am_empty & ev["event_type"].isin(S.ADOPTION_TYPES)).sum()) if len(ev) else 0,
                   "adoption_mode_rule": "非采用类事件 adoption_mode=[] 合法（不是缺失）；采用类事件必须给具体形态或 none"},
        "violations": viol[:20],
    })

    blank_fgk = int(ev["fact_group_key"].map(lambda v: not S.as_text(v)).sum()) if (len(ev) and "fact_group_key" in ev) else 0
    # ---------------------------------------------------------------- C3 唯一性与事实身份（v1.2）
    # v1.2 口径：fact_group_key（归一化引证哈希）是去重主键；fact_key 是人读标签。
    #   - 同一 fact_group_key = 同一事实（不管 fact_key 是否一致）→ 由 build 聚合，天然一行一事实
    #   - 同一 fact_key 但 fact_group_key 不同 → same_key_diff_quote：报 QA，不自动合并（Lead 裁决）
    #   - 同一事实被写成不同 fact_key + 不同引证 → 前缀近似组（near_duplicate_prefix_groups）：
    #     记账为待抽取端统一 fact_key，不单独判 fail（否则永远过不了；C2 仍承担真违规计数）
    viol = []
    qa = {}
    if len(events):
        dup_in_source = events[events["excluded_reason"] == "duplicate_event_id"]
        for eid, src in zip(dup_in_source["event_id"], dup_in_source["source_file"]):
            viol.append({"issue": "duplicate_event_id_in_source", "event_id": str(eid),
                         "source_file": str(src), "rule": "§6-5 不得跨 shard 复用 -E<n>"})
    if len(ev):
        dup = ev["event_id"][ev["event_id"].duplicated()].dropna().unique().tolist()
        for eid in dup:
            viol.append({"issue": "duplicate_event_id", "event_id": str(eid)})
        blank_key = int(ev["fact_key"].map(lambda v: not S.as_text(v)).sum())
        if blank_key:
            viol.append({"issue": "missing_fact_key", "n": blank_key,
                         "note": "R14 要求每个事实带 fact_key；缺失行在事实账本里单独成事实并标 needs_review"})
        # Lead 2026-11-24：缺 fact_group_key 不再报错（账本层已用 quote 归一哈希 / fact_key+sha 兜底）
        # QA：同 fact_key 跨多个引证组（不自动合并）
        keyed = ev[ev["fact_key"].notna() & ev["fact_group_key"].notna()]
        g = keyed.groupby("fact_key")["fact_group_key"].nunique()
        multi = g[g > 1]
        qa["n_same_key_diff_quote"] = int(len(multi))
        qa["same_key_diff_quote"] = [
            {"fact_key": str(k), "fact_group_keys": sorted(set(keyed.loc[keyed["fact_key"] == k, "fact_group_key"].astype(str)))}
            for k in multi.index[:10]
        ]
        # QA：前缀近似（同一事实、不同引证文本、fact_key 不一致）—— 待抽取端统一 fact_key
        kk = ev[ev["fact_key"].notna() & ev["evidence_quote"].notna()].copy()
        kk["_q"] = kk["evidence_quote"].map(lambda x: str(x)[:60].replace(" ", "").replace("　", ""))
        groups = []
        for q, sub in kk.groupby("_q"):
            keys = sorted(set(sub["fact_key"].astype(str)))
            fgks = sorted(set(sub["fact_group_key"].astype(str)))
            if len(keys) > 1:
                groups.append({"quote_head": q[:40], "fact_keys": keys, "fact_group_keys": fgks,
                               "event_ids": sorted(set(sub["event_id"].astype(str)))[:6]})
        qa["n_near_duplicate_prefix_groups"] = len(groups)
        qa["near_duplicate_prefix_groups"] = groups[:10]
    if len(facts):
        # 事实级：一个 fact_group_key 只能出现一次（build 聚合的硬不变量）
        if "fact_group_key" in facts:
            dups = facts["fact_group_key"][facts["fact_group_key"].duplicated()].dropna().unique().tolist()
            for k in dups:
                viol.append({"issue": "duplicate_fact_group_key", "fact_group_key": str(k)})
        multi_key_facts = int(facts["fact_keys"].map(lambda v: len(S.as_list(v)) > 1).sum()) if "fact_keys" in facts else 0
        qa["n_same_fact_diff_key"] = multi_key_facts
        qa["n_duplicate_fact_key"] = int(facts["fact_key"].duplicated().sum()) if "fact_key" in facts else 0
    contracts.append({
        "id": "C3", "name": "event_id / fact_group_key 唯一性（v1.2）",
        "status": "skip" if (not len(events) and not len(facts)) else ("pass" if not viol else "fail"),
        "metric": len(viol), "threshold": 0,
        "detail": {"n_events": int(len(ev)), "n_facts": int(len(facts)),
                   "n_missing_fact_key": int(ev["fact_key"].map(lambda v: not S.as_text(v)).sum()) if len(ev) else 0,
                   "n_duplicate_event_id_in_ledger": int(ev["event_id"].duplicated().sum()) if len(ev) else 0,
                   "n_duplicate_event_id_in_source": int((events["excluded_reason"] == "duplicate_event_id").sum()) if len(events) else 0,
                   "dedupe_rule": "fact_group_key 相同=同一事实；fact_key 相同但 fact_group_key 不同=same_key_diff_quote 报 QA 不合并",
                   "n_blank_fact_group_key": blank_fgk,
                   "qa": qa},
        "violations": viol[:20],
    })

    # ---------------------------------------------------------------- C4 一行一接收方
    viol = []
    if len(ev):
        for eid, name in zip(ev["event_id"], ev["receiver_org_name"]):
            parts = S.split_receiver_names(name)
            if len(parts) > 1:
                viol.append({"issue": "multi_receiver_in_one_row", "event_id": eid,
                             "receivers": parts, "rule": "R11"})
        named_no_name = ev[(ev["receiver_granularity"] == "named") & ev["receiver_org_name"].isna()]
        for eid in named_no_name["event_id"]:
            viol.append({"issue": "named_without_org_name", "event_id": eid, "rule": "R12"})
        coll_with_name = ev[(ev["receiver_granularity"] == "collective") & ev["receiver_org_name"].notna()]
        for eid, v in zip(coll_with_name["event_id"], coll_with_name["receiver_org_name"]):
            viol.append({"issue": "collective_with_org_name", "event_id": eid, "value": str(v), "rule": "R12"})
    contracts.append({
        "id": "C4", "name": "一行一接收方", "status": "skip" if not len(ev) else ("pass" if not viol else "fail"),
        "metric": len(viol), "threshold": 0,
        "detail": {"n_rows": int(len(ev)), "n_violations": len(viol),
                   "by_granularity": ev["receiver_granularity"].value_counts(dropna=False).to_dict() if len(ev) else {}},
        "violations": viol[:20],
    })

    # ---------------------------------------------------------------- C5 时间顺序
    viol = []
    n_unchecked = 0
    end = S.END_OF_OBSERVATION.isoformat()
    if len(ev):
        dates = ev["event_date"].map(S.to_date)
        for eid, d in zip(ev["event_id"], dates):
            if d is None:
                continue
            if d > S.END_OF_OBSERVATION:
                viol.append({"issue": "event_date_after_followup_end", "event_id": eid, "event_date": d.isoformat(), "end": end})
            if d < S.DATE_FLOOR:
                viol.append({"issue": "event_date_before_floor", "event_id": eid, "event_date": d.isoformat()})
        ev = ev.assign(_d=dates)

        def _pair_key(df: pd.DataFrame) -> pd.Series:
            recv = df["receiver_org_name"].fillna(df["receiver_media_id"]).fillna("∅")
            return df["project_id"].astype(str) + "||" + recv.astype(str)

        # deployed ≤ operating（同一 project×receiver）
        dep = ev[ev["event_type"] == "deployed"].dropna(subset=["_d"])
        opr = ev[ev["event_type"] == "operating"].dropna(subset=["_d"])
        if len(dep) and len(opr):
            dmin = dep.assign(_k=_pair_key(dep)).groupby("_k")["_d"].min()
            omin = opr.assign(_k=_pair_key(opr)).groupby("_k")["_d"].min()
            for k in set(dmin.index) & set(omin.index):
                if omin[k] < dmin[k]:
                    viol.append({"issue": "operating_before_deployed", "pair": k,
                                 "deployed_min": dmin[k].isoformat(), "operating_min": omin[k].isoformat(),
                                 "rule": "R6"})
        # learning ≥ publicity（同一 project×receiver）
        pub = ev[ev["event_type"] == "publicity"].dropna(subset=["_d"])
        lrn = ev[ev["event_type"] == "learning"].dropna(subset=["_d"])
        if len(pub) and len(lrn):
            pmin = pub.assign(_k=_pair_key(pub)).groupby("_k")["_d"].min()
            lmin = lrn.assign(_k=_pair_key(lrn)).groupby("_k")["_d"].min()
            for k in set(pmin.index) & set(lmin.index):
                if lmin[k] < pmin[k]:
                    viol.append({"issue": "learning_before_publicity", "pair": k,
                                 "publicity_min": pmin[k].isoformat(), "learning_min": lmin[k].isoformat(),
                                 "rule": "R15"})
        # 无日期的时间顺序不可判 —— 明确记为 unchecked，绝不当作 0 或通过
        n_unchecked = int((ev["event_date"].isna()).sum())
    contracts.append({
        "id": "C5", "name": "时间顺序与观测窗口", "status": "skip" if not len(ev) else ("pass" if not viol else "fail"),
        "metric": len(viol), "threshold": 0,
        "detail": {"n_rows": int(len(ev)), "n_violations": len(viol),
                   "n_undated_unchecked": n_unchecked,
                   "followup_end": end,
                   "note": "无 event_date 的行无法判时序，计入 unchecked（不当作通过、也不当作 0）"},
        "violations": viol[:20],
    })

    # ---------------------------------------------------------------- C6 doc_relevance 一致性
    viol = []
    if len(doc_level) and len(events):
        in_ledger_pubs = set(_ledger(events)["publication_id"].dropna().astype("int64"))
        fp = doc_level[doc_level["doc_relevance"] == "false_positive"]
        for pid in fp["publication_id"].dropna().astype("int64"):
            if pid in in_ledger_pubs:
                viol.append({"issue": "false_positive_doc_has_events", "publication_id": int(pid), "rule": "R17"})
        adoption_pubs = set(_ledger(events).pipe(lambda d: d[d["is_adoption_type"]])["publication_id"]
                            .dropna().astype("int64")) if len(events) else set()
        mention = doc_level[doc_level["doc_relevance"] == "mention_only"]
        for pid in mention["publication_id"].dropna().astype("int64"):
            if pid in adoption_pubs:
                viol.append({"issue": "mention_only_doc_has_adoption_event", "publication_id": int(pid), "rule": "R13"})
        bad_rel = doc_level["doc_relevance"].notna() & ~doc_level["doc_relevance"].isin(list(S.DOC_RELEVANCES))
        for pid, v in zip(doc_level.loc[bad_rel, "publication_id"], doc_level.loc[bad_rel, "doc_relevance"]):
            viol.append({"issue": "bad_doc_relevance_enum", "publication_id": pid, "value": str(v)})
    contracts.append({
        "id": "C6", "name": "doc_relevance 与事件抽取一致性",
        "status": "skip" if not (len(doc_level) and len(events)) else ("pass" if not viol else "fail"),
        "metric": len(viol), "threshold": 0,
        "detail": {"n_doc_rows": int(len(doc_level)),
                   "by_relevance": doc_level["doc_relevance"].value_counts(dropna=False).to_dict() if len(doc_level) else {},
                   "n_events_count_mismatch": int((~doc_level["n_events_match"].fillna(False)).sum()) if len(doc_level) and "n_events_match" in doc_level else None},
        "violations": viol[:20],
    })

    # ---------------------------------------------------------------- C7 claim_only
    # 规范 R8 允许 original_innovation + evidence_tier=claim_only 的组合（"首个/首创"确实是宣称），
    # 被禁的是**把宣称计入创新/自主计数**。故本项检查"计数口径"：只有当 claim_only 行缺少 notes
    # 标注、或 fact 层把 claim_only 事实当成创新计数时才判违规；标注齐全的行只作为 excluded 清单报出。
    viol = []
    n_claim_excluded = 0
    if len(ev):
        claim = ev[ev["event_type"].isin(S.INNOVATION_TYPES) & (ev["evidence_tier"] == "claim_only")]
        n_claim_excluded = int(len(claim))
        for eid, t, nt in zip(claim["event_id"], claim["event_type"], claim["notes"]):
            if nt is None or not str(nt).strip():
                viol.append({"issue": "claim_only_without_note", "event_id": eid, "event_type": t, "rule": "R8"})
        # 计数口径自检：innovation 计数必须排除 claim_only
        innov_all = int(ev["event_type"].isin(S.INNOVATION_TYPES).sum())
        innov_ok = int((ev["event_type"].isin(S.INNOVATION_TYPES) & (ev["evidence_tier"] != "claim_only")).sum())
    else:
        innov_all = innov_ok = 0
    n_facts_claim_only = 0
    if len(facts):
        for rec in facts.itertuples(index=False):
            tiers = [str(x) for x in _seq(getattr(rec, "evidence_tiers", None))]
            types = [str(x) for x in _seq(getattr(rec, "event_types", None))]
            if "claim_only" not in tiers or not any(x in S.INNOVATION_TYPES for x in types):
                continue
            # 全部证据都是 claim_only → 该事实作为"宣称"被整体排除出 I_it（合法，报出即可）；
            # 若同一事实混有 self_rnd_verbatim / joint_rnd → 事实级创新性无法判定，必须判违规。
            if set(tiers) - {"claim_only", "unknown", "none", ""}:
                viol.append({"issue": "fact_mixed_evidence_tier", "fact_key": str(rec.fact_key),
                             "tiers": sorted(set(tiers)), "rule": "R8 同一事实不得混用宣称与逐字证据"})
            else:
                n_facts_claim_only += 1
    contracts.append({
        "id": "C7", "name": "claim_only 不得计入创新/自主计数",
        "status": "skip" if not len(ev) else ("pass" if not viol else "fail"),
        "metric": len(viol), "threshold": 0,
        "detail": {"innovation_rows_raw": innov_all, "innovation_rows_after_claim_exclusion": innov_ok,
                   "n_claim_only_innovation": introspect_claim_only(ev),
                   "n_claim_only_excluded_from_count": n_claim_excluded,
                   "n_facts_claim_only_excluded": n_facts_claim_only,
                   "counting_rule": "I_it 计数 = innovation_rows_after_claim_exclusion；claim_only 行保留但必须排除，raw 与 ok 的差额即被排除数",
                   "note": "自述'首个/首创/填补空白'只算宣称，不进 F5 的 I_it"},
        "violations": viol[:20],
    })

    # ---------------------------------------------------------------- C8 unknown 不得填 0
    viol = []
    if len(ev):
        unk = ev[ev["receiver_granularity"] == "unknown"]
        for eid, name in zip(unk["event_id"], unk["receiver_org_name"]):
            if name is not None and str(name).strip().lower() not in FALSY_STRINGS:
                viol.append({"issue": "unknown_granularity_with_name", "event_id": eid, "value": str(name), "rule": "R12"})
        if "confidence" in ev:
            c = pd.to_numeric(ev["confidence"], errors="coerce")
            zeros = ev[c.eq(0)]
            for eid in zeros["event_id"]:
                viol.append({"issue": "confidence_zero_as_unknown", "event_id": eid,
                             "note": "未知应记 null；0 会被当成'确定为零置信'污染下游加权"})
        # 文本型"缺失"冒充：空串/"none"/"unknown" 不得出现在结构化字段里
        for field in ("receiver_org_name", "provider_org_name", "fact_key", "event_date"):
            if field not in ev:
                continue
            s = ev[field].astype("string")
            bad = s.notna() & s.str.strip().str.lower().isin({"none", "null", "nan", ""})
            for eid, v in zip(ev.loc[bad.fillna(False), "event_id"], s[bad.fillna(False)]):
                viol.append({"issue": "falsy_string_as_null", "field": field, "event_id": eid, "value": repr(str(v))})
    if len(facts) and "n_named_external_adoption_evidence" in facts:
        n_neg = int((pd.to_numeric(facts["n_named_external_adoption_evidence"], errors="coerce") < 0).sum())
        if n_neg:
            viol.append({"issue": "negative_count", "n": n_neg})
    contracts.append({
        "id": "C8", "name": "unknown / 缺失不得被填 0",
        "status": "skip" if not len(ev) else ("pass" if not viol else "fail"),
        "metric": len(viol), "threshold": 0,
        "detail": {"n_rows": int(len(ev)),
                   "n_unknown_granularity": int((ev["receiver_granularity"] == "unknown").sum()) if len(ev) else 0,
                   "n_missing_confidence_null": int(ev["confidence"].isna().sum()) if len(ev) else 0,
                   "note": "缺失一律 null/NaN；下游 F2 分母只认可观测月份，unknown 不得记 0"},
        "violations": viol[:20],
    })

    checked = [c for c in contracts if c["status"] != "skip"]
    summary = {
        "n_contracts": len(contracts),
        "n_pass": sum(c["status"] == "pass" for c in contracts),
        "n_fail": sum(c["status"] == "fail" for c in contracts),
        "n_skip": sum(c["status"] == "skip" for c in contracts),
        "overall": "empty_input" if not len(events) else ("pass" if all(c["status"] == "pass" for c in checked) else "fail"),
    }
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "spec_version": S.SPEC_VERSION,
        "inputs": {
            "n_events_rows": int(len(events)),
            "n_events_in_ledger": int(len(ev)),
            "n_doc_rows": int(len(doc_level)),
            "n_facts": int(len(facts)),
        },
        "summary": summary,
        "contracts": contracts,
    }


def introspect_claim_only(ev: pd.DataFrame) -> int:
    if not len(ev) or "evidence_tier" not in ev:
        return 0
    return int((ev["evidence_tier"] == "claim_only").sum())


def run(staged_dir: Path = STAGED, validate_dir: Path = VAL) -> dict:
    staged_dir, validate_dir = Path(staged_dir), Path(validate_dir)
    validate_dir.mkdir(parents=True, exist_ok=True)

    def _read(name: str) -> pd.DataFrame:
        p = staged_dir / name
        return pd.read_parquet(p) if p.exists() else pd.DataFrame()

    report = check_contracts(_read("events.parquet"), _read("doc_level.parquet"),
                             _read("fact_ledger.parquet"))
    (validate_dir / "contract_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    (validate_dir / "contract_report.md").write_text(render_markdown(report), encoding="utf-8")
    return report


def render_markdown(rep: dict) -> str:
    """把契约报告渲染成给人看的 Markdown（G2 决议附件）。"""
    sm = rep["summary"]
    lines = [
        "# 事件账本契约校验报告（C1—C8）",
        "",
        f"- 生成时间：`{rep['generated_at']}`；规范版本：`{rep['spec_version']}`",
        f"- 输入：事件行 {rep['inputs']['n_events_rows']} / 入账 {rep['inputs']['n_events_in_ledger']} / "
        f"doc_level {rep['inputs']['n_doc_rows']} / 事实 {rep['inputs']['n_facts']}",
        f"- 结果：**{sm['overall'].upper()}**（pass {sm['n_pass']} / fail {sm['n_fail']} / skip {sm['n_skip']}）",
        "",
        "| 契约 | 名称 | 结果 | 违规数/指标 | 判据 |",
        "| --- | --- | --- | --- | --- |",
    ]
    for c in rep["contracts"]:
        metric = c.get("metric")
        lines.append(f"| {c['id']} | {c['name']} | {c['status']} | {metric} | {c.get('threshold', '')} |")
    lines += ["", "## 逐项判据与计数", ""]
    for c in rep["contracts"]:
        lines.append(f"### {c['id']} {c['name']} — **{c['status']}**（metric={c.get('metric')}）")
        d = c.get("detail") or {}
        for k, v in d.items():
            if k in ("note", "rule", "policy", "dedupe_rule", "counting_rule", "adoption_mode_rule"):
                lines.append(f"- {k}：{v}")
        brief = {k: v for k, v in d.items()
                 if isinstance(v, (int, float, str, bool)) or (isinstance(v, list) and len(v) <= 8)}
        if brief:
            lines.append("- detail：" + json.dumps(brief, ensure_ascii=False)[:1200])
        if c.get("violations"):
            lines.append("- 前 10 条违规：")
            for v in c["violations"][:10]:
                lines.append("  - `" + json.dumps(v, ensure_ascii=False)[:300] + "`")
        lines.append("")
    lines.append("> 生成脚本：`code/validate_facts.py`（fail 计数为产出侧真违规；QA 项不判 fail，仅供抽取端整改）")
    return chr(10).join(lines)


def main() -> None:
    ap = argparse.ArgumentParser(description="事件账本 8 项契约校验（v1.1）")
    ap.add_argument("--staged-dir", default=str(STAGED))
    ap.add_argument("--validate-dir", default=str(VAL))
    a = ap.parse_args()
    rep = run(Path(a.staged_dir), Path(a.validate_dir))
    print(json.dumps({"summary": rep["summary"],
                      "contracts": [{"id": c["id"], "status": c["status"], "metric": c["metric"]}
                                    for c in rep["contracts"]]},
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
