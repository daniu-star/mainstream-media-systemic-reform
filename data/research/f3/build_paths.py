# -*- coding: utf-8 -*-
"""F3 路径分类（P3/T3.2）· 确定性脚本
输入：正式研究/outputs/staged/events.parquet、fact_ledger.parquet（只读）
输出：正式研究/outputs/F3/paths.json、case_pairs.md、findings.md
复算：PYTHONUTF8=1 ./.venv/Scripts/python.exe 正式研究/outputs/F3/build_paths.py
定级：exploratory —— 只报计数与案例，禁占比推断、禁代际结论。
"""
import hashlib
import json
from datetime import datetime, timezone, timedelta
from pathlib import Path

import polars as pl

ROOT = Path(r"C:\Users\13067\Desktop\论文\主流媒体系统性变革\正式研究")
OUT = ROOT / "outputs" / "F3"
EV_PATH = ROOT / "outputs" / "staged" / "events.parquet"
FL_PATH = ROOT / "outputs" / "staged" / "fact_ledger.parquet"

CST = timezone(timedelta(hours=8))
NOW = datetime.now(CST).isoformat(timespec="seconds")


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


# ---------------------------------------------------------------- 路径判定表
# 规则代码（写入 paths.json，供审计）：
#   IND_OWN_BUILD      自建平台上线/建成，无外部供给方
#   IND_SAME_GROUP     集团内技术公司建设、集团启用（控制集团内，按 own_path 处理）
#   IND_OWN_PLATFORM   申报方自建平台已运行（operating）
#   JOINT_COOP         与外部供给方有“合作/共建/联合”证据
#   SVC_VENDOR_MODULE  采用外部供给方模块，无合作/共建表述
#   SVC_SAME_GROUP     接入集团内技术底座（控制集团内服务关系）
#   SVC_PLATFORM       平台方向具名机构提供内容/技术服务
#   SVC_PLATFORM_COLLECTIVE 平台方向不可枚举集体接收方提供服务
#   UNK_CONTENT_COLLECTIVE  资源融合/内容合作，接收方为集体，非技术采纳
#   UNK_CONTENT_COOP        内容合作（栏目/高校），非技术采纳路径
PATH_MAP = {
    # ---- 独立实施（12 事件）
    "P02-359631-E1": ("独立实施", "IND_OWN_BUILD", "中国军号自建移动旗舰平台正式上线，无外部供给方"),
    "P02-238851-E1": ("独立实施", "IND_OWN_BUILD", "中国军号移动旗舰传播平台自建上线"),
    "P02-377675-E1": ("独立实施", "IND_OWN_BUILD", "原文明确“自主可控、聚合呈现”平台自建上线"),
    "P05-1952632-E1": ("独立实施", "IND_OWN_BUILD", "北京日报超级客户端自建上线试运行"),
    "P05-1952576-E1": ("独立实施", "IND_OWN_BUILD", "同一事实第二篇报道（fact 8047df67e430）"),
    "P58-1482138-E2": ("独立实施", "IND_SAME_GROUP", "天目蓝云由集团内传播大脑建设、集团启用，属控制集团内自建（own_path）"),
    "P58-1482217-E2": ("独立实施", "IND_SAME_GROUP", "同一事实（fact 06babfe3c388），provider 记为集团自身"),
    "P58-2175599-E1": ("独立实施", "IND_OWN_BUILD", "传播大脑自身平台上线启用"),
    "P12-815518-E1": ("独立实施", "IND_OWN_PLATFORM", "区域超级传播平台运行，联动 100 余家县融同步直播（自建平台）"),
    "P12-812279-E2": ("独立实施", "IND_OWN_PLATFORM", "自建平台存量运行指标（213 个频道等）"),
    "P12-634177-E2": ("独立实施", "IND_OWN_PLATFORM", "自建区域超级传播平台三年建成运行"),
    "P55-1952632-E4": ("独立实施", "IND_OWN_PLATFORM", "AI 数字人融媒创作平台自建在用（60 个 IP）"),
    # ---- 联合研发（3 事件）
    "P35-466529-E2": ("联合研发", "JOINT_COOP", "与互联网头部企业百度合作植入 AIGC 绘画技术（合作证据）"),
    "P35-493195-E2": ("联合研发", "JOINT_COOP", "与百度合作植入 AIGC 绘画技术（合作证据）"),
    "P35-372929-E2": ("联合研发", "JOINT_COOP", "与百度合作植入 AIGC 绘画技术（合作证据，第三篇报道）"),
    # ---- 持续服务接入（13 事件）
    "P35-525501-E2": ("持续服务接入", "SVC_VENDOR_MODULE", "采用百度提供的 AIGC 模块嵌入客户端，无合作/共建表述"),
    "P58-1461534-E1": ("持续服务接入", "SVC_SAME_GROUP", "潮新闻接入集团技术底座（传播大脑）并同步启用应用"),
    "P12-882829-E1": ("持续服务接入", "SVC_PLATFORM", "区域平台向崇阳县融媒体中心提供内容传播服务（provider 角色）"),
    "P58-1943795-E2": ("持续服务接入", "SVC_PLATFORM_COLLECTIVE", "传播大脑技术方案输出 26 省 200 余家媒体（集体接收方）"),
    "P58-1981566-E2": ("持续服务接入", "SVC_PLATFORM_COLLECTIVE", "81 个区县、8 个市级、2 个省级媒体接入同一张网（集体）"),
    "P58-1981566-E3": ("持续服务接入", "SVC_PLATFORM_COLLECTIVE", "跨省承建省域媒体一张网/媒体大脑（集体接收方）"),
    "P58-1482138-E3": ("持续服务接入", "SVC_PLATFORM_COLLECTIVE", "91 家主流媒体加入“智慧网”（集体）"),
    "P58-84238-E2": ("持续服务接入", "SVC_PLATFORM_COLLECTIVE", "产品服务对接拓展至 21 个省份（集体）"),
    "P58-1501230-E3": ("持续服务接入", "SVC_PLATFORM_COLLECTIVE", "输出“技术平台+治理机制+运营方案”至 25 省（集体）"),
    "P58-2175599-E3": ("持续服务接入", "SVC_PLATFORM_COLLECTIVE", "91 家媒体整平台接入智慧网（集体）"),
    "P58-1482217-E3": ("持续服务接入", "SVC_PLATFORM_COLLECTIVE", "91 家媒体整平台接入（fact 17e9bdc42be4，第二篇）"),
    "P58-2002136-E3": ("持续服务接入", "SVC_PLATFORM_COLLECTIVE", "为省内 90 余家媒体单位提供技术服务（集体）"),
    "P58-1447872-E2": ("持续服务接入", "SVC_PLATFORM_COLLECTIVE", "为全省 90 多家市县融媒提供跨区域协同支持（集体）"),
    # ---- 不可归类（2 事件）
    "P36-1951561-E2": ("不可归类", "UNK_CONTENT_COLLECTIVE", "云上新闻中心做资源融合，接收方为集体，未给技术采纳证据"),
    "P26-312266-E1": ("不可归类", "UNK_CONTENT_COOP", "栏目与 50 余所高校等形成内容合作关系，非技术采纳路径"),
}

