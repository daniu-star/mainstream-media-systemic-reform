# -*- coding: utf-8 -*-
"""EXTRACTION_SPEC v1.1 的 schema、枚举与共用工具（供 build_ledger / validate_facts / track_events_v2 / 测试共用）。

设计原则（对应 gate_G1 C6 与 task-22）：
1. 枚举值只认 v1.1 §1.1 冻结值，不猜、不映射同义词 —— 越界一律记 `enum_violations`，绝不静默改写；
2. `unknown` 不得被填成 0 / "" / "0" / False —— 归一化时只把 None/空串视为缺失，0 是"有值且为 0"；
3. 引证核验优先用抽取时可见的正文（excerpt），失败再取全文（v1.1 §4 要求截断文档回主库）——
   两种基底都记下来（`match_basis`），不假定偏移以哪一种为准；
4. 本模块不写任何输出文件，纯函数 + 只读 IO，便于 pytest 直接调用。
"""
from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

# ---------------------------------------------------------------- 版本与枚举
SPEC_VERSION = "v1.1"

EVENT_TYPES = (
    "publicity", "learning", "intent", "signed", "deployed", "operating",
    "self_configured", "independent_redevelopment", "original_innovation",
    "onward_supply", "ended", "institutional_establishment", "product_launch",
)
EVENT_SUBTYPES = ("system_launch", "function_online", "platform_access", "infrastructure", "other")
STATUSES = ("planned", "reported_occurring", "reported_completed", "explicit_negative", "unknown")
SUBJECT_ROLES = ("applicant_self", "adopter", "provider", "third_party", "unclear")
RECEIVER_GRANULARITIES = ("named", "collective", "unknown")
DIRECTIONS = ("provider_to_receiver", "receiver_to_provider", "joint", "unclear")
ADOPTION_MODES = ("full_system", "module", "content_cooperation", "training", "consulting", "none")
EVIDENCE_TIERS = ("self_rnd_verbatim", "joint_rnd", "claim_only", "unknown")
DATE_SOURCES = ("body", "title", "publish_date_fallback", "inferred_from_context", "none")
DOC_RELEVANCES = ("about_project", "mention_only", "partial", "false_positive")

# v1.1 §1 的 24 个字段（顺序固定）
EVENT_FIELDS_V11 = (
    "event_id", "publication_id", "project_id", "event_type", "event_subtype",
    "status", "subject_role", "receiver_org_name", "receiver_media_id",
    "receiver_granularity", "provider_org_name", "direction", "adoption_mode",
    "evidence_tier", "event_date", "date_source", "date_range", "evidence_quote",
    "quote_char_start", "quote_char_end", "fact_key", "dup_group_id",
    "confidence", "notes",
)
# task-22 的"强制 21 字段" = 24 字段减去 3 个"按需为 null"的字段
OPTIONAL_FIELDS = ("event_subtype", "date_range", "evidence_tier")
CORE_FIELDS = tuple(f for f in EVENT_FIELDS_V11 if f not in OPTIONAL_FIELDS)  # 21
assert len(EVENT_FIELDS_V11) == 24 and len(CORE_FIELDS) == 21

DOC_LEVEL_FIELDS = (
    "publication_id", "projects_mentioned", "doc_relevance", "relevance_reason",
    "is_duplicate_reprint", "dup_group_id", "has_adoption_language", "n_events",
)

# 创新/自主类事件：`evidence_tier=claim_only` 不得计入（gate_G1 硬约束 14）
INNOVATION_TYPES = ("original_innovation", "independent_redevelopment", "self_configured")
# 采用类事件：F2 阶梯的"已采用"端
ADOPTION_TYPES = ("deployed", "operating")

END_OF_OBSERVATION = date(2026, 10, 31)  # F1/F2 右截尾
DATE_FLOOR = date(2000, 1, 1)

