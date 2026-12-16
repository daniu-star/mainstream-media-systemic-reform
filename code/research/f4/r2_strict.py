"""F4 规则层 R2（严）：只保留"媒体机构—供方"结构性共现的边。

R1（build_provider_edges.py）的实测精确率仅 0.10（100 条抽样，10 条真），主要错误族：
  (a) 他机构/政府/企业采用被误归到发布媒体（receiver 误判）；
  (b) 抖音/腾讯视频等分发渠道与账号运营被当成"部署";
  (c) "共建/战略合作"泛词与口号。

R2 在 R1 基础上加四条硬约束：
  1) 供方只用**企业/技术别名**（排除 抖音、抖音电商、腾讯视频 等渠道别名）；
  2) 同一句内必须出现**媒体机构正式名或明确自指**（本报/本社/本台/本集团/我社/我台/我集团/我报/本刊），
     且媒体与供方之间必须有连接词（与/和/联合/携手/共同/&/×），跨度 ≤ 60 字；
  3) 采用动词必须距供方 ≤ 60 字；
  4) 署名/来源位置（记者/通讯员/本报讯/来源）的机构名不作接收方。

输出：
  outputs/F4/provider_edges_r2.parquet   候选边（一行一条证据句）
  outputs/F4/provider_edges_r2_stats.json
  outputs/F4/_r2_pairs.csv               去重 (供方, 接收机构) 对
  outputs/F4/_r2_sample_context.txt     待判读抽样上下文（若对子数 > 60 则分层抽 60）

复算：cd 正式研究/code/f4 && PYTHONUTF8=1 ../../../.venv/Scripts/python.exe r2_strict.py
"""
from __future__ import annotations

import bisect
import hashlib
import json
import re
from pathlib import Path

import duckdb
import pandas as pd

import provider_lexicon as plx

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "outputs" / "F4"
DOCS = ROOT / "outputs" / "staged" / "documents.parquet"
MEDIA = ROOT / "outputs" / "staged" / "panel" / "media_map.parquet"
WIN_START, WIN_END = "2024-01-01", "2026-10-31"

# 渠道/分发别名：只说明"内容在该平台上线/账号在运营"，不是机构采用供方技术。
CHANNEL_ALIASES = {"抖音", "抖音电商", "腾讯视频", "微信", "视频号", "今日头条"}
CONNECTORS = ("与", "和", "联合", "携手", "共同", "&", "×")
MEDIA_LINK_MAX = 60      # 媒体名与供方名的最大跨度
VERB_NEAR = 60           # 动词与供方的最大距离
QUOTE_MAX = 120
SELF_PAT = re.compile("本集团|我集团|本报|本社|本台|我社|我台|我报|本刊|本公司|我公司")
SENT_SPLIT = re.compile(r"[\n。！？；]+")
BYLINE_HINTS = ("记者", "通讯员", "本报讯", "来源", "编辑", "作者", "报道", "报讯")


def _sent_bounds(text: str) -> list[tuple[int, int]]:
    bounds, start = [], 0
    for m in SENT_SPLIT.finditer(text):
        bounds.append((start, m.end()))
        start = m.end()
    if start < len(text):
        bounds.append((start, len(text)))
    return bounds


def _is_byline(text: str, s: int, e: int) -> bool:
    pre = text[max(0, s - 25):s]
    post = text[e:e + 6]
    if post.startswith(("记者", "通讯员")):
        return True
    if any(k in pre for k in BYLINE_HINTS):
        return True
    if pre.rstrip().endswith(("据", "来源于")):
        return True
    return False


def _noise_title(title: str) -> str | None:
    t = title if isinstance(title, str) else ""
    for reason, kws in plx.NOISE_TITLE.items():
        if any(k in t for k in kws):
            return reason
    return None


def _media_regex(media: pd.DataFrame) -> tuple[re.Pattern | None, dict[str, tuple[str, str]]]:
    names = [(r.official_name, r.media_id) for r in media.itertuples()
             if isinstance(r.official_name, str) and r.official_name]
    names.sort(key=lambda x: len(x[0]), reverse=True)
    mapping = {n: (n, mid) for n, mid in names}
    pat = re.compile("|".join(re.escape(n) for n, _ in names)) if names else None
    return pat, mapping


def _corporate_aliases() -> list[tuple[str, str, str]]:
    """(alias, provider_key, provider_name)，排除渠道别名，最长优先。"""
    out = []
    for p in plx.PROVIDERS:
        for a in p["aliases"]:
            if a in CHANNEL_ALIASES:
                continue
            out.append((a, p["provider_key"], p["provider_name"]))
    out.sort(key=lambda x: len(x[0]), reverse=True)
    return out


def _verb_map() -> dict[str, str]:
    return {v: ev for ev, vs in plx.DEPLOY_VERBS.items() for v in vs}


def load_docs(con: duckdb.DuckDBPyConnection | None = None) -> pd.DataFrame:
    con = con or duckdb.connect()
    con.execute("SET threads=8; SET memory_limit='6GB'")
    aliases = _corporate_aliases()
    apat = "|".join(re.escape(a) for a, _, _ in aliases)
    vpat = "|".join(re.escape(v) for v in sorted(_verb_map(), key=len, reverse=True))
    q = f"""
    SELECT d.publication_id, d.media_id, d.publish_date, d.title, d.body_text,
           m.official_name AS publisher_name
    FROM '{DOCS}' d
    LEFT JOIN '{MEDIA}' m USING (media_id)
    WHERE regexp_matches(coalesce(d.body_text,''), '{apat}')
      AND regexp_matches(coalesce(d.body_text,''), '{vpat}')
      AND d.publish_date BETWEEN DATE '{WIN_START}' AND DATE '{WIN_END}'
    """
    return con.execute(q).df()