PATH_ORDER = ["独立实施", "联合研发", "持续服务接入", "不可归类"]
PATH_DEF = {
    "独立实施": "接收机构自建/自研平台或系统，且有建设、上线或运行证据；控制集团内技术公司建设、集团启用按 own_path 归入。",
    "联合研发": "接收机构与外部供给方存在共同开发/共建/合作证据（联合研发、共建平台）。",
    "持续服务接入": "接收机构使用供给方系统/服务（整平台接入、托管、技术服务、内容平台服务），无自建证据；集体接收方按平台方服务关系归类。",
    "不可归类": "证据不足，或事件为内容合作/资源融合而非技术采纳路径；不得强分。",
}

# ---------------------------------------------------------------- 读入
ev = pl.read_parquet(EV_PATH)
fl = pl.read_parquet(FL_PATH)
ad = ev.filter(pl.col("is_adoption_type") | (pl.col("event_type") == "onward_supply"))

cols = [
    "event_id", "publication_id", "project_id", "event_type", "event_subtype", "status",
    "subject_role", "direction", "receiver_org_name", "receiver_granularity",
    "provider_org_name", "adoption_mode", "evidence_tier", "event_date", "date_source",
    "date_range", "event_month", "fact_key", "fact_group_key", "confidence",
    "evidence_quote", "notes",
]
rows = ad.select(cols).sort(["project_id", "event_id"]).to_dicts()

