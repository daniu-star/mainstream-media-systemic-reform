"""F4 规则层 R3（结构性主语）：媒体机构必须是"采用动作"的主语，而非被提及者。

R2 的失败模式很清楚：`本报` 只要出现在句中就把发布机构当接收方，句子真正的主语
却是政府/企业/院校；`named_media` 也常是署名位置。R3 只保留**媒体名与供方名之间
紧跟连接词**的结构（媒体是并列结构的第一项），即：

  北京日报社 与 华为 签署…            （媒体 + 连接词 + 供方）
  安徽日报报业集团 与 传播大脑 签署…   （中间仅允许 ≤14 字机构后缀）
  本报/本社 与 华为 共建…              （自指 + 连接词 + 供方，≤6 字）

反向（供方 + 连接词 + 媒体）也允许，中间 ≤6 字。连接词 = 与/和/联合/携手/共同/&/×。
采用动词仍需距供方 ≤ 60 字；署名位置（记者/通讯员/本报讯）不作主语。

输出：
  outputs/F4/provider_edges_r3.parquet
  outputs/F4/provider_edges_r3_stats.json
  outputs/F4/_r3_context.txt   （全部 R3 对子的上下文，供逐条判读）

复算：cd 正式研究/code/f4 && PYTHONUTF8=1 ../../../.venv/Scripts/python.exe r3_subject.py
"""
from __future__ import annotations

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

CHANNEL_ALIASES = {"抖音", "抖音电商", "腾讯视频", "微信", "视频号", "今日头条"}
CONNECTORS = ("与", "和", "联合", "携手", "共同", "&", "×")
MEDIA_SUFFIX_MAX = 14     # 媒体名与连接词之间允许的机构后缀字数
SELF_NEAR_MAX = 6         # 自指 + 连接词之间的字数
VERB_NEAR = 60
QUOTE_MAX = 120
SELF_PAT = re.compile("本报社|本集团|我集团|本社|我社|本台|本报")
SENT_SPLIT = re.compile(r"[\n。！？；]+")
BYLINE_HINTS = ("记者", "通讯员", "本报讯", "来源", "编辑", "作者", "报道", "报讯")


def _sent_bounds(text: str):
    bounds, start = [], 0
    for m in SENT_SPLIT.finditer(text):
        bounds.append((start, m.end()))
        start = m.end()
    if start < len(text):
        bounds.append((start, len(text)))
    return bounds


def _is_byline(text: str, s: int, e: int) -> bool:
    """署名/来源位置判定（收紧版）：仅当机构名处于括号/来源标记内、或紧跟"记者"时才算署名。

    旧版"前 25 字含'本报讯'"会把"本报讯 近日，北京日报社与华为签署…"这类**正面主语**误杀，
    因此改为：1) 机构名后紧跟记者/通讯员；2) 前 6 字以（/(：/来源/据/、 结尾；3) 机构名被
    最近的一对括号包裹。
    """
    pre = text[max(0, s - 8):s]
    post = text[e:e + 6]
    if post.startswith(("记者", "通讯员")):
        return True
    if pre.rstrip().endswith(("（", "(", "来源", "来源：", "来源:", "据", "、", "：", ":")):
        return True
    left = max(text.rfind("（", 0, s), text.rfind("(", 0, s))
    if left >= 0:
        right = min([i for i in (text.find("）", e), text.find(")", e)) if i >= 0] or [-1])
        if right > e:
            return True
    return False


def _noise_title(title: str) -> str | None:
    t = title if isinstance(title, str) else ""
    for reason, kws in plx.NOISE_TITLE.items():
        if any(k in t for k in kws):
            return reason
    return None


def _media_regex(media: pd.DataFrame):
    names = [(r.official_name, r.media_id) for r in media.itertuples()
             if isinstance(r.official_name, str) and r.official_name]
    names.sort(key=lambda x: len(x[0]), reverse=True)
    mapping = {n: (n, mid) for n, mid in names}
    pat = re.compile("|".join(re.escape(n) for n, _ in names)) if names else None
    return pat, mapping