def build_r2(docs: pd.DataFrame, media: pd.DataFrame) -> pd.DataFrame:
    alias_pat = re.compile("|".join(re.escape(a) for a, _, _ in _corporate_aliases()))
    alias_map = {a: (k, n) for a, k, n in _corporate_aliases()}
    verb_pat = re.compile("|".join(re.escape(v) for v in sorted(_verb_map(), key=len, reverse=True)))
    media_pat, media_map = _media_regex(media)
    publisher = dict(zip(media.media_id, media.official_name))
    rows: list[dict] = []

    for d in docs.itertuples(index=False):
        text = d.body_text or ""
        if _noise_title(d.title):
            continue
        if not text:
            continue
        for s0, s1 in _sent_bounds(text):
            sent = text[s0:s1]
            pms = list(alias_pat.finditer(sent))
            if not pms:
                continue
            vms = list(verb_pat.finditer(sent))
            if not vms:
                continue
            mms = list(media_pat.finditer(sent)) if media_pat else []
            selfs = list(SELF_PAT.finditer(sent))
            for pm in pms:
                alias = pm.group(0)
                key, pname = alias_map[alias]
                # 动词必须距供方 <= VERB_NEAR
                if not any(abs(v.start() - pm.start()) <= VERB_NEAR for v in vms):
                    continue
                cand = None  # (receiver_name, media_id, resolution, link_text, byline_ok)
                for mm in mms:
                    if abs(mm.start() - pm.start()) > MEDIA_LINK_MAX:
                        continue
                    if pm.start() < mm.start():
                        between = sent[pm.end():mm.start()]
                    else:
                        between = sent[mm.end():pm.start()]
                    if not any(c in between for c in CONNECTORS):
                        continue
                    if _is_byline(sent, mm.start(), mm.end()):
                        continue
                    nm, mid = media_map[mm.group(0)]
                    cand = (nm, mid, "named_media", between)
                    break
                if cand is None:
                    for sm in selfs:
                        if abs(sm.start() - pm.start()) > MEDIA_LINK_MAX:
                            continue
                        if pm.start() < sm.start():
                            between = sent[pm.end():sm.start()]
                        else:
                            between = sent[sm.end():pm.start()]
                        if not any(c in between for c in CONNECTORS):
                            continue
                        cand = (publisher.get(d.media_id) or d.publisher_name,
                                d.media_id, "self_reference", between)
                        break
                if cand is None:
                    continue
                rname, rmid, resolution, between = cand
                verb = min(vms, key=lambda v: abs(v.start() - pm.start())).group(0)
                quote = sent.strip()[:QUOTE_MAX]
                edge_id = hashlib.sha1(
                    f"{key}|{rmid}|{d.publication_id}|{pm.start()}".encode()).hexdigest()[:13]
                rows.append({
                    "edge_id": "E" + edge_id,
                    "provider_key": key,
                    "provider_name": pname,
                    "provider_alias": alias,
                    "receiver_media_id": rmid,
                    "receiver_org_name": rname,
                    "receiver_granularity": resolution,
                    "event_type": _verb_map()[verb],
                    "verb": verb,
                    "direction": "provider_to_receiver",
                    "publish_date": d.publish_date,
                    "publication_id": d.publication_id,
                    "publisher_org_name": d.publisher_name,
                    "evidence_quote": quote,
                    "quote_char_start": s0,
                    "quote_char_end": min(s1, s0 + QUOTE_MAX),
                    "connector_span": between[:40],
                    "confidence": "high" if resolution == "named_media" else "medium",
                    "noise_flag": None,
                })
    df = pd.DataFrame(rows)
    if df.empty:
        return df
    df["dup_group_id"] = df["provider_key"] + "|" + df["receiver_media_id"].astype(str)
    return df


def main() -> None:
    con = duckdb.connect()
    docs = load_docs(con)
    media = pd.read_parquet(MEDIA)
    print(f"candidate docs (corporate alias & verb): {len(docs):,}")
    edges = build_r2(docs, media)
    edges.to_parquet(OUT / "provider_edges_r2.parquet", index=False)
    pairs = (edges.sort_values(["provider_key", "receiver_media_id", "confidence"])
             .groupby(["provider_key", "provider_name", "receiver_media_id", "receiver_org_name"],
                      as_index=False)
             .agg(n_edges=("edge_id", "size"),
                  best_publication_id=("publication_id", "first"),
                  date_min=("publish_date", "min"), date_max=("publish_date", "max")))
    pairs.to_csv(OUT / "_r2_pairs.csv", index=False, encoding="utf-8-sig")
    stats = {
        "candidate_docs": int(len(docs)),
        "r2_rows": int(len(edges)),
        "r2_pairs": int(len(pairs)),
        "by_provider_pairs": pairs.groupby("provider_key").size().sort_values(ascending=False).to_dict(),
        "by_resolution_rows": edges.groupby("receiver_granularity").size().to_dict() if len(edges) else {},
        "with_named_media_pairs": int(pairs.merge(
            edges[edges.receiver_granularity == "named_media"][["provider_key", "receiver_media_id"]]
            .drop_duplicates(), on=["provider_key", "receiver_media_id"]).shape[0]),
        "rules": {
            "channel_aliases_excluded": sorted(CHANNEL_ALIASES),
            "media_link_max_chars": MEDIA_LINK_MAX,
            "verb_near_chars": VERB_NEAR,
            "connectors": list(CONNECTORS),
        },
    }
    (OUT / "provider_edges_r2_stats.json").write_text(
        json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(stats, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