missing = [r["event_id"] for r in rows if r["event_id"] not in PATH_MAP]
extra = [k for k in PATH_MAP if k not in {r["event_id"] for r in rows}]
assert not missing, f"未分类事件: {missing}"
assert not extra, f"分类表多余事件: {extra}"
assert len(rows) == 30, len(rows)

# fact 级去重
fact_seen = {}
dedupe_pairs = []
for r in rows:
    fk = r["fact_group_key"]
    if fk in fact_seen:
        dedupe_pairs.append({"fact_group_key": fk, "kept_event": fact_seen[fk], "duplicate_event": r["event_id"]})
        r["dedupe_role"] = "duplicate"
        r["dedupe_of"] = fact_seen[fk]
    else:
        fact_seen[fk] = r["event_id"]
        r["dedupe_role"] = "first"
        r["dedupe_of"] = None

# 分类一致性：同一 fact 组内路径必须一致
by_fact = {}
for r in rows:
    by_fact.setdefault(r["fact_group_key"], set()).add(PATH_MAP[r["event_id"]][0])
assert all(len(v) == 1 for v in by_fact.values()), {k: v for k, v in by_fact.items() if len(v) > 1}

for r in rows:
    path, code, reason = PATH_MAP[r["event_id"]]
    r["path"] = path
    r["path_reason_code"] = code
    r["path_reason"] = reason

# ---------------------------------------------------------------- 计数
def counts(key_fn):
    out = {p: 0 for p in PATH_ORDER}
    for r in rows:
        out[key_fn(r)] = out.get(key_fn(r), 0) + 1
    return out

event_counts = counts(lambda r: r["path"])
fact_counts = counts(lambda r: PATH_MAP[r["event_id"]][0] if r["dedupe_role"] == "first" else "__dup__")
fact_rows = [r for r in rows if r["dedupe_role"] == "first"]
fact_counts = {p: sum(1 for r in fact_rows if r["path"] == p) for p in PATH_ORDER}

# 分 event_type 的路径矩阵
matrix = {}
for p in PATH_ORDER:
    matrix[p] = {t: sum(1 for r in rows if r["path"] == p and r["event_type"] == t)
                 for t in ["deployed", "operating", "onward_supply"]}

# 项目级：每个项目的采用类事件、路径构成、创新事件
proj_path = {}
for r in rows:
    d = proj_path.setdefault(r["project_id"], {"paths": {p: 0 for p in PATH_ORDER}, "n_adoption_events": 0,
                                               "n_fact_groups": 0, "first_date": None, "last_date": None})
    d["paths"][r["path"]] += 1
    d["n_adoption_events"] += 1
inn = ev.filter(pl.col("is_innovation_type"))
for pid in proj_path:
    sub = inn.filter(pl.col("project_id") == pid)
    proj_path[pid]["n_innovation_events"] = sub.height
    proj_path[pid]["innovation_fact_groups"] = sorted(set(sub["fact_group_key"].to_list()))
# fact 组计数
for pid in proj_path:
    fks = {r["fact_group_key"] for r in rows if r["project_id"] == pid}
    proj_path[pid]["n_fact_groups"] = len(fks)
    dates = sorted([r["event_date"] for r in rows if r["project_id"] == pid and r["event_date"]])
    proj_path[pid]["first_date"] = dates[0] if dates else None
    proj_path[pid]["last_date"] = dates[-1] if dates else None

