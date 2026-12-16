"""F4 规则层：机构—供方有向边抽取（task-19 步骤 1）。

链路：DuckDB 预筛（供方别名 ∧ 部署专用动词 同篇）→ Python **同句 ±120 字**共现
（句子按 `。！？；\\n` 切分；跨句不算，避免"党中央部署…阿里"这类长距离伪命中）→
方向/接收方解析（同句须出现接收机构正式名或第一人称自指，否则 direction=unknown 不猜）→
噪声排除（标题级广告/招聘/股价/展会/学术；段级他行业）→ `outputs/F4/provider_edges_rules.parquet`。

复算：PYTHONUTF8=1 ./.venv/Scripts/python.exe 正式研究/code/f4/build_provider_edges.py
"""
from __future__ import annotations

import bisect
import hashlib
import json
import re
from datetime import datetime
from pathlib import Path

import duckdb
import pandas as pd

import provider_lexicon as plx

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "outputs" / "F4"
DOCS = ROOT / "outputs" / "staged" / "documents.parquet"
MEDIA = ROOT / "outputs" / "staged" / "panel" / "media_map.parquet"
WIN_START, WIN_END = "2024-01-01", "2026-10-31"
WINDOW_CHARS = 120          # 供方别名与部署动词的最大字符距离（同句内）
RECEIVER_NEAR = 120         # 接收机构名与动词的最大字符距离（超过则方向不明）
QUOTE_MAX = 120

SENT_SPLIT = re.compile(r"[\n。！？；]+")
COLLECTIVE = ["各级媒体", "全省媒体", "全省各级媒体", "省市级媒体", "市县媒体", "区县媒体",
              "融媒体中心", "报业集团", "广电集团", "传媒集团", "客户端", "报社", "广播电视台"]
# 第一人称自指：正文以"我社/我台/本报"指称发布机构——新闻文体里机构自述采用供方的常见写法，
# 比写出机构正式名更常见（正式名多出现在署名/结尾，而非采用段落）。命中则 receiver=发布机构。
OWN_MARKERS = ["本报", "本社", "本台", "本集团", "本公司", "我社", "我台", "我集团", "我报",
               "我院", "我司", "我单位", "我们"]
OWN_MARKER_PAT = re.compile("|".join(sorted(OWN_MARKERS, key=len, reverse=True)))


def _sent_bounds(text: str) -> list[tuple[int, int]]:
    bounds, start = [], 0
    for m in SENT_SPLIT.finditer(text):
        bounds.append((start, m.end()))
        start = m.end()
    if start < len(text):
        bounds.append((start, len(text)))
    return bounds


def _unit_of(bounds: list[tuple[int, int]], pos: int) -> int:
    starts = [b[0] for b in bounds]
    return max(0, bisect.bisect_right(starts, pos) - 1)


def _verb_map() -> dict[str, str]:
    return {v: ev for ev, vs in plx.DEPLOY_VERBS.items() for v in vs}



BYLINE_HINTS = ("记者", "通讯员", "本报讯", "来源", "编辑", "作者", "报道", "报讯")


def _is_byline(text: str, s: int, e: int) -> bool:
    """判定机构名出现是否为署名/来源（本报讯（记者）/通讯员/来源：XX），这些不是采用主体。"""
    pre = text[max(0, s - 25):s]
    post = text[e:e + 6]
    if post.startswith(("记者", "通讯员")):
        return True
    if any(k in pre for k in BYLINE_HINTS):
        return True
    if pre.rstrip().endswith(("据", "据来自", "来源于")):
        return True
    return False


def _noise_title(title: str) -> str | None:
    t = title if isinstance(title, str) else ""
    for reason, kws in plx.NOISE_TITLE.items():
        if any(k in t for k in kws):
            return reason
    return None