def _corporate_aliases():
    out = []
    for p in plx.PROVIDERS:
        for a in p["aliases"]:
            if a in CHANNEL_ALIASES:
                continue
            out.append((a, p["provider_key"], p["provider_name"]))
    out.sort(key=lambda x: len(x[0]), reverse=True)
    return out


def _verb_map():
    return {v: ev for ev, vs in plx.DEPLOY_VERBS.items() for v in vs}


def _connector_between(seg: str, max_len: int) -> bool:
    if len(seg) > max_len:
        return False
    return any(c in seg for c in CONNECTORS)


def load_docs(con=None) -> pd.DataFrame:
    con = con or duckdb.connect()
    con.execute("SET threads=8; SET memory_limit='6GB'")
    apat = "|".join(re.escape(a) for a, _, _ in _corporate_aliases())
    vpat = "|".join(re.escape(v) for v in sorted(_verb_map(), key=len, reverse=True))
    q = f"""
    SELECT d.publication_id, d.media_id, d.publish_date, d.title, d.body_text,
           m.official_name AS publisher_name
    FROM '{DOCS}' d LEFT JOIN '{MEDIA}' m USING (media_id)
    WHERE regexp_matches(coalesce(d.body_text,''), '{apat}')
      AND regexp_matches(coalesce(d.body_text,''), '{vpat}')
      AND d.publish_date BETWEEN DATE '{WIN_START}' AND DATE '{WIN_END}'
    """
    return con.execute(q).df()


def build_r3(docs: pd.DataFrame, media: pd.DataFrame) -> pd.DataFrame:
    alias_pat = re.compile("|".join(re.escape(a) for a, _, _ in _corporate_aliases()))
    alias_map = {a: (k, n) for a, k, n in _corporate_aliases()}
    verb_pat = re.compile("|".join(re.escape(v) for v in sorted(_verb_map(), key=len, reverse=True)))
    media_pat, media_map = _media_regex(media)
    publisher = dict(zip(media.media_id, media.official_name))
    rows = []
    for d in docs.itertuples(index=False):
        text = d.body_text or ""
        if not text or _noise_title(d.title):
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
                if not any(abs(v.start() - pm.start()) <= VERB_NEAR for v in vms):
                    continue
                alias = pm.group(0)
                key, pname = alias_map[alias]
                cand = None
                for mm in mms:
                    if _is_byline(sent, mm.start(), mm.end()):
                        continue
                    if mm.end() <= pm.start():
                        seg = sent[mm.end():pm.start()]
                        if _connector_between(seg, MEDIA_SUFFIX_MAX):
                            cand = (media_map[mm.group(0)][0], media_map[mm.group(0)][1],
                                    "named_media_subject")
                            break
                    else:
                        seg = sent[pm.end():mm.start()]
                        if _connector_between(seg, SELF_NEAR_MAX):
                            cand = (media_map[mm.group(0)][0], media_map[mm.group(0)][1],
                                    "named_media_reverse")
                            break
                if cand is None:
                    for sm in selfs:
                        if sm.end() <= pm.start() and _connector_between(sent[sm.end():pm.start()], SELF_NEAR_MAX):
                            cand = (publisher.get(d.media_id) or d.publisher_name,
                                    d.media_id, "self_reference_subject")
                            break
                if cand is None:
                    continue
                rname, rmid, resolution = cand
                verb = min(vms, key=lambda v: abs(v.start() - pm.start())).group(0)
                eid = hashlib.sha1(f"{key}|{rmid}|{d.publication_id}|{pm.start()}".encode()).hexdigest()[:13]
                rows.append({
                    "edge_id": "E" + eid,
                    "provider_key": key, "provider_name": pname, "provider_alias": alias,
                    "receiver_media_id": rmid, "receiver_org_name": rname,
                    "receiver_granularity": resolution,
                    "event_type": _verb_map()[verb], "verb": verb,
                    "direction": "provider_to_receiver",
                    "publish_date": d.publish_date, "publication_id": d.publication_id,
                    "publisher_org_name": d.publisher_name,
                    "evidence_quote": sent.strip()[:QUOTE_MAX],
                    "quote_char_start": s0, "quote_char_end": min(s1, s0 + QUOTE_MAX),
                    "confidence": "high" if resolution.startswith("named_media") else "medium",
                    "noise_flag": None,
                })
    df = pd.DataFrame(rows)
    if not df.empty:
        df["dup_group_id"] = df["provider_key"] + "|" + df["receiver_media_id"].astype(str)
    return df