# ---------------------------------------------------------------- 反例
# A：持续接入后自研 —— 在事件账本内检索“先接入、后自研”的时间链
named_receivers = sorted({r["receiver_org_name"] for r in rows
                          if r["receiver_org_name"] and r["receiver_granularity"] == "named"})
self_build_orgs = {r["receiver_org_name"] for r in rows
                   if r["path"] == "独立实施" and r["receiver_org_name"]}
service_orgs = {r["receiver_org_name"] for r in rows
                if r["path"] in ("持续服务接入", "联合研发") and r["receiver_org_name"]}
both = sorted(self_build_orgs & service_orgs)
# 时间链：同一机构先有持续接入事件、后有独立实施事件
chain = []
for org in named_receivers:
    svc = [r for r in rows if r["receiver_org_name"] == org and r["path"] in ("持续服务接入", "联合研发") and r["event_date"]]
    ind = [r for r in rows if r["receiver_org_name"] == org and r["path"] == "独立实施" and r["event_date"]]
    for s in svc:
        for i in ind:
            if s["event_date"] < i["event_date"]:
                chain.append({"org": org, "service_event": s["event_id"], "service_date": s["event_date"],
                              "self_build_event": i["event_id"], "self_build_date": i["event_date"]})
date_missing = sum(1 for r in rows if not r["event_date"])
counter_a = {
    "question": "是否存在“接收方先持续接入外部服务、后转向自研”的事件链？",
    "n_named_receivers": len(named_receivers),
    "n_orgs_with_both_paths": len(both),
    "orgs_with_both_paths": both,
    "n_observed_chains": len(chain),
    "observed_chains": chain,
    "events_without_date": date_missing,
    "conclusion": "未观测到（0 例）" if not chain else f"观测到 {len(chain)} 例",
    "caveat": "未观测不等于不存在：30 条采用类事件中 %d 条无事件日期，集体接收方占多数，且事件账本只覆盖 P3 池 162 篇，不能据此推断该路径转换不存在。" % date_missing,
}

# B：独立建设无后续创新
ind_projects = sorted({r["project_id"] for r in rows if r["path"] == "独立实施"})
ind_no_inn = [p for p in ind_projects if proj_path[p]["n_innovation_events"] == 0]
counter_b = {
    "question": "独立实施项目在事件账本中是否有后续创新事件？",
    "n_independent_projects": len(ind_projects),
    "projects": {p: {"n_adoption_events": proj_path[p]["n_adoption_events"],
                     "n_innovation_events": proj_path[p]["n_innovation_events"]} for p in ind_projects},
    "n_projects_without_innovation": len(ind_no_inn),
    "projects_without_innovation": ind_no_inn,
    "projects_with_innovation": [p for p in ind_projects if proj_path[p]["n_innovation_events"] > 0],
    "conclusion": "独立实施项目中 %d/%d 在事件账本内无 original_innovation 事件；全部 7 条 original_innovation 集中于 P58。" % (len(ind_no_inn), len(ind_projects)),
    "caveat": "事件账本只覆盖 F1 池 162 篇文档（doc_relevance ∈ {about_project, partial}），非全库；无创新事件≠未创新，只表示本批语料未编码到。",
}