def _media_regex(media: pd.DataFrame) -> tuple[re.Pattern | None, dict[str, str]]:
    names = [(r.official_name, r.media_id) for r in media.itertuples()
             if isinstance(r.official_name, str)]
    names.sort(key=lambda x: len(x[0]), reverse=True)
    mapping = {n: mid for n, mid in names}
    pat = re.compile("|".join(re.escape(n) for n, _ in names)) if names else None
    return pat, mapping


def load_candidates(con: duckdb.DuckDBPyConnection | None = None) -> pd.DataFrame:
    con = con or duckdb.connect()
    con.execute("SET threads=8; SET memory_limit='6GB'")
    pp, vp = plx.provider_pattern(), plx.verb_pattern()
    q = f"""
    SELECT d.publication_id, d.media_id, d.publish_date, d.ym, d.title, d.body_text,
           m.official_name AS publisher_name, m.level, m.province
    FROM '{DOCS}' d
    LEFT JOIN '{MEDIA}' m USING (media_id)
    WHERE regexp_matches(coalesce(d.body_text,''), '{pp}')
      AND regexp_matches(coalesce(d.body_text,''), '{vp}')
      AND d.publish_date BETWEEN DATE '{WIN_START}' AND DATE '{WIN_END}'
    """
    return con.execute(q).df()