# v1.2（Lead 2026-11-24 裁决）：fact_group_key = 归一化引证哈希，作为去重兜底键。
# 去重优先级：fact_group_key 相同 => 同一事实（不管 fact_key 是否一致）；
#             fact_key 相同但 fact_group_key 不同 => 标 same_key_diff_quote 报 QA，不自动合并。
LEDGER_SCHEMA_VERSION = "v1.2"
FACT_GROUP_KEY_LEN = 12

RECEIVER_SPLIT_RE = re.compile(r"[、，,；;/／|]|以及|及(?=[\u4e00-\u9fa5]{2,})|和(?=[\u4e00-\u9fa5]{2,})")


# ---------------------------------------------------------------- 基础工具
def load_jsonl(path: Path) -> list[dict]:
    """读 JSONL；坏行不抛异常，返回 (rows, bad_lines) 由调用方决定。"""
    rows: list[dict] = []
    if not Path(path).exists():
        return rows
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict):
            rows.append(obj)
    return rows


def load_jsonl_strict(path: Path) -> tuple[list[dict], list[dict]]:
    """读 JSONL 并返回坏行明细（行号 + 错误），供 build 报告记录。"""
    rows: list[dict] = []
    bad: list[dict] = []
    p = Path(path)
    if not p.exists():
        return rows, bad
    for i, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
        s = line.strip()
        if not s:
            continue
        try:
            obj = json.loads(s)
        except json.JSONDecodeError as exc:
            bad.append({"line": i, "error": str(exc)[:120], "raw_head": s[:80]})
            continue
        if not isinstance(obj, dict):
            bad.append({"line": i, "error": "not_a_json_object", "raw_head": s[:80]})
            continue
        rows.append(obj)
    return rows, bad


def shard_files(directory: Path, prefix: str) -> dict[int, Path]:
    """发现 `<prefix><N>.jsonl`（非递归，故 `_p1_pilot/` 里的旧版不会被误读）。"""
    out: dict[int, Path] = {}
    directory = Path(directory)
    if not directory.exists():
        return out
    pat = re.compile(rf"^{re.escape(prefix)}(\d+)\.jsonl$")
    for p in sorted(directory.iterdir()):
        if not p.is_file():
            continue
        m = pat.match(p.name)
        if m:
            out[int(m.group(1))] = p
    return out


def classify_schema_version(rows: list[dict]) -> str:
    """判定一个 events shard 文件属于 v1.1 还是遗留 v1。

    v1.1 必带 `fact_key` 与 `subject_role`（v1 两者皆无）。混排视为 unknown。
    """
    if not rows:
        return "empty"
    n_new = sum(1 for r in rows if "fact_key" in r and "subject_role" in r)
    if n_new == len(rows):
        return "v1.1"
    if n_new == 0:
        return "v1"
    return "mixed"


def classify_doc_level_version(rows: list[dict]) -> str:
    """判定 doc_level shard 版本：v1.1 的 8 字段含 `doc_relevance`（events 才有 fact_key）。"""
    if not rows:
        return "empty"
    n_new = sum(1 for r in rows if "doc_relevance" in r)
    if n_new == len(rows):
        return "v1.1"
    if n_new == 0:
        return "v1"
    return "mixed"


def as_text(v):
    if v is None:
        return None
    if isinstance(v, str):
        s = v.strip()
        return s or None
    return str(v).strip()


def as_int(v):
    if isinstance(v, bool):
        return None
    if isinstance(v, int):
        return v
    if isinstance(v, float) and float(v).is_integer():
        return int(v)
    if isinstance(v, str) and re.fullmatch(r"-?\d+", v.strip()):
        return int(v.strip())
    return None


def as_float(v):
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    if isinstance(v, str):
        try:
            return float(v.strip())
        except ValueError:
            return None
    return None