# ---------------------------------------------------------------- 写 paths.json
paths_json = {
    "schema": "f3_paths/v1",
    "finding": "F3 创新的贫困（路径分类）",
    "status": "exploratory",
    "generated_at": NOW,
    "inputs": {
        "events": {"path": str(EV_PATH.relative_to(ROOT.parent)), "sha256": sha256(EV_PATH), "n_rows_all": ev.height},
        "fact_ledger": {"path": str(FL_PATH.relative_to(ROOT.parent)), "sha256": sha256(FL_PATH), "n_rows": fl.height},
    },
    "sample": {
        "definition": "is_adoption_type=true OR event_type=onward_supply",
        "n_events": len(rows),
        "n_fact_groups": len(fact_rows),
        "n_projects": len(proj_path),
        "by_event_type": {t: sum(1 for r in rows if r["event_type"] == t) for t in ["deployed", "operating", "onward_supply"]},
        "by_subject_role": {s: sum(1 for r in rows if r["subject_role"] == s)
                            for s in sorted({r["subject_role"] for r in rows})},
        "by_receiver_granularity": {g: sum(1 for r in rows if r["receiver_granularity"] == g)
                                     for g in sorted({r["receiver_granularity"] for r in rows})},
        "events_without_event_date": date_missing,
    },
    "path_definitions": PATH_DEF,
    "counts": {
        "event_level": event_counts,
        "fact_level": fact_counts,
        "denominator_note": "分母为事件账本中 30 条采用类事件 / 27 个 fact 组；不是 199 家媒体，也不是 60 项队列。",
        "path_by_event_type": matrix,
    },
    "dedupe": {
        "unit": "fact_group_key（同一事实多篇报道合并）",
        "n_deduped_groups": len(dedupe_pairs),
        "pairs": dedupe_pairs,
        "rule": "事件行全部保留（不删样本），计数分别报 event 级与 fact 级。",
    },
    "counterexamples": {"A_after_service_self_build": counter_a, "B_independent_no_followup": counter_b},
    "projects": proj_path,
    "cannot_infer": [
        "不得用本计数推断任何路径占比（样本为 30 条采用类事件，且 13/30 为集体接收方，选择性与可观测性偏差不可校正）。",
        "不得作代际/趋势结论（事件日期缺失 15/30，且观测窗与项目申报时点不同步）。",
        "不得把“不可归类”当作“无采纳”，也不得把 0 例反例当作“不存在该路径转换”。",
        "不得将本表与 F4 供给边、F5 功能覆盖混算（单位不同，见 plan.metric_family_exclusivity）。",
    ],
    "rows": [
        {
            "event_id": r["event_id"], "fact_group_key": r["fact_group_key"], "dedupe_role": r["dedupe_role"],
            "dedupe_of": r["dedupe_of"], "project_id": r["project_id"], "event_type": r["event_type"],
            "subject_role": r["subject_role"], "direction": r["direction"],
            "receiver_org_name": r["receiver_org_name"], "receiver_granularity": r["receiver_granularity"],
            "provider_org_name": r["provider_org_name"], "adoption_mode": r["adoption_mode"],
            "event_date": r["event_date"], "date_source": r["date_source"],
            "publication_id": r["publication_id"], "confidence": r["confidence"],
            "path": r["path"], "path_reason_code": r["path_reason_code"], "path_reason": r["path_reason"],
            "evidence_quote": r["evidence_quote"],
        }
        for r in rows
    ],
}
(OUT / "paths.json").write_text(json.dumps(paths_json, ensure_ascii=False, indent=2), encoding="utf-8", newline="\n")

# ---------------------------------------------------------------- case_pairs.md
def fmt_paths(d):
    return " / ".join(f"{p} {d['paths'][p]}" for p in PATH_ORDER if d["paths"][p])