def dump_context(pairs: pd.DataFrame) -> None:
    ids = pairs.publication_id.tolist()
    con = duckdb.connect()
    con.execute("SET threads=8; SET memory_limit='6GB'")
    docs = con.execute(
        f"SELECT publication_id, title, body_text FROM '{DOCS}' "
        f"WHERE publication_id IN ({','.join(str(int(i)) for i in ids)})").df()
    dmap = {r.publication_id: r for r in docs.itertuples(index=False)}
    blocks = []
    for i, r in pairs.iterrows():
        d = dmap.get(r.publication_id)
        body = (d.body_text if d is not None else "") or ""
        q = r.evidence_quote or ""
        pos = body.find(q[:60])
        if pos < 0:
            pos = body.find(q[:30])
        pos = max(pos, 0)
        ctx = body[max(0, pos - 240):pos + len(q) + 240].replace("\n", " ")
        blocks.append(
            f"### [{i + 1}] {r.edge_id} | {r.provider_key}/{r.provider_name} | "
            f"recv={r.receiver_org_name} ({r.receiver_granularity}) | {r.event_type}/{r.verb} | "
            f"{r.publish_date} | 发布={r.publisher_org_name}\ntitle: {d.title if d is not None else ''}\n"
            f"quote: {q}\nctx: {ctx}\n")
    (OUT / "_r3_context.txt").write_text("\n".join(blocks), encoding="utf-8")
    (OUT / "_r3_pairs_index.json").write_text(json.dumps(
        [{"idx": i + 1, "provider": r.provider_key, "receiver": r.receiver_org_name,
          "resolution": r.receiver_granularity, "publication_id": int(r.publication_id),
          "edge_id": r.edge_id} for i, r in pairs.iterrows()],
        ensure_ascii=False, indent=1), encoding="utf-8")


def main() -> None:
    con = duckdb.connect()
    docs = load_docs(con)
    media = pd.read_parquet(MEDIA)
    edges = build_r3(docs, media)
    edges.to_parquet(OUT / "provider_edges_r3.parquet", index=False)
    pairs = (edges.sort_values(["receiver_granularity", "publish_date"])
             .groupby(["provider_key", "receiver_media_id"], as_index=False).first())
    pairs = pairs.sort_values(["provider_key", "receiver_org_name"]).reset_index(drop=True)
    pairs.to_csv(OUT / "_r3_pairs.csv", index=False, encoding="utf-8-sig")
    stats = {
        "candidate_docs": int(len(docs)),
        "r3_rows": int(len(edges)),
        "r3_pairs": int(len(pairs)),
        "by_provider_pairs": pairs.groupby("provider_key").size().sort_values(ascending=False).to_dict(),
        "by_resolution_rows": edges.groupby("receiver_granularity").size().to_dict() if len(edges) else {},
        "named_media_subject_pairs": int(pairs.receiver_granularity.str.startswith("named_media").sum()) if len(pairs) else 0,
        "rules": {"media_suffix_max": MEDIA_SUFFIX_MAX, "self_near_max": SELF_NEAR_MAX,
                  "verb_near": VERB_NEAR, "connectors": list(CONNECTORS),
                  "channel_aliases_excluded": sorted(CHANNEL_ALIASES)},
    }
    (OUT / "provider_edges_r3_stats.json").write_text(
        json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8")
    if len(pairs):
        dump_context(pairs)
    print(json.dumps(stats, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