def as_list(v) -> list:
    if v is None:
        return []
    # parquet 读回的 list 列是 ndarray：必须先按"数组"展开，否则会得到 [ndarray] 这种不可哈希元素
    if isinstance(v, np.ndarray):
        return [x for x in v.tolist()]
    if isinstance(v, (list, tuple)):
        return [x for x in v]
    if isinstance(v, str):
        s = v.strip()
        if not s:
            return []
        if s.startswith("["):
            try:
                parsed = json.loads(s)
                return list(parsed) if isinstance(parsed, list) else [parsed]
            except json.JSONDecodeError:
                return [s]
        return [x.strip() for x in RECEIVER_SPLIT_RE.split(s) if x.strip()]
    return [v]


def to_date(v) -> date | None:
    """严格解析 ISO 日期；接受 YYYY-MM（按月初，只在日期缺失时用于排序，不回填 event_date）。"""
    if v is None or isinstance(v, bool):
        return None
    s = str(v).strip()
    if not s:
        return None
    if re.fullmatch(r"\d{4}-\d{2}", s):
        s += "-01"
    try:
        return date.fromisoformat(s[:10])
    except ValueError:
        return None


def month_of(v) -> str | None:
    d = to_date(v)
    return f"{d.year:04d}-{d.month:02d}" if d else None


def split_receiver_names(name) -> list[str]:
    """拆多接收方（R11：一条证据多个接收方须拆行；这里只用于"是否被塞进单行"的检测）。"""
    s = as_text(name)
    if not s:
        return []
    return [x for x in RECEIVER_SPLIT_RE.split(s) if x and x.strip()]


def normalize_fact_key(v) -> str | None:
    s = as_text(v)
    if not s:
        return None
    s = re.sub(r"\s+", "", s).lower()
    return s or None


_PUNCT_DROP = set("，。、；：！？\"'“”‘’（）()《》〈〉【】[]{}·—…-_,.;:!?|/")


def normalize_for_hash(text) -> str | None:
    """引证哈希的规范化：NFKC → lower → 去空白 → 去 `_PUNCT_DROP` 标点。

    与 v1.2 §1.2 R14 的口径一致；`quote_group_key` 与 `derive_dup_group_id` 共用，
    保证"同一段原文"在任何 shard/任何写法下落到同一哈希。
    """
    s = as_text(text)
    if not s:
        return None
    s = unicodedata.normalize("NFKC", s).lower()
    s = "".join(ch for ch in s if not ch.isspace() and ch not in _PUNCT_DROP)
    return s or None


def quote_group_key(quote) -> str | None:
    """归一化引证哈希（sha1 前 12 位），v1.2 的 fact_group_key。

    用途：同一段原文被不同 shard 抽成不同 fact_key 时仍能识别为同一事实（R14 的兜底）。
    """
    s = normalize_for_hash(quote)
    if not s:
        return None
    return hashlib.sha1(s.encode("utf-8")).hexdigest()[:FACT_GROUP_KEY_LEN]


def derive_dup_group_id(quote) -> str | None:
    """重复簇 ID：`sha1(normalize(quote))[:12]`（Lead 2026-11-24 指定，口径同上）。

    与 pool 的 `dup_group_id`（文档 content_sha256 前 12 位）不同：这里是**事实/引证级**
    的重复簇，用于把"同一段原文被多篇转载"归到一组。
    """
    return quote_group_key(quote)


def fallback_group_key(fact_key, event_id: str) -> str:
    """既无引证、也无显式 fact_group_key 时的兜底分组键（绝不丢行）。"""
    base = as_text(fact_key) or as_text(event_id) or "unknown"
    return hashlib.sha1(("fk:" + base).encode("utf-8")).hexdigest()[:FACT_GROUP_KEY_LEN]


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