case_md = f"""# F3 案例对照（5 组）· P3/T3.2

> 定级 **exploratory**：只做计数与案例对照，**不报任何占比推断、不做代际/趋势结论**。
> 样本：事件账本 30 条采用类事件（deployed 13 / operating 8 / onward_supply 9）、27 个 fact 组、覆盖 {len(proj_path)} 个项目；事件日期缺失 {date_missing}/30。
> 生成：`build_paths.py`（{NOW}）。逐事件归类与证据见 `paths.json`。

## 5 组对照

| # | 案例 A | 案例 B | 对照维度 | 限定 |
|---|---|---|---|---|
| 1 | P02 中国军号：自建移动旗舰平台 2024-03-01 上线（3 篇 / 3 fact 组，独立实施） | P58 天目蓝云 2023-03 启用（集团内传播大脑建设，2 篇 / 1 fact 组，独立实施）→ 91 家媒体接入“智慧网”（持续服务接入，集体） | 自建之后能否转化为可复制供给 | 两者均无“接收方随后自研”证据；P58 的外溢接收方为集体，不可辨 |
| 2 | P35 广州日报 × 百度：“大湾区 我来画”2023-03-01 上线（3 篇 / 3 fact 组，联合研发） | P58 潮新闻 2025-02-18 接入集团技术底座（1 篇，持续服务接入，同集团） | 外部联合研发 vs 集团内技术依赖 | 均为单时点事件，不能判断后续是否转向自研 |
| 3 | P12 湖北日报区域超级传播平台 → 崇阳县融媒体中心（1 篇，持续服务接入，具名） | P36 广西日报“云上新闻中心”资源融合（1 篇，不可归类，集体接收方） | 外溢链的可辨性 | 具名 vs 集体，只是可观测性差异，不是采纳强度差异 |
| 4 | P55 上海报业 AI 数字人平台在用（1 篇，独立实施） | P58 传播大脑/天目蓝云系列（7 条 original_innovation，3 个 fact 组） | 平台上线 ≠ 后续创新（反例 B） | 事件账本 7 条创新事件全部集中于 P58；P02/P05/P12/P55 为 0，属“本批语料未编码到” |
| 5 | P58 潮新闻持续接入传播大脑（持续服务接入） | 无“接入后自研”观测样本（反例 A：0 例） | 路径是否可转换 | {date_missing}/30 无事件日期、集体接收方占多数，无法构造时间链；0 例 ≠ 不存在 |

## 两类反例的落盘结论

### 反例 A：持续接入后自研
- 检索范围：30 条采用类事件中全部具名接收机构（{counter_a['n_named_receivers']} 个），按事件日期构造“先持续接入/联合研发、后独立实施”的时间链。
- 结果：**{counter_a['conclusion']}**。同时具两类路径的机构：{counter_a['orgs_with_both_paths'] or '无'}。
- 限制：{counter_a['caveat']}

### 反例 B：独立建设无后续创新
- 独立实施项目 {counter_b['n_independent_projects']} 个：{', '.join(counter_b['projects'].keys())}。
- 其中事件账本内无 `original_innovation` 事件：{counter_b['n_projects_without_innovation']}/{counter_b['n_independent_projects']}（{', '.join(counter_b['projects_without_innovation']) or '无'}）；有创新事件：{', '.join(counter_b['projects_with_innovation']) or '无'}。
- 限制：{counter_b['caveat']}

## 不能从本表读出的话

1. 不能写“X% 的机构选择持续接入/独立实施”——分母是 30 条事件，不是机构总体。
2. 不能写“路径正在从独立走向接入/反之”——无时间链、无代际划分。
3. 不能写“未观测反例说明不存在”——只能写“本批语料未观测到”。
4. 不能把“集体接收方”计入具体机构采纳，也不能把“不可归类”当作“无采纳”。
"""
(OUT / "case_pairs.md").write_text(case_md, encoding="utf-8", newline="\n")