def build_edges(docs: pd.DataFrame, media: pd.DataFrame) -> pd.DataFrame:
    alias_pat = re.compile(plx.provider_pattern())
    verb_pat = re.compile(plx.verb_pattern())
    a2p, vmap = plx.alias_to_provider(), _verb_map()
    media_pat, media_map = _media_regex(media)
    rows: list[dict] = []

    for d in docs.itertuples(index=False):
        text = d.body_text or ""
        if not text:
            continue
        bounds = _sent_bounds(text)
        title_noise = _noise_title(d.title)
        alias_occ = [(m.start(), m.end(), m.group(0)) for m in alias_pat.finditer(text)]
        verb_occ = [(m.start(), m.end(), m.group(0)) for m in verb_pat.finditer(text)]
        if not alias_occ or not verb_occ:
            continue
        for a_start, a_end, a_txt in alias_occ:
            pkey = a2p.get(a_txt)
            if not pkey:
                continue
            sid = _unit_of(bounds, a_start)
            s_start, s_end = bounds[sid]
            sent = text[s_start:s_end]
            cand = [(abs(vs - a_start), vs, ve, vt) for vs, ve, vt in verb_occ
                    if s_start <= vs < s_end and abs(vs - a_start) <= WINDOW_CHARS]
            if not cand:
                continue
            cand.sort()
            dist, v_start, v_end, verb_txt = cand[0]
            event_type = vmap[verb_txt]

            # 接收机构：同句机构正式名（优先本文发布机构）
            names_in_sent: list[tuple[str, str, int, int]] = []
            if media_pat is not None:
                for m in media_pat.finditer(sent):
                    nm = m.group(0)
                    mid = media_map.get(nm)
                    if mid and not _is_byline(text, s_start + m.start(), s_start + m.end()):
                        names_in_sent.append((mid, nm, s_start + m.start(), s_start + m.end()))
            names_in_sent = sorted({(mid, nm, s, e) for mid, nm, s, e in names_in_sent})
            own = [x for x in names_in_sent if x[0] == d.media_id]
            resolution, recv_mid, recv_name, granularity = "unresolved", None, None, "unknown"
            recv_dist: int | None = None
            if own:
                resolution, recv_mid, recv_name, granularity = "own_publisher_mentioned", own[0][0], own[0][1], "org"
                sel = own[0]
                recv_dist = min(abs(sel[2] - v_start), abs(sel[3] - v_start), abs(sel[2] - a_end))
            else:
                m = OWN_MARKER_PAT.search(sent)
                if m:
                    md = min(abs(v_start - (s_start + m.start())), abs(a_end - (s_start + m.start())))
                    if md <= RECEIVER_NEAR:
                        resolution, recv_mid, recv_name, granularity = (
                            "publisher_self_reference", d.media_id, d.publisher_name, "org")
                        recv_dist = md
            if resolution == "unresolved":
                if len(names_in_sent) == 1:
                    x = names_in_sent[0]
                    resolution, recv_mid, recv_name, granularity = "single_media_mentioned", x[0], x[1], "org"
                    recv_dist = min(abs(x[2] - v_start), abs(x[3] - v_start), abs(x[2] - a_end))
                elif len(names_in_sent) > 1:
                    resolution, granularity = "multi_media_ambiguous", "org"
                    near = min(names_in_sent, key=lambda x: min(abs(x[2] - v_start), abs(x[3] - a_end)))
                    nd = min(abs(near[2] - v_start), abs(near[3] - v_start), abs(near[2] - a_end))
                    if nd <= RECEIVER_NEAR:
                        resolution, recv_mid, recv_name, recv_dist = "nearest_multi_media", near[0], near[1], nd
                else:
                    for c in COLLECTIVE:
                        if c in sent:
                            resolution, granularity = "collective_mention", "collective"
                            break

            direction_known = (
                recv_mid is not None and recv_dist is not None and recv_dist <= RECEIVER_NEAR
                and resolution in ("own_publisher_mentioned", "publisher_self_reference",
                                   "single_media_mentioned", "nearest_multi_media")
            )
            direction = "provider_to_receiver" if direction_known else "unknown"

            # 噪声：句段含他行业词且同句无任何机构名 → other_sector
            para_noise = None
            if not names_in_sent:
                for kw in plx.NOISE_OTHER_SECTOR:
                    if kw in sent:
                        para_noise = f"other_sector:{kw}"
                        break
            noise_flag = "excluded" if (title_noise or para_noise) else "ok"
            excluded_reason = title_noise or para_noise

            lo = max(s_start, min(a_start, v_start) - 30)
            hi = min(s_end, max(a_end, v_end) + 30)
            quote = text[lo:hi].strip()
            if len(quote) > QUOTE_MAX:
                quote = quote[:QUOTE_MAX]
            conf = "high" if (direction_known and recv_dist is not None and recv_dist <= 60
                              and event_type in ("deployed", "operating")) else (
                "medium" if direction_known else "low")
            rows.append(dict(
                provider_key=pkey,
                provider_name=next(p["provider_name"] for p in plx.PROVIDERS if p["provider_key"] == pkey),
                provider_alias=a_txt,
                receiver_media_id=recv_mid,
                receiver_org_name=recv_name,
                receiver_granularity=granularity,
                receiver_resolution=resolution,
                event_type=event_type,
                verb=verb_txt,
                direction=direction,
                publish_date=d.publish_date,
                month_id=d.ym,
                publication_id=int(d.publication_id),
                publisher_media_id=d.media_id,
                publisher_org_name=d.publisher_name,
                publisher_level=d.level,
                publisher_province=d.province,
                evidence_quote=quote,
                quote_char_start=int(lo),
                quote_char_end=int(hi),
                alias_char_start=int(a_start),
                verb_char_start=int(v_start),
                pair_distance=int(dist),
                receiver_distance=int(recv_dist) if recv_dist is not None else None,
                confidence=conf,
                noise_flag=noise_flag,
                excluded_reason=excluded_reason,
                doc_title=d.title,
                body_len=len(text),
            ))

    df = pd.DataFrame(rows)
    if df.empty:
        return df
    df["publish_date"] = pd.to_datetime(df["publish_date"]).dt.date
    df["quarter_id"] = [f"{pd.Timestamp(x).year}Q{(pd.Timestamp(x).month - 1)//3 + 1}" for x in df["publish_date"]]
    key = (df.provider_key.astype(str) + "|" + df.receiver_media_id.fillna("NA").astype(str) + "|"
           + df.event_type.astype(str) + "|" + df.month_id.astype(str))
    df["dup_group_id"] = key.map(lambda s: hashlib.sha1(s.encode("utf-8")).hexdigest()[:12])
    df = df.sort_values(["publish_date", "publication_id"]).reset_index(drop=True)
    df["dup_rank"] = df.groupby("dup_group_id").cumcount() + 1
    df["is_dup_first"] = df["dup_rank"] == 1
    df["edge_id"] = ["E" + hashlib.sha1(
        f"{r.provider_key}|{r.receiver_media_id}|{r.publication_id}|{r.event_type}|{r.evidence_quote[:24]}".encode("utf-8")
    ).hexdigest()[:12] for r in df.itertuples()]
    df["calendar_version"] = "cal-v1.2024M01-2026M10"
    df["generated_at"] = datetime.now().astimezone().isoformat(timespec="seconds")
    df["n_rows"] = len(df)
    df["lexicon_sha256"] = plx.lexicon_sha256()
    cols = ["edge_id", "provider_key", "provider_name", "provider_alias", "receiver_media_id",
            "receiver_org_name", "receiver_granularity", "receiver_resolution", "event_type", "verb",
            "direction", "publish_date", "month_id", "quarter_id", "publication_id",
            "publisher_media_id", "publisher_org_name", "publisher_level", "publisher_province",
            "evidence_quote", "quote_char_start", "quote_char_end", "alias_char_start",
            "verb_char_start", "pair_distance", "receiver_distance", "confidence", "noise_flag",
            "excluded_reason", "doc_title", "body_len", "dup_group_id", "dup_rank", "is_dup_first",
            "calendar_version", "generated_at", "n_rows", "lexicon_sha256"]
    return df[cols]


