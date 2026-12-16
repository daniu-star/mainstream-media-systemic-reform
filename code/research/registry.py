"""T0.2 项目库与别名库：锚点 1951603 的 60 项创新案例 -> projects.parquet / aliases.parquet。

输入
----
`01_数据勘察/anchor_1951603_body.txt`（广西日报 2024-09-02 名单报道正文，单行 2,740 字）
`outputs/staged/documents.parquet` / `filtered.parquet`（ingest.py 产出）
`postgresql://.../media_crawl` 的 media 表（申报单位 -> media_id 映射）

产出
----
`outputs/staged/projects.parquet`：60 行，字段 project_id/序号/项目名/申报单位/推荐单位/类别/备注
    + recognition/recognition_source/observability/applicant_media_id/alias_count 等。
`outputs/staged/aliases.parquet`：别名表（全称/简称/产品名/平台名/栏目名/英文/错拼/变体）。
`outputs/audit/alias_conflicts.md`：全库别名冲突清单（每个别名在全库标题中的命中与误配样例）。
`outputs/audit/registry_report.json`：解析结果、类别计数、映射统计、别名统计。

设计
----
1. 解析锚点：名单是"序号 类别 名称 申报单位 推荐单位"顺序排列的连续文本（无换行），
   用"序号 + 紧跟五个类别之一"切记录；每条尾部两个 token 分别是推荐单位、申报单位，
   其余部分 join 回项目名（项目名可能含空格，如"媒体+文旅融合 打造“三村”品牌"）。
2. 别名 = 人工策展 + 规则派生。人工策展覆盖简称/产品名/栏目名/英文名/常见变体；
   规则派生补全称、去书名号/引号版本、破折号后半段。
3. 冲突检查：对每个别名在全库 2,220,249 条标题上做子串匹配，统计命中数、命中媒体数、
   是否来自申报单位旗下媒体，并抽 3 条"非申报媒体"样例供人工判读；正文侧只查 6,716 篇筛选池。
4. observability 只是粗判（按候选稿量），T0.8 用 retrieval_log 校准。

用法
----
    PYTHONUTF8=1 ./.venv/Scripts/python.exe 正式研究/code/registry.py --dry-run
    PYTHONUTF8=1 ./.venv/Scripts/python.exe 正式研究/code/registry.py            # 建库 + 冲突扫描
    PYTHONUTF8=1 ./.venv/Scripts/python.exe 正式研究/code/registry.py --no-scan   # 只建库
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import sys
import time
from pathlib import Path

import duckdb
import pandas as pd

CODE = Path(__file__).resolve()
ROOT = CODE.parents[1]
PROJECT = ROOT.parent
STAGED = ROOT / "outputs" / "staged"
AUDIT = ROOT / "outputs" / "audit"
ANCHOR = ROOT / "01_数据勘察" / "anchor_1951603_body.txt"
DOCUMENTS = STAGED / "documents.parquet"
FILTERED = STAGED / "filtered.parquet"
PROJECTS = STAGED / "projects.parquet"
ALIASES = STAGED / "aliases.parquet"
REPORT = AUDIT / "registry_report.json"
CONFLICTS_MD = AUDIT / "alias_conflicts.md"

SCRIPT_VERSION = "1.0.0"
ANCHOR_PUBLICATION_ID = 1951603

CATEGORIES = [
    "全媒体传播建设类",
    "内容供给创新类",
    "运营服务模式创新类",
    "数字技术应用类",
    "体制机制创新类",
]
CATEGORY_SHORT = {
    "全媒体传播建设类": "传播建设",
    "内容供给创新类": "内容供给",
    "运营服务模式创新类": "运营服务",
    "数字技术应用类": "数字技术",
    "体制机制创新类": "体制机制",
}
EXPECTED_CATEGORY_COUNTS = {"传播建设": 17, "内容供给": 21, "运营服务": 12, "数字技术": 7, "体制机制": 3}

# ---------------------------------------------------------------------------
# 人工策展别名：(别名, 类型, 初始风险, 备注)
# 类型：全称 / 简称 / 产品名 / 平台名 / 栏目名 / 行动名 / 英文 / 变体 / 错拼
# 风险：low 低 / medium 中 / high 高（表示该字符串在通用语境中常见，直接检索易误配）
# ---------------------------------------------------------------------------
ALIAS_SPECS: dict[int, list[tuple[str, str, str, str]]] = {
    1: [("证券时报智媒体平台", "全称", "low", ""), ("证券时报智媒体", "简称", "low", ""),
        ("智媒体平台", "平台名", "high", "通用词，需与证券时报/深圳共现")],
    2: [("中国军号客户端", "全称", "low", ""), ("中国军号", "简称", "low", "")],
    3: [("地矿智媒大数据信息服务平台", "全称", "low", ""), ("地矿智媒", "简称", "low", "")],
    4: [("智南针网", "全称", "low", ""), ("智南针", "简称", "low", "")],
    5: [("北京日报超级客户端", "全称", "low", ""), ("超级客户端", "平台名", "medium", "可能泛指")],
    6: [("外媒看中国", "栏目名", "low", ""), ("《外媒看中国》", "栏目名", "low", "")],
    7: [("用最美的声音相逢", "全称", "low", "")],
    8: [("守·望", "全称", "medium", "两字词，需与红色村/服务平台共现"),
        ("全国红色村融媒互动服务平台", "平台名", "low", "")],
    9: [("陆海空", "简称", "high", "通用汉语词"), ("三大千万工程", "行动名", "low", ""),
        ("杭报集团陆海空", "组合名", "low", "")],
    10: [("一碗福州", "全称", "low", "")],
    11: [("一端百面工程", "全称", "low", ""), ("一端百面", "简称", "low", "")],
    12: [("湖北日报区域超级传播平台", "全称", "low", ""), ("区域超级传播平台", "简称", "medium", "")],
    13: [("体坛周报国际传播工程", "全称", "low", "")],
    14: [("EyeShenzhen", "英文", "low", ""), ("EyeShenzhen国际传播平台", "全称", "low", "")],
    15: [("云上岭南", "简称", "low", "")],
    16: [("灵感中国", "简称", "low", ""), ("灵感中国Inspiration", "全称", "low", "")],
    17: [("观澜模式", "简称", "low", "")],
    18: [("每日学习", "栏目名", "high", "通用短语（学习时间/每日学习），需与新华每日电讯共现"),
         ("新华每日电讯每日学习", "组合名", "low", "")],
    19: [("有声手账", "产品名", "low", "")],
    20: [("强信心 看数据", "全称", "low", ""), ("强信心看数据", "变体", "low", "")],
    21: [("学习时间", "全称", "high", "通用短语，需与中央纪委/监委共现"), ("《学习时间》", "全称", "low", "")],
    22: [("中国山水工程", "全称", "low", ""), ("山水工程", "简称", "high", "生态环保通用词")],
    23: [("交通青年科学家精神传播平台", "全称", "low", ""), ("青年科学家精神", "简称", "medium", "")],
    24: [("新三峡故事", "产品名", "low", ""), ("讲好新三峡故事", "变体", "low", "")],
    25: [("澎湃新闻24小时直播频道", "全称", "low", ""), ("24小时直播频道", "平台名", "medium", ""),
         ("澎湃24小时直播", "组合名", "low", "")],
    26: [("理响青年", "栏目名", "low", "")],
    27: [("遇见河套人", "产品名", "low", "")],
    28: [("千问千寻大运河", "全称", "low", ""), ("千问千寻", "简称", "low", "")],
    29: [("读端", "栏目名", "medium", "两字词，需与潮新闻共现"), ("《读端》", "栏目名", "low", "")],
    30: [("看见", "栏目名", "high", "通用动词"), ("全媒体栏目看见", "组合名", "medium", "")],
    31: [("图个明白", "产品名", "low", "")],
    32: [("基层治理36计", "全称", "low", "")],
    33: [("黄河STYLE", "全称", "low", ""), ("黄河style", "变体", "low", "")],
    34: [("每一条路，都是回家的路", "全称", "low", ""), ("每一条路都是回家的路", "变体", "low", "")],
    35: [("现代化 中国“画”", "全称", "medium", ""), ("现代化中国画", "变体", "low", ""),
         ("中国“画”", "简称", "medium", "")],
    36: [("大道同行 丝路共鸣", "全称", "low", ""), ("大道同行丝路共鸣", "变体", "low", "")],
    37: [("书香昆明", "全称", "low", "")],
    38: [("InXinjiang", "英文", "low", ""), ("《InXinjiang》", "全称", "low", "")],
    39: [("产业融媒体招商赋能平台", "全称", "low", "")],
    40: [("蔷薇", "简称", "high", "通用花卉词"), ("全时传播审读监测", "简称", "low", "")],
    41: [("厢遇", "产品名", "medium", "两字词")],
    42: [("融媒思政", "简称", "medium", ""), ("融媒思政河北", "组合名", "low", "")],
    43: [("翠花走千村", "全称", "low", "")],
    44: [("我们的节日", "全称", "high", "通用节庆短语"), ("我们的节日文化传承和发展交流平台", "全称", "low", "")],
    45: [("少年志教育融媒平台", "全称", "low", ""), ("少年志", "简称", "medium", "")],
    46: [("邻妹妹", "产品名", "low", ""), ("邻妹妹社区共治", "组合名", "low", "")],
    47: [("春尚大典", "产品名", "low", "")],
    48: [("三村品牌", "简称", "medium", ""), ("媒体+文旅融合", "主题名", "high", "通用提法")],
    49: [("中华彩灯嘉年华", "全称", "low", ""), ("彩灯嘉年华", "简称", "low", "")],
    50: [("传媒+智库+产业", "主题名", "high", "通用提法"), ("华商城市生活服务网", "简称", "low", "")],
    51: [("国际传播技术支撑体系", "简称", "medium", ""),
         ("媒体融合发展与国际传播技术支撑体系建设", "全称", "low", "")],
    52: [("元曦", "产品名", "low", ""), ("数字员工元曦", "组合名", "low", "")],
    53: [("大数据科技资讯移动服务平台", "全称", "low", "")],
    54: [("文旅中国元宇宙", "全称", "low", "")],
    55: [("AI数字人融媒创作平台", "平台名", "medium", ""), ("上报集团AI数字人", "组合名", "low", "")],
    56: [("第一财经融媒体智能生产平台", "全称", "low", ""), ("基于AIGC的第一财经", "简称", "medium", "")],
    57: [("小封智作", "产品名", "low", ""), ("小封", "简称", "medium", "")],
    58: [("传播大脑", "产品名", "low", "")],
    59: [("两心相悦", "全称", "high", "通用成语"), ("两“心”相悦", "变体", "medium", "")],
    60: [("开屏新闻", "产品名", "low", ""), ("春城晚报开屏新闻", "组合名", "low", "")],
}

# 第 44 项原文缺前引号（《我们的节日”文化传承和发展交流平台》），来源名单的排版错误，补全并记备注。
PARSE_NOTES = {
    44: "锚点原文缺前引号（我们的节日”文化传承和发展交流平台），已补全为“我们的节日”文化传承和发展交流平台",
}


# --------------------------------------------------------------------------- 解析
def parse_anchor(path: Path = ANCHOR) -> list[dict]:
    text = path.read_text(encoding="utf-8").strip()
    text = re.sub(r"^序号\s*案例类别\s*案例名称\s*申报单位\s*推荐单位\s*", "", text)
    cat_alt = "|".join(CATEGORIES)
    parts = re.split(r"(?:(?<=\s)|^)(\d{1,2})\s(?=(?:" + cat_alt + "))", text)
    rows: list[dict] = []
    for i in range(1, len(parts), 2):
        seq = int(parts[i])
        seg = parts[i + 1]
        m = re.match(r"(" + cat_alt + r")\s+(.*)$", seg, re.S)
        if not m:
            raise ValueError(f"第 {seq} 条无法识别类别：{seg[:60]}")
        cat, rest = m.group(1), m.group(2).strip()
        toks = rest.split(" ")
        if len(toks) < 3:
            raise ValueError(f"第 {seq} 条字段不足：{rest!r}")
        recommender, applicant, name = toks[-1], toks[-2], " ".join(toks[:-2])
        name = name.strip()
        if seq == 44 and not name.startswith("“"):
            name = "“" + name
        rows.append(
            {
                "project_id": f"P{seq:02d}",
                "seq": seq,
                "category": cat,
                "category_short": CATEGORY_SHORT[cat],
                "project_name": name,
                "applicant": applicant,
                "recommender": recommender,
                "note": PARSE_NOTES.get(seq, ""),
                "recognition": "confirmed_anchor",
                "recognition_source": f"publication_id={ANCHOR_PUBLICATION_ID}（中国报业协会第四届中国报业深度融合发展创新案例名单，广西日报 2024-09-02）",
            }
        )
    if len(rows) != 60:
        raise ValueError(f"解析出 {len(rows)} 项，预期 60 项")
    rows.sort(key=lambda r: r["seq"])
    return rows


# --------------------------------------------------------------------------- 别名
def strip_wrappers(s: str) -> str:
    return re.sub(r"^[《“”\"'‘]|[》”“\"'’]$", "", s).strip()


def build_aliases(projects: list[dict]) -> pd.DataFrame:
    out: list[dict] = []
    for p in projects:
        seq, pid = p["seq"], p["project_id"]
        seen: set[str] = set()

        def add(alias: str, atype: str, risk: str, note: str, source: str):
            a = alias.strip()
            if not a or a in seen:
                return
            seen.add(a)
            out.append(
                {"project_id": pid, "seq": seq, "alias": a, "alias_type": atype,
                 "risk_curated": risk, "source": source, "note": note}
            )

        # 1) 人工策展
        for a, t, r, n in ALIAS_SPECS.get(seq, []):
            add(a, t, r, n, "curated")
        # 2) 规则派生
        name = p["project_name"]
        add(name, "全称", "low", "", "rule")
        bare = strip_wrappers(name)
        if bare != name:
            add(bare, "变体", "low", "去书名号/引号", "rule")
        # 破折号后半段（如 “守·望”——全国红色村融媒互动服务平台）
        for sep in ("——", "—", "：", ":"):
            if sep in bare:
                tail = bare.split(sep, 1)[1].strip()
                if len(tail) >= 6:
                    add(tail, "简称", "low", f"破折号/冒号后半段", "rule")
                head = bare.split(sep, 1)[0].strip()
                if len(head) >= 4:
                    add(head, "简称", "medium", "破折号/冒号前半段", "rule")
                break
        # 书名号内的栏目名（如 重庆日报理论视频栏目《理响青年》）
        for m in re.finditer(r"《([^》]{2,40})》", name):
            add(m.group(1), "栏目名", "medium", "书名号内名称", "rule")
        # 引号内的品牌名（如 数字员工“元曦”）
        for m in re.finditer(r"[“\"]([^”\"]{2,20})[”\"]", name):
            add(m.group(1), "产品名", "medium", "引号内名称", "rule")
    df = pd.DataFrame(out)
    # 别名去重（同一项目内）已由 seen 保证；跨项目重复留给冲突报告标出
    return df


# --------------------------------------------------------------------------- 申报单位 -> media_id
MEDIA_SKIP = r"(有限公司|股份有限公司|有限责任公司|集团有限公司|集团|报社|报业|传媒|日报社|新闻|中心|公司)$"


def map_applicants(projects: list[dict]) -> pd.DataFrame:
    import psycopg
    from rapidfuzz import fuzz, process

    with psycopg.connect(os.environ.get("MEDIA_CRAWL_DSN", "postgresql://postgres@127.0.0.1:55432/media_crawl")) as con:
        media = con.execute(
            "SELECT media_id, official_name, media_type, level, province FROM media"
        ).fetchall()
    names = [r[1] for r in media]
    idx = {r[1]: r for r in media}
    mapped = []
    for p in projects:
        app = p["applicant"]
        mid = name = method = None
        score = 0.0
        # 1) 子串：官方名出现在申报单位里，取最长匹配
        subs = [(n, app.find(n)) for n in names if len(n) >= 3 and n in app]
        if subs:
            n, _ = max(subs, key=lambda x: len(x[0]))
            mid, name, method, score = idx[n][0], n, "substring", 100.0
        else:
            hit = process.extractOne(app, names, scorer=fuzz.partial_ratio, score_cutoff=88)
            if hit:
                name, score = hit[0], float(hit[1])
                mid, method = idx[name][0], "fuzzy_partial"
            else:
                # 3) 去掉通用后缀再试一次
                core = re.sub(r"（[^）]*）", "", app)
                core = re.sub(MEDIA_SKIP, "", core)
                hit = process.extractOne(core, names, scorer=fuzz.partial_ratio, score_cutoff=88) if len(core) >= 3 else None
                if hit:
                    name, score = hit[0], float(hit[1])
                    mid, method = idx[name][0], "fuzzy_core"
        mapped.append({"project_id": p["project_id"], "applicant_media_id": mid,
                       "applicant_media_name": name, "map_method": method, "map_score": score})
    return pd.DataFrame(mapped)


# --------------------------------------------------------------------------- 冲突扫描
def scan_conflicts(aliases: pd.DataFrame, projects: pd.DataFrame, con: duckdb.DuckDBPyConnection):
    """全库标题命中 + 筛选池正文命中；返回（逐别名统计, 统计摘要, {project_id: 命中稿件集合}）。"""
    t0 = time.time()
    print("[registry] loading titles ...")
    titles = con.sql(
        f"SELECT publication_id, media_id, title FROM read_parquet('{DOCUMENTS.as_posix()}')"
    ).df()
    titles["title"] = titles["title"].fillna("")
    print(f"[registry] titles loaded {len(titles):,} in {time.time()-t0:.1f}s")

    bodies = con.sql(
        f"""SELECT publication_id, media_id, title, body_text FROM read_parquet('{FILTERED.as_posix()}')"""
    ).df()
    bodies["body_text"] = bodies["body_text"].fillna("")

    app_media = dict(zip(projects["project_id"], projects["applicant_media_id"]))
    app_name = dict(zip(projects["project_id"], projects["applicant_media_name"]))

    rows = []
    project_docs: dict[str, set[int]] = {}
    for i, r in aliases.iterrows():
        pid, alias = r["project_id"], r["alias"]
        tmask = titles["title"].str.contains(alias, regex=False, case=False, na=False)
        t_hits = int(tmask.sum())
        t_media = int(titles.loc[tmask, "media_id"].nunique())
        mid = app_media.get(pid)
        related = int((titles.loc[tmask, "media_id"] == mid).sum()) if mid else 0
        other = titles.loc[tmask & (titles["media_id"] != mid)] if mid else titles.loc[tmask]
        samples = []
        for _, s in other.head(3).iterrows():
            samples.append(s["title"][:70])
        bmask = bodies["body_text"].str.contains(alias, regex=False, case=False, na=False)
        b_hits = int(bmask.sum())
        b_media = int(bodies.loc[bmask, "media_id"].nunique())
        docs = project_docs.setdefault(pid, set())
        docs |= set(int(x) for x in titles.loc[tmask, "publication_id"])
        docs |= set(int(x) for x in bodies.loc[bmask, "publication_id"])
        rows.append({
            "project_id": pid, "seq": int(r["seq"]), "alias": alias, "alias_type": r["alias_type"],
            "risk_curated": r["risk_curated"], "source": r["source"],
            "title_hits": t_hits, "title_media": t_media,
            "title_hits_applicant_media": related, "title_hits_other": t_hits - related,
            "body_hits_filtered": b_hits, "body_media_filtered": b_media,
            "sample_other_titles": " || ".join(samples),
        })
        if (i + 1) % 20 == 0:
            print(f"[registry] scanned {i+1}/{len(aliases)} aliases ({time.time()-t0:.0f}s)")

    df = pd.DataFrame(rows)
    # 数据驱动的最终风险：命中越分散、与申报媒体越无关，冲突越高
    def final_risk(r):
        if r["title_hits"] == 0:
            return "none"
        ratio_other = r["title_hits_other"] / max(r["title_hits"], 1)
        if r["title_hits"] >= 50 and ratio_other >= 0.95:
            return "high"
        if r["title_hits"] >= 10 and ratio_other >= 0.8:
            return "medium"
        return "low"
    df["risk_data"] = df.apply(final_risk, axis=1)
    order = {"none": 0, "low": 1, "medium": 2, "high": 3}
    df["risk_final"] = [
        max(a, b, key=lambda x: order[x]) for a, b in zip(df["risk_curated"], df["risk_data"])
    ]
    # 跨项目重复别名
    dup = df.groupby("alias")["project_id"].nunique()
    df["alias_shared_by_projects"] = df["alias"].map(lambda a: int(dup.get(a, 1)))
    stats = {
        "n_aliases": len(df),
        "risk_final_counts": {k: int(v) for k, v in df["risk_final"].value_counts().items()},
        "n_shared_aliases": int((dup > 1).sum()),
        "runtime_seconds": round(time.time() - t0, 1),
    }
    return df, stats, project_docs


def write_conflicts_md(df: pd.DataFrame, projects: pd.DataFrame, stats: dict) -> None:
    order = {"high": 0, "medium": 1, "low": 2, "none": 3}
    df = df.copy()
    df["_o"] = df["risk_final"].map(order)
    df = df.sort_values(["_o", "project_id", "title_hits"], ascending=[True, True, False])
    proj_name = dict(zip(projects["project_id"], projects["project_name"]))
    lines = [
        "# 别名冲突清单（T0.2）",
        "",
        f"生成时间：{dt.datetime.now().astimezone().isoformat(timespec='seconds')}  ",
        f"脚本：`正式研究/code/registry.py`（v{SCRIPT_VERSION}）  ",
        "口径：**标题命中 = 全库 2,220,249 条标题的子串匹配**；**正文命中 = 筛选池 6,716 篇**内的子串匹配。"
        "冲突不是按命中数多少判定，而是看命中是否主要来自与申报单位无关的媒体/语境。",
        "",
        "## 风险分级",
        "",
        "| 级别 | 含义 | 检索处理 |",
        "| --- | --- | --- |",
        "| high | 通用词/成语/花卉等，全库标题命中多且与申报媒体无关 | 必须加共现约束（机构名/地名/类别名），否则弃用 |",
        "| medium | 两字词或半通用词，存在误配可能 | 结果需人工抽验，或加共现约束 |",
        "| low | 专名，误配概率低 | 直接检索 |",
        "| none | 全库标题未命中（多为极短别名） | 直接检索，注意漏召 |",
        "",
        f"别名总数 {stats['n_aliases']}；最终分级："
        + "、".join(f"{k} {v}" for k, v in stats["risk_final_counts"].items())
        + f"；跨项目重复别名 {stats['n_shared_aliases']} 个。",
        "",
        "## 逐别名明细",
        "",
        "| project_id | 项目 | 别名 | 类型 | 初判 | 数据判 | 最终 | 标题命中 | 命中媒体 | 其中申报媒体 | 其它媒体 | 筛选池正文命中 | 其它媒体标题样例 |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for _, r in df.iterrows():
        samples = r["sample_other_titles"].replace("|", "\\|")
        lines.append(
            f"| {r['project_id']} | {proj_name.get(r['project_id'], '')[:20]} | {r['alias']} | {r['alias_type']} | "
            f"{r['risk_curated']} | {r['risk_data']} | **{r['risk_final']}** | {r['title_hits']} | {r['title_media']} | "
            f"{r['title_hits_applicant_media']} | {r['title_hits_other']} | {r['body_hits_filtered']} | {samples} |"
        )
    high = df[df["risk_final"] == "high"]
    if len(high):
        lines += ["", "## 高冲突别名的检索处置建议", ""]
        for _, r in high.iterrows():
            lines.append(f"- **{r['alias']}**（{r['project_id']} {proj_name.get(r['project_id'], '')[:24]}）："
                         f"标题命中 {r['title_hits']}，其中非申报媒体 {r['title_hits_other']}；"
                         f"样例：{r['sample_other_titles'][:120] or '（无）'}")
    CONFLICTS_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")


# --------------------------------------------------------------------------- 同期候选（T0.2 后半）
PEER_CASES = STAGED / "peer_cases.parquet"
PEER_MD = AUDIT / "peer_cases.md"

# 名单登记：publication_id 必须能在 filtered.parquet 里找到正文，否则视为证据缺失（不静默跳过）
PEER_LISTS = [
    dict(list_id="PL01", publication_id=185431, list_name="2023—2024年度甘肃媒体融合优秀案例",
         list_level="省级", list_type="优秀案例", reported_total=42, parser="gansu",
         organizer="甘肃省委宣传部指导；甘肃省融媒体省级技术平台“新甘肃云”、甘肃新媒体集团主办"),
    dict(list_id="PL02", publication_id=434449, list_name="2024“媒体+”优秀案例库首批入库案例",
         list_level="国家级", list_type="优秀案例库", reported_total=10, parser="media_plus",
         organizer="2024中国新媒体大会“媒体融合赋能社会治理”媒体+论坛"),
    dict(list_id="PL03", publication_id=163234, list_name="2024年全区（广西）广播电视媒体深度融合发展典型案例",
         list_level="省级", list_type="典型案例", reported_total=30, parser="guangxi",
         organizer="广西壮族自治区党委宣传部、自治区广电局"),
    dict(list_id="PL04", publication_id=1699584, list_name="2024年湖南省广播电视媒体融合发展创新案例",
         list_level="省级", list_type="创新案例", reported_total=None, parser="explicit",
         organizer="湖南省广播电视局"),
    dict(list_id="PL05", publication_id=1699421, list_name="2024年度全国广播电视媒体融合典型案例",
         list_level="国家级", list_type="典型案例", reported_total=40, parser="explicit",
         organizer="国家广播电视总局"),
    dict(list_id="PL06", publication_id=2194477, list_name="2024年中国记协“我的工作室”优秀案例库",
         list_level="国家级", list_type="优秀案例库", reported_total=110, parser="explicit",
         organizer="中华全国新闻工作者协会（中国记协）"),
    dict(list_id="PL07", publication_id=629939, list_name="2023年度中国报业经营管理优秀单位创新案例",
         list_level="国家级", list_type="创新案例", reported_total=None, parser="explicit",
         organizer="中国报业协会"),
    dict(list_id="PL08", publication_id=1998955, list_name="2023年中国新媒体公益十大优秀案例",
         list_level="国家级", list_type="优秀案例", reported_total=10, parser="explicit",
         organizer="2024中国新媒体大会"),
    dict(list_id="PL09", publication_id=1699483, list_name="湖南省音视频领域人工智能创新产品和典型场景名单",
         list_level="省级", list_type="示范名单", reported_total=None, parser="explicit",
         organizer="湖南省工业和信息化厅"),
    dict(list_id="PL10", publication_id=9420, list_name="2024（第十一届）传媒中国年度盛典奖项",
         list_level="行业", list_type="评选榜单", reported_total=None, parser="explicit",
         organizer="传媒中国年度盛典论坛组委会办公室、中国广播电视产业联盟、中国报刊产业联盟等"),
    dict(list_id="PL11", publication_id=1699311, list_name="“TV地标（2024）”电视和网络视听暨“时代之声”广播业综合实力调研成果",
         list_level="行业", list_type="评选榜单", reported_total=None, parser="explicit",
         organizer="“TV地标”调研发布方"),
    dict(list_id="PL12", publication_id=1999105, list_name="国家广电总局2023—2024年度创优推优（百佳/微短剧/网络视听）",
         list_level="国家级", list_type="评选榜单", reported_total=None, parser="explicit",
         organizer="国家广播电视总局"),
]

# 显式条目（逐条核对原文；unit=获评单位，item_name=获评项目/作品名）
PEER_ITEMS = {
    1699584: [
        ("“‘星城’移动服务信息传播”项目", "长沙市广播电视台", "典型案例", ""),
        ("“以星视频为代表的正能量内容生产传播新媒体矩阵”项目", "长沙市广播电视台", "典型案例提名", ""),
    ],
    1699421: [
        ("“星城”移动服务（长沙数智融媒科技有限公司）", "长沙市广播电视台", "综合信息服务典型案例", ""),
    ],
    2194477: [
        ("哈尔滨日报社新媒体工作室", "哈尔滨日报社", "中国记协“我的工作室”优秀案例库", ""),
        ("王庆纪录片工作室", "哈尔滨广播电视台", "中国记协“我的工作室”优秀案例库", ""),
        ("看齐鑫哥工作室", "齐齐哈尔市融媒体中心", "中国记协“我的工作室”优秀案例库", ""),
    ],
    629939: [
        ("《融合赋能，党报“‘悦’报直通车”直达百姓》", "承德日报社", "2023年度中国报业经营管理优秀单位创新案例", ""),
    ],
    1998955: [
        ("中国蓝帮帮团", "浙江广播电视集团", "2023年中国新媒体公益十大优秀案例", ""),
    ],
    1699483: [
        ("长沙文旅频道数字人项目", "长沙广播电视集团", "人工智能典型场景应用", ""),
        ("数智融媒“实时智能推荐系统”", "长沙广播电视集团", "人工智能创新产品", ""),
        ("长广千博“人工智能手语播报系统研发创新与全场景应用”", "长沙广播电视集团", "人工智能创新产品", ""),
        ("天择微链“基于中国V链的视频DNA特征提取算法”", "长沙广播电视集团", "人工智能创新产品", ""),
    ],
    9420: [
        ("《梅州日报》", "梅州日报社", "年度融合创新十大新媒体创新力城市党报", ""),
        ("“掌上梅州”APP", "梅州日报社", "年度全国城市媒体优秀融媒平台传播力10佳", ""),
        ("《H5丨精彩集结！梅州日报全媒体第六届世界客商大会系列报道》", "梅州日报社", "年度融合传播城市媒体融媒产品（栏目）10佳", ""),
    ],
    1699311: [
        ("年度综合实力城市台", "长沙市广播电视台", "TV地标（2024）", ""),
        ("年度优秀节目制作机构", "中广天择传媒股份有限公司", "TV地标（2024）", ""),
        ("《又见格桑花儿开——长沙对口援藏30周年特别报道》", "长沙广电新闻中心", "年度城市台优秀节目", ""),
        ("《守护解放西5》", "中广天择传媒股份有限公司", "年度影响力纪录片", ""),
        ("年度优秀产业链公司", "湖南马栏山天择微链科技有限公司", "TV地标（2024）", ""),
        ("《我的梦想我的城》第四季", "中广天择传媒股份有限公司", "年度优秀制作机构节目", ""),
        ("年度广电人物（彭勇）", "长沙市广播电视台（集团）", "年度广电人物", "人物类奖项，非项目/案例"),
    ],
    1999105: [
        ("中国蓝新闻", "浙江广播电视集团", "2023年度全国广播电视新闻“百佳”推优·优秀广电新媒体", ""),
        ("《全球首创“数实融合” 杭州亚运主火炬“浙”样点燃》", "浙江广电集团融媒体新闻中心", "百佳·优秀电视新闻（消息）", ""),
        ("《诺华“184问”，问出浙江发展“核心密码”》", "浙江之声", "百佳·优秀广播电视经济新闻（评论）", ""),
        ("《越剧<新龙门客栈>火爆背后的破与立》", "浙江广电集团融媒体新闻中心", "百佳·议题设置优秀案例（评论）", ""),
        ("《1818编辑部》", "浙江广电集团民生休闲频道、浙江影视（集团）有限公司", "“跟着微短剧去旅行”第四批推荐剧目", ""),
        ("《金石中国心》", "浙江卫视（中国蓝新平台）", "2024年第二季度优秀网络视听作品", ""),
        ("《南辕北辙的我们》", "浙江卫视（中国蓝新平台）", "2024年第二季度优秀网络视听作品", ""),
        ("《“伞叔”的春天》", "浙江广电集团融媒体新闻中心", "2024年第二季度优秀网络视听作品", ""),
        ("《“洋娘舅”巧解跨国“结”》", "浙江广电集团融媒体新闻中心", "2024年第二季度优秀网络视听作品", ""),
    ],
}


def _clean_body(s: str) -> str:
    s = re.sub(r"<[^>]+>", " ", s or "")
    return re.sub(r"\s+", " ", s).strip()


def _parse_gansu(body: str) -> list:
    """甘肃 42 家：正文以“机制/内容/运营创新案例入选单位：”列出单位，单位间用“、”分隔。"""
    text = _clean_body(body)
    labels = [("机制创新案例入选单位：", "机制创新案例"),
              ("内容创新案例入选单位：", "内容创新案例"),
              ("运营创新案例入选单位：", "运营创新案例")]
    out = []
    for i, (label, cat) in enumerate(labels):
        start = text.find(label)
        if start < 0:
            continue
        start += len(label)
        end = len(text)
        for nxt, _ in labels[i + 1:]:
            j = text.find(nxt)
            if 0 <= j < end:
                end = j
        chunk = text[start:end].strip("。 ；")
        for unit in chunk.split("、"):
            unit = unit.strip("。 ；")
            if len(unit) >= 4:
                out.append(dict(item_name="", unit=unit, category_in_list=cat, recognition="unit_only",
                                note="原文只列入选单位，未给案例名"))
    return out


def _parse_media_plus(body: str) -> list:
    """2024“媒体+”首批 10 个：正文以“案例名（单位）、”枚举。"""
    text = _clean_body(body)
    m = re.search(r"入库案例分别为[：:](.+?)。", text)
    if not m:
        return []
    out = []
    for name, unit in re.findall(r"“?([^、（）、]+?)”?（([^）]+)）", m.group(1)):
        name, unit = name.strip("“” "), unit.strip()
        if name and unit:
            out.append(dict(item_name=name, unit=unit, category_in_list="首批入库案例",
                            recognition="confirmed_reported", note=""))
    return out


def _parse_guangxi(body: str) -> list:
    """2024 广西全区典型案例：正文给 3 个本市入选案例的“单位+《案例名》+类别”。"""
    text = _clean_body(body)
    out = []
    for m in re.finditer(r"([\u4e00-\u9fa5]{2,20}(?:融媒体中心|广播电视台|日报社|传媒中心))报送的"
                         r"((?:《[^》]*》)+)(分别)?入选([^；。]+)", text):
        unit, titles, cats = m.group(1), m.group(2), m.group(4)
        title_list = re.findall(r"《([^》]*)》", titles)
        cat_list = [c.strip() for c in re.split(r"[、,，]", cats) if c.strip()]
        for i, t in enumerate(title_list):
            cat = cat_list[i] if i < len(cat_list) else (cat_list[-1] if cat_list else "")
            out.append(dict(item_name=f"《{t}》", unit=unit, category_in_list=cat,
                            recognition="confirmed_reported", note=""))
    return out


def build_peer_cases(con, projects: list) -> pd.DataFrame:
    rows = []
    for spec in PEER_LISTS:
        r = con.execute(
            "SELECT title, body_text, publish_date::VARCHAR FROM read_parquet(?) WHERE publication_id=?",
            [str(FILTERED), spec["publication_id"]],
        ).fetchone()
        if r is None:
            raise RuntimeError(f"peer list {spec['list_id']} 的源稿 {spec['publication_id']} 不在 filtered 中")
        title, body, pdate = r[0], r[1], r[2]
        if spec["parser"] == "gansu":
            items = _parse_gansu(body)
        elif spec["parser"] == "media_plus":
            items = _parse_media_plus(body)
        elif spec["parser"] == "guangxi":
            items = _parse_guangxi(body)
        else:
            items = [dict(item_name=a, unit=b, category_in_list=c, recognition="confirmed_reported", note=d)
                     for a, b, c, d in PEER_ITEMS[spec["publication_id"]]]
        base = dict(list_id=spec["list_id"], list_name=spec["list_name"], list_level=spec["list_level"],
                    list_type=spec["list_type"], organizer=spec["organizer"], list_date=pdate,
                    recognition_source=spec["publication_id"], source_title=title, source_date=pdate,
                    reported_total=spec["reported_total"])
        rows.append(dict(base, record_type="list", item_name="", unit="", category_in_list="",
                         recognition="list_confirmed", note=f"语料内可解析条目 {len(items)}"))
        for it in items:
            rows.append(dict(base, record_type="item", **it))
    df = pd.DataFrame(rows)
    df["peer_id"] = ["PC%03d" % (i + 1) for i in range(len(df))]

    # 与 60 项申报主体是否重叠（只做提示，不据此推断未获奖）
    # 归一化：去括号说明、去机构后缀；仅在核心名 >=4 字时才做包含匹配，
    # 避免"上海/中国/科技/兰州"这类省市/泛称造成误配。
    _SUFFIX = r"(有限责任公司|股份有限公司|有限公司|集团|报社|报业集团|日报社|广播电视台|"               r"广播电视集团|融媒体中心|传媒集团|电视台|电台)"
    def _core(name: str) -> str:
        name = re.sub(r"[（(][^）)]*[）)]", "", name or "").strip()
        return re.sub(_SUFFIX + r"$", "", name).strip()
    cores = [c for c in (_core(p["applicant"]) for p in projects) if len(c) >= 4]

    def _is_anchor(unit: str) -> bool:
        u = _core(unit)
        if not u:
            return False
        return any(c == u or (len(c) >= 4 and c in u) or (len(u) >= 4 and u in c) for c in cores)

    df["is_anchor_applicant"] = df["unit"].map(_is_anchor)
    df["generated_at"] = dt.datetime.now().astimezone().isoformat(timespec="seconds")
    df["script_version"] = SCRIPT_VERSION
    return df


def write_peer_md(df: pd.DataFrame) -> dict:
    items = df[df["record_type"] == "item"]
    lists = df[df["record_type"] == "list"]
    lines = [
        "# 同期候选登记（T0.2）：其它省级/国家级创新案例、大赛、示范名单",
        "",
        f"生成时间：{dt.datetime.now().astimezone().isoformat(timespec='seconds')}  ",
        f"数据：`outputs/staged/peer_cases.parquet`（{len(df)} 行：{len(lists)} 个名单 + {len(items)} 个条目）  ",
        "口径：只登记**语料内报道明确点名**的名单与条目；报道只给名单不给条目时，只记名单行并在 note 说明可解析条目数。",
        "",
        "## recognition 取值说明",
        "",
        "- `confirmed_reported`：报道显式点名该条目（案例/作品/项目）及其获评类别，可直接定位到原文。",
        "- `unit_only`：报道只点名入选**单位**，未给案例名（甘肃 42 家即此情形），条目名留空，不得补写。",
        "- `list_confirmed`：名单本身在报道中被确认存在（含发布机构/时间），用于记录条目不可解析的名单。",
        "- **不得**把语料未提及的条目记为“未获奖”：未出现≠未获评，未确认一律不写。",
        "",
        "## 名单汇总",
        "",
        "| list_id | 名单 | 层级 | 类型 | 发布日期 | 报道条目数 | 报道称总数 | 源 publication_id |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for _, r in lists.iterrows():
        n = int((items["list_id"] == r["list_id"]).sum())
        tot = str(int(r["reported_total"])) if pd.notna(r["reported_total"]) else "未报道"
        lines.append(f"| {r['list_id']} | {r['list_name']} | {r['list_level']} | {r['list_type']} | "
                     f"{r['list_date']} | {n} | {tot} | {r['recognition_source']} |")
    lines += ["", "## 逐条明细", ""]
    for lid, g in items.groupby("list_id", sort=True):
        head = g.iloc[0]
        lines.append(f"### {lid} {head['list_name']}（{head['list_level']}·{head['list_type']}，{head['list_date']}）")
        lines.append("")
        lines.append("| peer_id | 条目 | 单位 | 名单内类别 | recognition | 与 60 项申报主体重叠 |")
        lines.append("| --- | --- | --- | --- | --- | --- |")
        for _, r in g.iterrows():
            lines.append(f"| {r['peer_id']} | {r['item_name'] or '（未给案例名）'} | {r['unit']} | "
                         f"{r['category_in_list']} | {r['recognition']} | {'是' if r['is_anchor_applicant'] else '否'} |")
        lines.append("")
    overlap = int(items["is_anchor_applicant"].sum())
    lines += [
        "## 覆盖与限制",
        "",
        f"- 条目数：{len(items)}（目标 60—120），覆盖 {len(lists)} 个名单；其中 `confirmed_reported` "
        f"{int((items['recognition'] == 'confirmed_reported').sum())} 条、"
        f"`unit_only` {int((items['recognition'] == 'unit_only').sum())} 条。",
        f"- 与 60 项申报主体重叠的条目：{overlap} 条（重叠只说明同一主体另获他项认可，不改变 60 项自身 recognition）。",
        "- 语料只收录获评新闻，不是名单全文：多数名单只出现本地/本机构条目，不能据此计算“中奖率”或推断未获奖。",
        "- `recognition_source` 为报道的 publication_id；正文见 `filtered.parquet`，原文标题见 `source_title`。",
        "- 用途：为 F1/F2 的“认可”混淆项提供对照池（哪些主体在同期还拿了别的奖/案例），不并入 60 项项目队列。",
    ]
    PEER_MD = AUDIT / "peer_cases.md"
    PEER_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")
    stats = {
        "peer_rows": int(len(df)),
        "lists": int(len(lists)),
        "items": int(len(items)),
        "by_recognition": items["recognition"].value_counts().to_dict(),
        "by_list_level": lists["list_level"].value_counts().to_dict(),
        "by_list_type": lists["list_type"].value_counts().to_dict(),
        "anchor_applicant_overlap_items": overlap,
        "outputs": {"peer_cases": str(PEER_CASES.relative_to(ROOT)),
                    "peer_cases_md": str(PEER_MD.relative_to(ROOT))},
    }
    return stats


def run_peer_cases() -> int:
    started = time.time()
    projects = parse_anchor()
    con = duckdb.connect()
    con.execute("SET threads=8; SET memory_limit='6GB';")
    df = build_peer_cases(con, projects)
    con.close()
    df.to_parquet(PEER_CASES, index=False, compression="zstd")
    stats = write_peer_md(df)
    stats["runtime_seconds"] = round(time.time() - started, 1)
    stats["script_version"] = SCRIPT_VERSION
    if REPORT.exists():
        rep = json.loads(REPORT.read_text(encoding="utf-8"))
    else:
        rep = {}
    rep["peer_cases"] = stats
    REPORT.write_text(json.dumps(rep, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    print(f"[registry] peer_cases rows={stats['peer_rows']} items={stats['items']} lists={stats['lists']} "
          f"by_recognition={stats['by_recognition']} overlap={stats['anchor_applicant_overlap_items']}")
    return 0

# --------------------------------------------------------------------------- 主流程
def run(args) -> int:
    started = time.time()
    STAGED.mkdir(parents=True, exist_ok=True)
    AUDIT.mkdir(parents=True, exist_ok=True)

    projects = parse_anchor()
    cat_counts = pd.Series([p["category_short"] for p in projects]).value_counts().to_dict()
    print(f"[registry] parsed {len(projects)} projects, categories={cat_counts}")

    aliases = build_aliases(projects)
    print(f"[registry] aliases: {len(aliases)}")
    if args.dry_run:
        for p in projects:
            print(f"  {p['project_id']} [{p['category_short']}] {p['project_name']} | {p['applicant']} | {p['recommender']}")
        print(aliases.groupby("project_id").size().describe())
        return 0

    # 申报单位 -> media_id
    m = map_applicants(projects)
    proj_df = pd.DataFrame(projects).merge(m, on="project_id", how="left")
    proj_df["alias_count"] = proj_df["project_id"].map(aliases.groupby("project_id").size()).fillna(0).astype(int)

    con = duckdb.connect()
    con.execute("SET threads=8; SET memory_limit='6GB'; SET preserve_insertion_order=false;")

    if args.no_scan:
        proj_df["observability"] = "待T0.8"
        proj_df["pre_candidate_docs"] = pd.NA
        stats = {"n_aliases": len(aliases), "skipped_scan": True}
    else:
        conf, stats, project_docs = scan_conflicts(aliases, proj_df, con)
        write_conflicts_md(conf, proj_df, stats)
        aliases = aliases.merge(
            conf[["project_id", "alias", "title_hits", "title_hits_other", "body_hits_filtered",
                  "risk_data", "risk_final", "alias_shared_by_projects"]],
            on=["project_id", "alias"], how="left",
        )
        # 候选稿量（去重到 publication_id）：标题或正文出现该项目任一别名
        proj_df["pre_candidate_docs"] = proj_df["project_id"].map(
            lambda p: len(project_docs.get(p, set()))
        )
        proj_df["observability"] = pd.cut(
            proj_df["pre_candidate_docs"], bins=[-1, 4, 19, 10**9], labels=["低", "中", "高"]
        ).astype(str)

    PROJECTS.parent.mkdir(parents=True, exist_ok=True)
    proj_df["parsed_at"] = dt.datetime.now().astimezone().isoformat(timespec="seconds")
    proj_df["script_version"] = SCRIPT_VERSION
    proj_df.to_parquet(PROJECTS, index=False, compression="zstd")
    aliases.to_parquet(ALIASES, index=False, compression="zstd")
    con.close()

    report = {
        "script": "code/registry.py",
        "script_version": SCRIPT_VERSION,
        "run_at": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
        "runtime_seconds": round(time.time() - started, 1),
        "anchor": {"path": str(ANCHOR.relative_to(ROOT)), "publication_id": ANCHOR_PUBLICATION_ID,
                   "expected_projects": 60, "parsed_projects": len(projects)},
        "category_counts": cat_counts,
        "category_counts_expected": EXPECTED_CATEGORY_COUNTS,
        "category_match": all(cat_counts.get(k) == v for k, v in EXPECTED_CATEGORY_COUNTS.items()),
        "applicant_media_mapping": {
            "mapped": int(proj_df["applicant_media_id"].notna().sum()),
            "total": len(proj_df),
            "unmapped_projects": proj_df.loc[proj_df["applicant_media_id"].isna(), "project_id"].tolist(),
            "method_counts": proj_df["map_method"].value_counts(dropna=False).to_dict(),
        },
        "aliases": stats | {"n_alias_rows": int(len(aliases))},
        "observability_pre": proj_df["observability"].value_counts().to_dict(),
        "outputs": {"projects": str(PROJECTS.relative_to(ROOT)), "aliases": str(ALIASES.relative_to(ROOT)),
                    "alias_conflicts": str(CONFLICTS_MD.relative_to(ROOT))},
        "notes": [
            "observability 为粗判（全库标题命中的去重稿件数），T0.8 将用 retrieval_log 校准。",
            "第 44 项原文缺前引号，已补全；类别计数与 01 勘察报告一致（17/21/12/7/3）。",
            "申报单位到 media_id 的映射仅作辅助（observability 不依赖它）；未映射项多为非媒体申报主体。",
        ],
    }
    REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    print(f"[registry] -> {PROJECTS.name}, {ALIASES.name}, {CONFLICTS_MD.name}, {REPORT.name}")
    print(f"[registry] category_match={report['category_match']} mapping={report['applicant_media_mapping']['mapped']}/60")
    return 0 if report["category_match"] else 2


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="T0.2 项目库与别名库")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--no-scan", action="store_true", help="跳过全库别名冲突扫描（只建 60 项与别名表）")
    ap.add_argument("--peer-only", action="store_true", help="只建同期候选 peer_cases（不动 projects/aliases）")
    args = ap.parse_args(argv)
    if args.peer_only:
        return run_peer_cases()
    return run(args)


if __name__ == "__main__":
    sys.exit(main())