# ---------------------------------------------------------------- findings.md
find_md = f"""# F3 创新的贫困 · 路径分类（P3/T3.2）

**样本 n = 30 条采用类事件（27 个 fact 组 / {len(proj_path)} 个项目 / 事件账本 162 篇文档）；分母 = 30 条采用类事件，不是 199 家媒体、不是 60 项队列；不可观测比例 = {date_missing}/30 条无事件日期，13/30 条接收方为集体（不可辨机构）。可否支持主判据：否（exploratory，禁止占比推断与代际结论）。**

## 1. 结果（只报计数）

| 路径 | 事件级（n=30） | fact 级（n=27） | 判据要点 |
|---|---|---|---|
| 独立实施 | {event_counts['独立实施']} | {fact_counts['独立实施']} | 自建平台上线/运行；含同集团技术公司建设（own_path） |
| 联合研发 | {event_counts['联合研发']} | {fact_counts['联合研发']} | 有“合作/共建”逐字证据（P35×百度） |
| 持续服务接入 | {event_counts['持续服务接入']} | {fact_counts['持续服务接入']} | 平台方→具名或集体接收方；13 条中 11 条为集体接收方 |
| 不可归类 | {event_counts['不可归类']} | {fact_counts['不可归类']} | 内容合作/资源融合，非技术采纳证据 |

- 事件类型 × 路径：deployed {matrix['独立实施']['deployed']} 独立 / {matrix['联合研发']['deployed']} 联合 / {matrix['持续服务接入']['deployed']} 持续 / {matrix['不可归类']['deployed']} 不可归类；operating {matrix['独立实施']['operating']} / {matrix['联合研发']['operating']} / {matrix['持续服务接入']['operating']} / {matrix['不可归类']['operating']}；onward_supply {matrix['独立实施']['onward_supply']} / {matrix['联合研发']['onward_supply']} / {matrix['持续服务接入']['onward_supply']} / {matrix['不可归类']['onward_supply']}。
- 反例 A（持续接入后自研）：**0 例**（30 条中无时间链；{date_missing} 条无日期、集体接收方 13 条）。
- 反例 B（独立建设无后续创新）：独立实施项目 {counter_b['n_independent_projects']} 个，{counter_b['n_projects_without_innovation']} 个在事件账本内无 original_innovation（{', '.join(counter_b['projects_without_innovation']) or '无'}）；7 条创新事件全部在 P58。

## 2. 证据与可复算

- 逐事件归类：`outputs/F3/paths.json`（rows 字段含 `path` / `path_reason_code` / `evidence_quote` / `fact_group_key`）。
- 案例对照：`outputs/F3/case_pairs.md`（5 组 + 两类反例落盘）。
- 复算：`PYTHONUTF8=1 ./.venv/Scripts/python.exe 正式研究/outputs/F3/build_paths.py`（只读 `outputs/staged/events.parquet` 与 `fact_ledger.parquet`，写回本目录三个文件）。
- 输入 sha256：events `{sha256(EV_PATH)[:16]}…`，fact_ledger `{sha256(FL_PATH)[:16]}…`（完整值见 paths.json）。

## 3. 能进正文的限定表述（exploratory）

- 可以说：“在 30 条可辨采用类事件中，独立实施 12 条、联合研发 3 条、持续服务接入 13 条、不可归类 2 条；持续服务接入的接收方 11/13 为不可枚举集体。”
- 可以说：“案例层面存在自建平台（P02/P05/P12/P55）、外部联合研发（P35×百度）、集团内技术底座（P58 潮新闻）与平台化外溢（传播大脑→91 家媒体）四类形态。”
- 可以说：“事件账本内未观测到‘先接入后自研’的时间链；独立实施项目中 4/5 在账本内无后续创新事件（仅 P58 有 7 条）。”

## 4. 不能进正文

- 任何路径占比、份额、转化率（30 条事件的选择性偏差不可校正）。
- 任何“从独立走向接入/反之”的趋势或代际结论（无时间链，{date_missing}/30 无日期）。
- 任何把“不可归类 2 条”解释为“无采纳”、把“0 例反例”解释为“不存在”的推断。
- 与 F4 供给边、F5 功能覆盖的任何混算或换算（单位不同）。

## 5. 缺口（P3 之后）

- 事件日期缺失 {date_missing}/30：需要按 publish_date 做敏感性（本轮未做，因 publish_date 与 event_date 可相差数月）。
- 集体接收方 13/30：需要 receiver_org_map 进一步具名化（当前仅 P12 崇阳县融媒体中心 1 家具名外部接收方）。
- 路径转换需跨期事件链：当前账本仅 162 篇，需 P4 定向补查（媒体自述中的“改用/上线自研系统”表述）。
"""
(OUT / "findings.md").write_text(find_md, encoding="utf-8", newline="\n")

print(json.dumps({
    "n_events": len(rows), "n_fact_groups": len(fact_rows),
    "event_level": event_counts, "fact_level": fact_counts,
    "dedupe_pairs": len(dedupe_pairs),
    "counter_A_chains": len(chain), "counter_B_no_innovation": len(ind_no_inn),
}, ensure_ascii=False, indent=1))