def summarize(df: pd.DataFrame) -> dict:
    if df.empty:
        return {"n_rows": 0}
    k = df[df.direction == "provider_to_receiver"]
    kk = k[k.noise_flag == "ok"]
    return {
        "n_rows": int(len(df)),
        "n_docs": int(df.publication_id.nunique()),
        "n_providers_observed": int(df.provider_key.nunique()),
        "n_direction_known_rows": int(len(k)),
        "n_distinct_pairs_raw": int(k[["provider_key", "receiver_media_id"]].dropna().drop_duplicates().shape[0]),
        "n_clean_rows": int(len(kk)),
        "n_distinct_pairs_clean": int(kk[["provider_key", "receiver_media_id"]].dropna().drop_duplicates().shape[0]),
        "n_receiver_orgs_clean": int(kk.receiver_media_id.nunique()),
        "noise_excluded": int((df.noise_flag == "excluded").sum()),
        "noise_by_reason": df[df.noise_flag == "excluded"].excluded_reason.fillna("?").value_counts().to_dict(),
        "direction": df.direction.value_counts().to_dict(),
        "granularity": df.receiver_granularity.value_counts().to_dict(),
        "event_type": df.event_type.value_counts().to_dict(),
        "confidence": df.confidence.value_counts().to_dict(),
        "by_provider_rows": df.provider_key.value_counts().to_dict(),
        "by_provider_pairs_clean": kk.groupby("provider_key")
            .apply(lambda g: g[["receiver_media_id"]].drop_duplicates().shape[0], include_groups=False)
            .to_dict(),
    }


def main(write: bool = True) -> tuple[pd.DataFrame, dict]:
    OUT.mkdir(parents=True, exist_ok=True)
    plx.write_lexicon(OUT / "provider_lexicon.json")
    media = pd.read_parquet(MEDIA)
    docs = load_candidates()
    print(f"[candidates] docs_with_provider_and_verb={len(docs)} publishers={docs.media_id.nunique()}")
    df = build_edges(docs, media)
    stats = summarize(df)
    if write and not df.empty:
        path = OUT / "provider_edges_rules.parquet"
        df.to_parquet(path, index=False)
        print(f"[write] {path} rows={len(df)}")
    (OUT / "provider_edges_stats.json").write_text(
        json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(stats, ensure_ascii=False, indent=2))
    return df, stats


if __name__ == "__main__":
    main()