# ---------------------------------------------------------------- 归一化
def normalize_event(raw: dict, source_file: str = "", source_row: int = 0) -> tuple[dict, list[str], list[str]]:
    """把一行原始事件归一成 v1.1 的 24 字段 + 审计列。

    返回 (record, missing_core_fields, enum_violation_codes)。
    - 只做类型归一（str/int/float/list），**不改语义、不映射枚举同义词**；
    - 枚举越界记 code，由调用方决定是否 fail，但值原样保留在 `*_raw` 之外的规范列里。
    """
    rec: dict = {}
    missing: list[str] = []
    viol: list[str] = []

    for f in EVENT_FIELDS_V11:
        if f in ("publication_id", "quote_char_start", "quote_char_end"):
            rec[f] = as_int(raw.get(f))
        elif f == "confidence":
            rec[f] = as_float(raw.get(f))
        elif f == "adoption_mode":
            rec[f] = [as_text(a) for a in as_list(raw.get(f)) if as_text(a)]
        elif f == "date_range":
            rng = as_list(raw.get(f))
            rec[f] = [as_text(x) for x in rng if as_text(x)] or None
        else:
            rec[f] = as_text(raw.get(f))

    # 字符串枚举统一小写（大小写不敏感视为同一值，不做同义映射）
    for f in ("event_type", "event_subtype", "status", "subject_role",
              "receiver_granularity", "direction", "evidence_tier", "date_source"):
        if isinstance(rec.get(f), str):
            rec[f] = rec[f].lower()

    # 必填核心字段缺失（21 字段里除 confidence/notes 等允许 null 者，见 CORE_NULLABLE）
    for f in CORE_FIELDS:
        if f in CORE_NULLABLE:
            continue
        # 只把"None / 空串"视为缺失：空列表是合法值（非采用类事件的 adoption_mode=[]），
        # 旧写法 `in (None, "", [], {})` 是相等比较，会把每一行都判成缺失（C2 假阳性 89 条的根因）。
        v = rec.get(f)
        if v is None or (isinstance(v, str) and not v.strip()):
            missing.append(f)

    # 枚举校验（越界只记录，不静默改写）
    def _bad(field: str, allowed) -> None:
        v = rec.get(field)
        if v is not None and v not in allowed:
            viol.append(f"{field}={v}")

    _bad("event_type", EVENT_TYPES)
    _bad("status", STATUSES)
    _bad("subject_role", SUBJECT_ROLES)
    _bad("receiver_granularity", RECEIVER_GRANULARITIES)
    _bad("direction", DIRECTIONS)
    _bad("evidence_tier", EVIDENCE_TIERS)
    _bad("date_source", DATE_SOURCES)
    _bad("event_subtype", EVENT_SUBTYPES)
    for a in rec.get("adoption_mode") or []:
        if a not in ADOPTION_MODES:
            viol.append(f"adoption_mode={a}")

    # 结构与语义的弱一致性（不进 enum 计数，进入 warnings）
    if rec.get("event_type") in ADOPTION_TYPES and rec.get("event_subtype") is None:
        viol.append("event_subtype_missing_for_adoption_type")
    if rec.get("event_type") not in ADOPTION_TYPES and rec.get("event_subtype") is not None:
        viol.append("event_subtype_set_on_non_adoption_type")
    if rec.get("event_type") in INNOVATION_TYPES and rec.get("evidence_tier") is None:
        viol.append("evidence_tier_missing_for_innovation_type")

    # v1.2：事实分组键（抽取端可显式填；未填则由账本层按归一化引证派生）
    fgk = as_text(raw.get("fact_group_key"))
    if fgk:
        fgk = fgk.strip().lower()
        if len(fgk) > FACT_GROUP_KEY_LEN:  # 允许签名式长哈希，截断到约定长度
            fgk = fgk[:FACT_GROUP_KEY_LEN]
    else:
        fgk = quote_group_key(rec.get("evidence_quote"))
    if not fgk:
        # Lead 2026-11-24：缺 fact_group_key 的行不得报错，用 fact_key + sha 兜底
        fgk = fallback_group_key(rec.get("fact_key"), rec.get("event_id"))
    rec["fact_group_key"] = fgk

    # dup_group_id：确定性派生 sha1(normalize(quote))[:12]（缺引证才退回源值），
    # 与 pool 的文档级 content_sha256 分开，便于 F1/F2 做"同文转载"敏感性。
    raw_dup = as_text(raw.get("dup_group_id"))
    rec["dup_group_id_source"] = raw_dup
    rec["dup_group_id"] = derive_dup_group_id(rec.get("evidence_quote")) or raw_dup

    rec["confidence"] = rec.get("confidence")
    rec["_source_file"] = source_file
    rec["_source_row"] = source_row
    rec["_schema_version"] = SPEC_VERSION
    return rec, missing, viol


