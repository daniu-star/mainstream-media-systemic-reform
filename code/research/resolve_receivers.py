# -*- coding: utf-8 -*-
"""receiver_org_map 构建：把事件账本里的接收方名称映射到 media_map 的媒体 ID。

背景（lead 2026-11-24 指示 ④）：
    events.parquet 的 `receiver_media_id` 由抽取 Agent 填写，但 Agent 手里没有
    org -> media 映射表，108/108 全为 null，导致 F2 的 pair-month 分母恒为 0、
    observable_share=null。本脚本用「机构名规范化 + rapidfuzz 打分 + 人工逐条判定」
    建立映射表，并把结果作为**派生列**回填进账本（不改任何抽取源文件）。

判定原则（不许猜）：
    1) 只做 media_map（199 家抽样媒体）内的映射；对不上就是 unmapped，并写原因。
    2) 区分「同一媒体」与「同集团/同城市」：前者 method=exact_name；
       后者一律 method=rule_*/manual_*，并写 approximation 级别，供 F2 做敏感性剔除。
    3) rapidfuzz 只作为**证据与初筛**（token_set_ratio），最终 decision 由 CURATED 决定；
       CURATED 覆盖全部 41 个非空接收方名，缺一个就报错（防止新 shard 到齐后静默漏判）。
    4) 不把 unmapped 当 0：单独成行、单独计数，F2 只把它们列进 unmapped 清单。

输出：
    outputs/staged/receiver_org_map.parquet
    outputs/staged/events.parquet（新增派生列，原子重写）
    outputs/staged/fact_ledger.parquet（新增派生列，原子重写）
    outputs/validate/receiver_map_summary.json
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
from rapidfuzz import fuzz, process

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "code"))

import ledger_schema as S  # noqa: E402

STAGED = ROOT / "outputs" / "staged"
PANEL = STAGED / "panel"
VAL = ROOT / "outputs" / "validate"

# ---------------------------------------------------------------- 规范化工具

_STRIP_SUFFIX = (
    "报业传媒集团", "报业集团", "传媒集团", "日报社", "传媒有限公司", "有限责任公司",
    "股份有限公司", "有限公司", "新闻传媒中心", "融媒体中心", "传媒科技", "科技",
    "集团", "报社", "中心", "公司",
)


def core_name(name: str) -> str:
    """去掉机构后缀，得到可用于比对的「核心名」。仅用于比对证据，不用于最终判定。"""
    s = str(name or "").strip()
    s = s.replace("（", "(").replace("）", ")")
    if "(" in s:  # 括号内多为别名/补充信息，比对时先去掉
        s = s.split("(")[0]
    for suf in _STRIP_SUFFIX:
        if s.endswith(suf) and len(s) > len(suf):
            s = s[: -len(suf)]
            break
    return s


def name_variants(name: str) -> list[str]:
    """生成比对候选：原文、核心名、去括号原文。"""
    out = []
    raw = str(name or "").strip()
    if raw:
        out.append(raw)
    if "(" in raw.replace("（", "("):
        out.append(raw.replace("（", "(").split("(")[0])
    c = core_name(raw)
    if c and c not in out:
        out.append(c)
    return out


# ---------------------------------------------------------------- 人工逐条判定
# 结构：raw_name -> (official_name | None, method, approximation, needs_review, reason)
# official_name=None 时 method/approximation 说明未映射的类别。
CURATED: dict[str, tuple[str | None, str, str, bool, str]] = {
    # ===== 集团/报社 -> 其主报（media_map 里的「报刊本体」）=====
    "浙江日报报业集团": ("浙江日报", "manual_publisher_rule", "publisher_group_to_outlet", False,
                        "浙报集团为浙江日报报社集团，主报=浙江日报；且为 P58 申报方自身（self）"),
    "重庆日报报业集团": ("重庆日报", "manual_publisher_rule", "publisher_group_to_outlet", False,
                       "重庆日报报业集团主报=重庆日报；为 P26/P40/P41 申报方自身（self）"),
    "重庆日报报业集团重庆传媒审读监测中心": ("重庆日报", "manual_subsidiary_rule", "subsidiary_of_group", True,
                                "集团下属审读监测中心，非独立媒体；映射到集团主报仅为可观测性代理"),
    "重庆日报报业集团（都市热报社）": ("重庆日报", "manual_subsidiary_rule", "subsidiary_of_group", True,
                              "括号注明都市热报社，但都市热报不在 199 池；代理到集团主报"),
    "广州日报报业集团": ("广州日报", "manual_publisher_rule", "publisher_group_to_outlet", False,
                      "广州日报报业集团主报=广州日报；P35 申报方自身（self）"),
    "广西日报传媒集团": ("广西日报", "manual_publisher_rule", "publisher_group_to_outlet", False,
                      "广西日报传媒集团主报=广西日报；P36/P47 申报方自身（self）"),
    "湖北日报传媒集团": ("湖北日报", "manual_publisher_rule", "publisher_group_to_outlet", False,
                      "湖北日报传媒集团主报=湖北日报；P12 申报方自身（self）"),
    "海南日报有限责任公司": ("海南日报", "manual_publisher_rule", "publisher_group_to_outlet", False,
                        "海南日报社改制后的公司主体，出版海南日报；P48 申报方自身（self）"),
    "海南日报报业集团": ("海南日报", "manual_publisher_rule", "publisher_group_to_outlet", False,
                      "海南日报报业集团主报=海南日报；P48 申报方自身（self）"),
    "海南日报报业集团（海南日报有限责任公司）": ("海南日报", "manual_publisher_rule", "publisher_group_to_outlet", False,
                                    "同上是同一主体两种写法；P48 申报方自身（self）"),
    "四川日报报业集团": ("四川日报", "manual_publisher_rule", "publisher_group_to_outlet", False,
                      "四川日报报业集团主报=四川日报；P16 申报方自身（self）"),
    "江苏新华报业传媒集团有限公司": ("新华日报", "manual_group_flagship_rule", "publisher_group_to_outlet", True,
                            "新华报业传媒集团主报=新华日报（集团名与主报名不同），按集团旗舰媒体代理"),
    "北京日报报业集团": ("北京日报", "manual_publisher_rule", "publisher_group_to_outlet", False,
                      "北京日报报业集团主报=北京日报；P05 申报方自身（self）"),
    "河北日报报业集团": ("河北日报", "manual_publisher_rule", "publisher_group_to_outlet", False,
                      "河北日报报业集团主报=河北日报；P42 申报方自身（self）"),
    "贵阳日报传媒集团": (None, "unmapped_not_in_panel", "none", False,
                      "贵阳日报未入 199 池（池内「贵州日报」为省级党报，不同机构）；P59 申报方自身"),
    # ===== 具名外部接收方（F2 关键）=====
    "江西日报社": ("江西日报", "manual_publisher_rule", "publisher_group_to_outlet", False,
                "江西日报社=江西日报出版主体；P58 战略合作签约的接收方（外部机构）"),
    "西藏日报社": ("西藏日报", "manual_publisher_rule", "publisher_group_to_outlet", False,
                "西藏日报社=西藏日报出版主体；P58 战略合作签约的接收方（外部机构）"),
    "宁波日报报业集团": ("宁波日报", "manual_publisher_rule", "publisher_group_to_outlet", False,
                    "宁波日报报业集团主报=宁波日报；P58 战略合作签约的接收方（外部机构）"),
    "盐阜大众报报业集团": ("盐阜大众报", "manual_publisher_rule", "publisher_group_to_outlet", False,
                     "盐阜大众报报业集团主报=盐阜大众报；P58 战略合作签约的接收方（外部机构）"),
    "安徽日报报业集团": ("安徽日报", "manual_publisher_rule", "publisher_group_to_outlet", False,
                    "安徽日报报业集团主报=安徽日报；P58 战略合作签约的接收方（外部机构）"),
    "阜阳市融媒体中心": ("阜阳日报", "manual_media_center_rule", "city_media_center_to_outlet", True,
                  "市级融媒体中心（整合阜阳日报社等），与阜阳日报同城同源但非同一法人；仅作代理，F2 敏感性可剔"),
    "西藏传媒集团": ("西藏日报", "manual_subsidiary_rule", "subsidiary_of_group", True,
                 "西藏日报社旗下产业集团，签约方为西藏传媒集团（与西藏日报社同一媒体家族）；仅作代理"),
    # ===== media_map 内无对应媒体（unmapped，绝不强行映射）=====
    "昆明都市时报传媒有限责任公司": (None, "unmapped_not_in_panel", "none", False,
                          "都市时报不在 199 家抽样媒体池；P37 申报方自身"),
    "都市热报社": (None, "unmapped_not_in_panel", "none", False, "都市热报不在 199 池；P41 申报方自身"),
    "湖州市新闻传媒中心": (None, "unmapped_not_in_panel", "none", False,
                   "湖州市级融媒体中心，湖州相关媒体未入 199 池；P30 申报方自身"),
    "南京报业传媒集团": (None, "unmapped_not_in_panel", "none", False,
                   "南京日报/金陵晚报均未入 199 池（池内南京相关仅现代快报网/江南时报，非同一媒体）；P44 申报方自身"),
    "江苏扬子晚报有限公司": (None, "unmapped_not_in_panel", "none", False,
                     "扬子晚报未入 199 池；P45 申报方自身"),
    "新疆日报社（新疆报业传媒集团）": (None, "unmapped_not_in_panel", "none", False,
                            "新疆日报未入 199 池（池内「新疆网」为网站，非同一媒体）；P38 申报方自身"),
    "哈尔滨日报社": (None, "unmapped_not_in_panel", "none", True,
                 "哈尔滨日报未入 199 池；池内「哈尔滨新闻网」为同集团网站，非同一媒体，不代理"),
    "崇阳县融媒体中心": (None, "unmapped_not_in_panel", "none", True,
                   "县级融媒体中心，未入 199 池（P12 对外供给的接收方）"),
    "解放军新闻传播中心": (None, "unmapped_not_in_panel", "none", False,
                    "解放军报未入 199 池（媒体池「解放日报」为上海市委机关报，不同机构）；P02 申报方自身"),
    "中央纪委国家监委新闻传播中心": (None, "unmapped_not_in_panel", "none", False,
                            "主管媒体《中国纪检监察报》未入 199 池；P21 申报方自身"),
    "中国矿业报社": (None, "unmapped_not_in_panel", "none", False,
                 "《中国矿业报》未入 199 池；P03 申报方自身"),
    # ===== shard5/6 新出现（2026-11-24 补判，全部为申报方自身 publicity 行）=====
    "合肥日报传媒集团": ("合肥日报", "manual_publisher_rule", "publisher_group_to_outlet", False,
                    "合肥日报传媒集团主报=合肥日报；P31 申报方自身（self）"),
    "吉林日报社": ("吉林日报", "manual_publisher_rule", "publisher_group_to_outlet", False,
                "吉林日报社=吉林日报出版主体；P43 申报方自身（self）"),
    "大河传媒有限公司": ("大河报", "manual_operator_rule", "operating_company_of_outlet", True,
                   "大河传媒为《大河报》运营公司（非编辑部本体），仅作代理；P46 申报方自身（self）"),
    "上海报业集团": (None, "unmapped_not_single_outlet", "none", False,
                 "多主报集团（解放日报/文汇报/新民晚报），无法归一为单一 media_id；P55 申报方自身（self）"),
    "深圳报业集团": (None, "unmapped_not_single_outlet", "none", False,
                 "集团下属深圳特区报/商报/晚报均未入池，池内仅同集团网站「深圳新闻网」，不代理；P14 申报方自身"),
    "羊城晚报报业集团": (None, "unmapped_not_single_outlet", "none", False,
                   "羊城晚报未入池，池内「金羊网」为同集团网站，非同一媒体，不代理；P15 申报方自身"),
    "中国知识产权报社": (None, "unmapped_not_in_panel", "none", False,
                   "《中国知识产权报》未入 199 池；P04 申报方自身（self）"),
    "小学生拼音报社": (None, "unmapped_not_in_panel", "none", False,
                  "《小学生拼音报》未入 199 池；P07 申报方自身（self）"),
    # ===== 非媒体机构（技术公司 / 平台 / 党委机关）=====
    "中共吉林省委": (None, "unmapped_party_gov_body", "none", False,
                "省级党委机关（P43 事件把签约/共建方写成党委），非媒体机构也不做代理；"
                "按 Lead 裁决归 unresolved，不算数据错误"),
    "传播大脑科技（浙江）股份有限公司": (None, "unmapped_not_media", "none", False,
                              "媒体技术公司（P58 项目运营主体），非媒体本体；self 性质"),
    "顶端传媒科技（河南）有限公司": (None, "unmapped_not_media", "none", False,
                          "技术公司（顶端新闻运营主体），非报刊媒体本体；P11 申报方自身"),
    "新华移动": (None, "unmapped_not_media", "none", False, "新华网旗下移动科技公司，非媒体本体"),
    "趣看科技": (None, "unmapped_not_media", "none", False, "视频技术服务商，非媒体本体"),
    "杭州凡闻科技": (None, "unmapped_not_media", "none", False, "内容数据服务商，非媒体本体"),
    "飞猪": (None, "unmapped_not_media", "none", False, "阿里系在线旅游平台，非媒体本体"),
    "支付宝": (None, "unmapped_not_media", "none", False, "阿里系支付平台，非媒体本体"),
    # ===== 抽取缺陷（记录，不硬修）=====
    "中共吉林省委（景俊海）": (None, "unmapped_bad_receiver", "none", True,
                       "接收方被填成到访的省委书记个人，非机构；R5 要求 receiver 必须是机构，应回抽取端修（P43）"),
}


# 申报方自身不在 media_map、但明确隶属某个已映射集团的，给出「集团主报」作为 family 媒体。
# 仅当事件的接收方解析到同一 media_id 时判为 same_group（CE-F2-4），不计入外部 pair。
APPLICANT_FAMILY_MEDIA: dict[str, tuple[str, str]] = {
    "P41": ("重庆日报", "申报方「都市热报社」为重庆日报报业集团旗下都市热报，集团主报=重庆日报；"
                        "P41 的事件主体是集团，不是外部采用方（CE-F2-4 same_group）"),
}


def _ids(v) -> list[str]:
    """parquet 读回的 list 列是 ndarray；as_list 对 ndarray 会包成 [ndarray]，这里统一展开。"""
    if v is None:
        return []
    if isinstance(v, str):
        return [v] if v.strip() else []
    try:
        return [str(x) for x in list(v)]
    except TypeError:
        return []


def build_name_index(media_map: pd.DataFrame) -> tuple[dict[str, str], list[dict]]:
    """official_name -> media_id；重名 official_name 取 in_library 且 n_docs_total 最大者。"""
    mm = media_map.copy()
    mm["in_library"] = mm["in_library"].fillna(False).astype(bool)
    mm["_n"] = pd.to_numeric(mm.get("n_docs_total"), errors="coerce").fillna(-1)
    mm = mm.sort_values(["official_name", "in_library", "_n"], ascending=[True, False, False])
    dup_log: list[dict] = []
    index: dict[str, str] = {}
    for name, g in mm.groupby("official_name", sort=True):
        index[str(name)] = str(g["media_id"].iloc[0])
        if len(g) > 1:
            dup_log.append({
                "official_name": str(name),
                "chosen_media_id": str(g["media_id"].iloc[0]),
                "dropped_media_ids": [str(x) for x in g["media_id"].iloc[1:]],
                "rule": "prefer in_library=True then larger n_docs_total",
            })
    return index, dup_log


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--staged-dir", default=str(STAGED))
    ap.add_argument("--validate-dir", default=str(VAL))
    args = ap.parse_args()
    staged = Path(args.staged_dir)
    val = Path(args.validate_dir)
    val.mkdir(parents=True, exist_ok=True)

    events = pd.read_parquet(staged / "events.parquet")
    facts = pd.read_parquet(staged / "fact_ledger.parquet")
    media_map = pd.read_parquet(staged / "panel" / "media_map.parquet")
    projects = pd.read_parquet(staged / "projects.parquet")

    name_to_mid, dup_log = build_name_index(media_map)
    official_names = sorted(name_to_mid)

    # 1) 收集接收方名称清单（含被排除行，便于后续审计；统计以 in_ledger 行为准）
    ev = events.copy()
    # receiver_org_name 的 null 语义必须保留（R12：collective/unknown 必须 null），
    # 故只在临时列 _recv_key 上做"空名→空串"的匹配准备。
    ev["_recv_key"] = ev["receiver_org_name"].fillna("").astype(str)
    raw_names = sorted({n for n in ev["_recv_key"].tolist() if n.strip()})

    # CURATED 覆盖全部非空名称（新 shard 到齐后若出现新名称，这里会直接报错，强制人工判）
    missing = [n for n in raw_names if n not in CURATED]
    if missing:
        raise SystemExit(
            "CURATED 未覆盖以下接收方名称，请先人工判定再重跑：\n  " + "\n  ".join(missing)
        )

    # 2) 逐条生成映射行（含 rapidfuzz 证据）
    rows = []
    for raw in raw_names:
        official, method, approx, needs_review, reason = CURATED[raw]
        cand = None
        if official:
            official = str(official)
            if official not in name_to_mid:
                raise SystemExit(f"CURATED 指定了 media_map 中不存在的 official_name：{official!r}（raw={raw!r}）")
            score = float(fuzz.token_set_ratio(raw, official))
            media_id = name_to_mid[official]
            method = "exact_name" if core_name(raw) == core_name(official) and raw == official else method
        else:
            best = process.extract(raw, official_names, scorer=fuzz.token_set_ratio, limit=1)
            score = float(best[0][1]) if best else 0.0
            cand = best[0][0] if best else None
            media_id = None
        rows.append({
            "receiver_org_name_raw": raw,
            "matched_official_name": official,
            "media_id": media_id,
            "score": round(score, 1),
            "method": method,
            "needs_review": bool(needs_review),
            "approximation": approx,
            "reason": reason,
            "fuzz_best_candidate": cand,
            "n_events_in_ledger": int(((ev["in_ledger"].astype(bool)) & (ev["_recv_key"] == raw)).sum()),
            "n_events_excluded": int((~ev["in_ledger"].astype(bool) & (ev["_recv_key"] == raw)).sum()),
        })

    # 空名行单独成行（collective / unknown / 无接收方），不参与匹配但必须计数
    n_empty_all = int((ev["_recv_key"].str.strip() == "").sum())
    n_empty_ledger = int(((ev["_recv_key"].str.strip() == "") & ev["in_ledger"].astype(bool)).sum())
    rows.append({
        "receiver_org_name_raw": "",
        "matched_official_name": None,
        "media_id": None,
        "score": 0.0,
        "method": "no_name_in_event",
        "needs_review": False,
        "approximation": "none",
        "reason": "事件未具名接收方（collective/unknown 或 self 自述），按 R12 不建 pair；不参与匹配",
        "fuzz_best_candidate": None,
        "n_events_in_ledger": n_empty_ledger,
        "n_events_excluded": n_empty_all - n_empty_ledger,
    })

    mapping = pd.DataFrame(rows)
    # 附加媒体端属性（供 F2 判断可观测性）
    mm_small = media_map[["media_id", "official_name", "province", "city", "level",
                          "coverage_flag", "in_library", "is_eligible_2024h1"]].copy()
    mm_small["in_library"] = mm_small["in_library"].fillna(False).astype(bool)
    mapping = mapping.merge(mm_small, left_on="media_id", right_on="media_id", how="left")
    mapping = mapping.rename(columns={"official_name": "media_map_official_name"})

    # 3) 回填 events：resolved id / method / score / approximation / needs_review / self 判定
    mid_by_raw = dict(zip(mapping["receiver_org_name_raw"], mapping["media_id"]))
    method_by_raw = dict(zip(mapping["receiver_org_name_raw"], mapping["method"]))
    score_by_raw = dict(zip(mapping["receiver_org_name_raw"], mapping["score"]))
    approx_by_raw = dict(zip(mapping["receiver_org_name_raw"], mapping["approximation"]))
    review_by_raw = dict(zip(mapping["receiver_org_name_raw"], mapping["needs_review"]))
    reason_by_raw = dict(zip(mapping["receiver_org_name_raw"], mapping["reason"]))

    proj_app_mid = dict(zip(projects["project_id"].astype(str),
                            projects["applicant_media_id"]))
    proj_app_name = {str(r.project_id): str(r.applicant or "") for r in projects.itertuples(index=False)}

    ev = events.copy()
    # 只用于匹配的临时列：不得改写 receiver_org_name 本身的 null 语义
    #（曾 fillna("") 后写回，导致 13 条 collective 行从 null 变 ""，触发 C4/C8 假违规）
    ev["_recv_key"] = ev["receiver_org_name"].fillna("").astype(str)
    ev["receiver_media_id_resolved"] = ev["_recv_key"].map(
        lambda k: mid_by_raw.get(k) if isinstance(mid_by_raw.get(k), str) else None)
    ev["receiver_match_method"] = ev["_recv_key"].map(method_by_raw)
    ev["receiver_match_score"] = ev["_recv_key"].map(score_by_raw)
    ev["receiver_match_approximation"] = ev["_recv_key"].map(approx_by_raw)
    ev["receiver_match_needs_review"] = ev["_recv_key"].map(review_by_raw).fillna(False).astype(bool)
    ev["receiver_match_reason"] = ev["_recv_key"].map(reason_by_raw)
    ev["receiver_is_party_gov_body"] = ev["receiver_match_method"].map(
        lambda m: str(m).startswith("unmapped_party_gov_body"))

    fam_mid = {pid: name_to_mid.get(official) for pid, (official, _r) in APPLICANT_FAMILY_MEDIA.items()}

    def _pair_class(row: pd.Series) -> tuple[bool, str, str]:
        raw = str(row["receiver_org_name"] or "").strip()
        pid = str(row["project_id"])
        if not raw:
            return False, "no_receiver", "unresolved"
        mid = row["receiver_media_id_resolved"]
        if not isinstance(mid, str):
            app = proj_app_name.get(pid, "")
            if app and (raw == app or (core_name(raw) and core_name(raw) == core_name(app))):
                return True, "applicant_name_match", "self"
            return False, "none", "unresolved"
        app_mid = proj_app_mid.get(pid)
        if isinstance(app_mid, str) and mid == app_mid:
            return True, "applicant_media_id_match", "self"
        app = proj_app_name.get(pid, "")
        if app and (raw == app or (core_name(raw) and core_name(raw) == core_name(app))):
            return True, "applicant_name_match", "self"
        if fam_mid.get(pid) and mid == fam_mid[pid]:
            return True, "applicant_family_match", "same_group"
        return False, "none", "external"

    pc = ev.apply(_pair_class, axis=1)
    ev["receiver_is_self_pair"] = [b[0] for b in pc]
    ev["receiver_self_basis"] = [b[1] for b in pc]
    ev["receiver_pair_class"] = [b[2] for b in pc]

    ev_out = ev.drop(columns=["_recv_key"], errors="ignore")
    S.write_parquet_atomic(ev_out, staged / "events.parquet")
    S.write_parquet_atomic(mapping.drop(columns=["media_map_official_name"], errors="ignore"),
                           staged / "receiver_org_map.parquet")

    # 4) 回填 fact_ledger：接收方已解析媒体 ID 列表（外部 vs self 分开）
    #    合并键必须用 v1.2 的 fact_group_key（唯一）；fact_key 在多引证组间可能重名，
    #    用它 merge 会扇出（曾把 128 事实放大成 162 行），故禁止。
    ev_idx = ev.set_index("event_id")
    frows = []
    for rec in facts.itertuples(index=False):
        eids = _ids(getattr(rec, "evidence_ids", None))
        mids_ext, mids_self, unresolved = [], [], 0
        for eid in eids:
            if eid not in ev_idx.index:
                continue
            r = ev_idx.loc[eid]
            mid = r["receiver_media_id_resolved"] if isinstance(r["receiver_media_id_resolved"], str) else None
            if not mid:
                unresolved += 1
            elif bool(r["receiver_is_self_pair"]):
                mids_self.append(mid)
            else:
                mids_ext.append(mid)
        frows.append({
            "fact_group_key": getattr(rec, "fact_group_key", None),
            "receiver_media_ids": sorted(set(mids_ext)),
            "receiver_media_ids_self": sorted(set(mids_self)),
            "n_receiver_resolved_external": len(set(mids_ext)),
            "n_receiver_unresolved": int(unresolved),
        })
    fadd = pd.DataFrame(frows)
    # 幂等：丢弃上一次运行留下的派生列，避免 merge 生成 _x/_y 后缀
    derived = ["receiver_media_ids", "receiver_media_ids_self",
               "n_receiver_resolved_external", "n_receiver_unresolved"]
    facts_clean = facts.drop(columns=[c for c in derived if c in facts.columns])
    join_key = "fact_group_key" if "fact_group_key" in facts_clean.columns else "fact_key"
    facts2 = facts_clean.merge(fadd, on=join_key, how="left")
    if len(facts2) != len(facts_clean):
        raise SystemExit(
            f"fact_ledger 合并后行数不一致（{len(facts_clean)} -> {len(facts2)}），"
            f"合并键 {join_key!r} 不唯一，拒绝写出以避免事实账本被放大"
        )
    S.write_parquet_atomic(facts2, staged / "fact_ledger.parquet")

    # 5) 汇总（供报告与 F2 读取）
    led = ev[ev["in_ledger"].astype(bool)]
    resolved_external_rows = led[led["receiver_pair_class"] == "external"]
    summary = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "script": "code/resolve_receivers.py",
        "n_receiver_names_total": int(len(mapping)),
        "n_receiver_names_nonempty": int(len(raw_names)),
        "n_mapped": int(mapping["media_id"].notna().sum()),
        "n_unmapped": int(mapping["media_id"].isna().sum()),
        "match_rate_over_nonempty_names": round(float(mapping["media_id"].notna().sum() - 0) / max(len(raw_names), 1), 4),
        "by_method": mapping["method"].value_counts().to_dict(),
        "by_approximation": mapping["approximation"].value_counts().to_dict(),
        "n_needs_review": int(mapping["needs_review"].sum()),
        "duplicate_official_names_in_media_map": dup_log,
        "ledger": {
            "n_rows_in_ledger": int(len(led)),
            "n_rows_receiver_resolved_external": int(len(resolved_external_rows)),
            "n_rows_receiver_self": int(led["receiver_is_self_pair"].astype(bool).sum()),
            "pair_class_counts": led["receiver_pair_class"].value_counts().to_dict(),
            "n_rows_self": int((led["receiver_pair_class"] == "self").sum()),
            "n_rows_same_group": int((led["receiver_pair_class"] == "same_group").sum()),
            "n_rows_external": int((led["receiver_pair_class"] == "external").sum()),
            "n_rows_unresolved": int((led["receiver_pair_class"] == "unresolved").sum()),
            "n_rows_no_name": int((led["receiver_org_name"].str.strip() == "").sum()),
            "n_distinct_external_media": int(resolved_external_rows["receiver_media_id_resolved"].nunique()),
            "n_distinct_pairs_external": int(
                resolved_external_rows[["project_id", "receiver_media_id_resolved"]].drop_duplicates().shape[0]),
            "n_distinct_pairs_self_or_group": int(
                led[led["receiver_pair_class"].isin(["self", "same_group"])][["project_id", "receiver_media_id_resolved"]]
                .dropna().drop_duplicates().shape[0]),
        },
        "facts": {
            "n_facts": int(len(facts2)),
            "n_facts_with_external_resolved_receiver": int((facts2["n_receiver_resolved_external"].fillna(0) > 0).sum()),
            "n_facts_with_unresolved_receiver": int((facts2["n_receiver_unresolved"].fillna(0) > 0).sum()),
        },
        "discipline": [
            "unmapped 单列，绝不当 0；不对 media_map 之外的机构做代理",
            "同一媒体 vs 同集团/同城市 分开标注 approximation，F2 可做敏感性剔除（needs_review 行）",
            "不改抽取源 jsonl；只新增派生列",
        ],
    }
    (val / "receiver_map_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    print(json.dumps({k: summary[k] for k in
                      ("n_receiver_names_total", "n_mapped", "n_unmapped",
                       "match_rate_over_nonempty_names", "by_method", "by_approximation",
                       "n_needs_review", "ledger", "facts")},
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