# 允许为 null 的核心字段（其余 21 字段缺失即违反字段契约）
CORE_NULLABLE = {
    "event_date",          # 允许 null（v1.1 R15：快照/无日期）
    "date_source",         # 允许 null 仅当 event_date 为 null；不填时下游按 none 处理
    "receiver_org_name",   # collective / unclear 时必须 null（R12/R10）
    "receiver_media_id",   # 常缺
    "provider_org_name",   # R10 允许 null
    "direction",           # 允许 null（按 unclear 解释，但不算缺失）
    "notes",               # 可空
    "fact_key",            # 规范要求必填，但历史行可能缺 → 由契约检查单列，不在此阻断
}


# ---------------------------------------------------------------- 引证核验
def verify_citation(rec: dict, body_excerpt: str | None, fulltext: str | None) -> tuple[bool, str, str]:
    """核验 body_text[start:end] == evidence_quote。

    返回 (ok, basis, detail)。basis ∈ {"excerpt", "fulltext", "none"}。
    偏移可以是半开区间（spec R16）——若半开不中，再用闭区间重试一次并记 detail，
    以便区分"偏移约定差 1"与"真的引错"。
    """
    quote = rec.get("evidence_quote")
    s, e = rec.get("quote_char_start"), rec.get("quote_char_end")
    if not isinstance(quote, str) or not quote:
        return False, "none", "empty_quote"
    if not isinstance(s, int) or not isinstance(e, int):
        return False, "none", "offset_not_int"
    for basis, text in (("excerpt", body_excerpt), ("fulltext", fulltext)):
        if not text:
            continue
        if 0 <= s <= e <= len(text) and text[s:e] == quote:
            return True, basis, "half_open_ok"
        # 闭区间 / 偏移差 1 的常见写法：仍算命中，但标注，供规范执法参考
        if 0 <= s < e <= len(text) and text[s:e + 1] == quote:
            return True, basis, "inclusive_offset_plus1"
        if 0 <= s < e <= len(text) and text[s:e] == quote:
            return True, basis, "ok"
    return False, "none", "mismatch"


# ---------------------------------------------------------------- 事实聚合
def aggregate_facts(events_df):
    """把事件行聚合成事实账本（v1.2：主键 = `fact_group_key`，`fact_key` 作人读标签）。

    去重优先级（Lead 2026-11-24 裁决）：
      - `fact_group_key`（归一化引证哈希）相同 => 视为同一事实，**不管 fact_key 是否一致**；
      - `fact_key` 相同但 `fact_group_key` 不同 => 各自成事实，标 `same_key_diff_quote`
        （报 QA，不自动合并；多篇报道同一事实本来就该各留证据）。
    缺 `fact_group_key` 的旧行按 `evidence_quote` 现算；连引证都没有的行按
    `__nofgk__<event_id>` 各自成事实并标 `no_fact_group_key`（不丢行、不猜归并）。
    """
    df = events_df[events_df["excluded_reason"].fillna("") == ""].copy()
    quotes = df["evidence_quote"] if "evidence_quote" in df.columns else pd.Series([None] * len(df))
    if "fact_group_key" in df.columns:
        fgk = df["fact_group_key"].map(lambda v: as_text(v) or None)
    else:
        fgk = quotes.map(quote_group_key)
    fgk = fgk.where(fgk.notna(), quotes.map(quote_group_key))
    df["_fgk"] = fgk.where(fgk.notna(), "__nofgk__" + df["event_id"].astype(str))
    df["_fk"] = df["fact_key"].map(normalize_fact_key)

    # fact_key -> 出现在哪些事实组（用于 same_key_diff_quote 判定）
    key_groups: dict[str, set] = {}
    for gk, g in df.groupby("_fgk", sort=False):
        for k in set(g["_fk"].dropna()):
            key_groups.setdefault(k, set()).add(gk)

    rows = []
    for key, g in df.groupby("_fgk", sort=False):
        types = sorted({t for t in g["event_type"].dropna()})
        dates = [d for d in (to_date(x) for x in g["event_date"]) if d]
        pubs = [d for d in (to_date(x) for x in g.get("publish_date", [])) if d]
        tiers = sorted({t for t in g["evidence_tier"].dropna()})
        keys = sorted({k for k in g["_fk"].dropna()})
        review = []
        if key.startswith("__nofgk__"):
            review.append("no_fact_group_key")
        if not keys:
            review.append("no_fact_key")
        if len(keys) > 1:
            review.append("same_fact_diff_key")
        if any(len(key_groups.get(k, ())) > 1 for k in keys):
            review.append("same_key_diff_quote")
        adoption = g[g["event_type"].isin(ADOPTION_TYPES)]
        named_external_adoption = int(((adoption["receiver_granularity"] == "named")
                                       & (adoption["subject_role"] == "adopter")).sum())
        if len(types) > 1 and len(adoption) and len(g) - len(adoption):
            review.append("mixed_types")
        if "claim_only" in tiers and any(t in INNOVATION_TYPES for t in types):
            review.append("claim_only_on_innovation")
        rows.append({
            "fact_group_key": None if key.startswith("__nofgk__") else key,
            "fact_key": keys[0] if keys else None,
            "fact_keys": keys,
            "project_id": g["project_id"].dropna().iloc[0] if g["project_id"].notna().any() else None,
            "n_evidence": int(len(g)),
            "evidence_ids": list(g["event_id"]),
            "publication_ids": [int(x) for x in g["publication_id"].dropna().astype("int64")],
            "event_types": types,
            "event_type_primary": _primary_type(types),
            "statuses": sorted({s for s in g["status"].dropna()}),
            "subject_roles": sorted({s for s in g["subject_role"].dropna()}),
            "receiver_granularities": sorted({s for s in g["receiver_granularity"].dropna()}),
            "receiver_names": sorted({s for s in g["receiver_org_name"].dropna()}),
            "providers": sorted({s for s in g["provider_org_name"].dropna()}),
            "directions": sorted({s for s in g["direction"].dropna()}),
            "evidence_tiers": tiers,
            "first_event_date": min(dates).isoformat() if dates else None,
            "last_event_date": max(dates).isoformat() if dates else None,
            "first_publish_date": min(pubs).isoformat() if pubs else None,
            "dup_group_ids": sorted({s for s in g["dup_group_id"].dropna()}),
            "dup_group_id": _first_nonnull(g["dup_group_id"]),
            "n_docs": int(g["publication_id"].nunique()),
            "n_named_external_adoption_evidence": named_external_adoption,
            "has_adoption": bool(len(adoption)),
            "max_confidence": float(g["confidence"].dropna().max()) if g["confidence"].notna().any() else None,
            "needs_review": ";".join(review),
        })
    return pd.DataFrame(rows)


_TYPE_PRIORITY = ("operating", "deployed", "onward_supply", "independent_redevelopment",
                  "original_innovation", "self_configured", "signed", "intent",
                  "learning", "product_launch", "institutional_establishment",
                  "publicity", "ended")


def _primary_type(types: list[str]) -> str | None:
    for t in _TYPE_PRIORITY:
        if t in types:
            return t
    return types[0] if types else None


def _first_nonnull(series):
    """取第一个非空值（用于把 list 型聚合列再给一个标量方便下游 join）。"""
    for v in series:
        if v is not None and not (isinstance(v, float) and pd.isna(v)):
            return v
    return None


def write_parquet_atomic(df, path: Path) -> None:
    """幂等写 parquet：先写临时文件再替换，避免半成品被下游读到。"""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    df.to_parquet(tmp, index=False)
    tmp.replace(path)
