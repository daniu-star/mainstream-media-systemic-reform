# -*- coding: utf-8 -*-
"""task-11: 别名精确率 50 篇判读结果落盘与统计（R2 longitudinal 独立判读）。

- 读 alias_precision_sample.csv（不改原文件）
- 写 alias_precision_judged.csv（原列 + judged_correct + judge_note + judge_loose）
- 计算总体 / 按 alias_risk / 按 match_type / 主口径(exact+low+medium) 精确率与 Wilson 95% 区间
- 与抽取 Agent 的 false_positive_candidates 做 (project_id, publication_id) 交叉核对
"""
import json
from pathlib import Path

import pandas as pd

AUDIT = Path(__file__).resolve().parent
SAMPLE = AUDIT / "alias_precision_sample.csv"
JUDGED = AUDIT / "alias_precision_judged.csv"

# judged: 1=确属该项目, 0=同名偶然/仅词出现, "unsure"=证据不足
# loose: 宽松"指称正确性"口径（term 是否确实指该实体，不论主体深浅）；True=1, False=0
J = {
 "AL001": (1, "报道中国军号客户端正式上线并详述功能矩阵", True),
 "AL002": (1, "大会圆桌段落以平台为主语介绍定位并引述负责人", True),
 "AL003": (1, "介绍智南针网服务出海的具体做法与负责人表述", True),
 "AL004": (1, "以北京日报超级客户端为例讲技术赋能，含主体陈述", True),
 "AL005": (0, "人民日报《外媒看中国》栏目异指，正文无该项目", False),
 "AL006": (1, "具体描述顶端一端百面工程的功能与运行方式", True),
 "AL007": (1, "以湖北日报建设区域超级传播平台为背景段陈述", True),
 "AL008": (0, "大会综述案例列举，无该项目陈述", True),
 "AL009": (1, "论坛宣布推出灵感中国全球陪伴计划", True),
 "AL010": (0, "报纸名《新华每日电讯》误命中，正文讲株洲卫星", False),
 "AL011": (0, "他单位同名栏目（云视网「有声手账」）", False),
 "AL012": (1, "圆桌发言中一句以VR讲好新三峡故事的做法陈述", True),
 "AL013": (0, "新重庆客户端焕新稿中与其他栏目并列的定位描述，正文主体非该栏目", True),
 "AL014": (0, "系列稿件讲吴桥杂技，项目名仅为栏目标签", True),
 "AL015": (0, "标题「解读端午」子串伪命中（解-读-端-午），正文无该项目", False),
 "AL016": (0, "他单位同名栏目（云视网理响中国·图个明白），正文仅标题+日期", False),
 "AL017": (1, "获评正能量精品并介绍工程立意与做法", True),
 "AL018": (1, "入选稿专段描述项目做法", True),
 "AL019": (1, "介绍创办年份与入选经历的事实性陈述", True),
 "AL020": (0, "栏目期号稿件，正文为访谈内容", True),
 "AL021": (0, "三案例名录式列举，无项目陈述", True),
 "AL022": (0, "场馆名异指（十堰「四四厢遇·肆肆健康堂」）", False),
 "AL023": (0, "以「融媒思政课」形式呈现，项目名仅为栏目标签", True),
 "AL024": (1, "春尚大典活动实体报道，主体即该项目", True),
 "AL025": (0, "普通「三个村」泛指，异指海南「三村」品牌", False),
 "AL026": (0, "通用表述「技术赋能国际传播」子串命中，正文讲广西—东盟", False),
 "AL027": (1, "展示上报AI数字人平台与60个IP矩阵", True),
 "AL028": (0, "「小封签/食安封签」（食品封签）异指「小封智作」", False),
 "AL029": (1, "传播大脑合资公司与技术底座的主体陈述", True),
 "AL030": (0, "活动章程「合作媒体」列表出现春城晚报=报纸名", False),
 "AL031": (1, "中国青年报报道中国军号客户端上线", True),
 "AL032": (0, "人民日报同名栏目异指", False),
 "AL033": (1, "以区域超级传播平台为依托的实践陈述", True),
 "AL034": (1, "研究报告以灵感中国为样本并介绍机制", True),
 "AL035": (0, "报纸名《新华每日电讯》误命中", False),
 "AL036": (0, "他单位同名栏目（云视网「有声手账」）", False),
 "AL037": (0, "同 AL013（上接1版），与其他栏目并列的定位描述，正文主体非该栏目", True),
 "AL038": (0, "系列稿件讲邵伯古镇，项目名仅为栏目标签", True),
 "AL039": (0, "栏目期号稿件，正文为访谈内容", True),
 "AL040": (0, "他单位同名栏目，正文仅标题+日期（53字）", False),
 "AL041": (1, "入选案例展并介绍工程立意与做法", True),
 "AL042": (0, "栏目期号稿件，正文为访谈内容", True),
 "AL043": (0, "名录式列举三案例（单位+名称）", True),
 "AL044": (0, "文博会重庆晚报展台四项成果列举，无项目陈述", True),
 "AL045": (1, "入选稿描述平台功能与合作", True),
 "AL046": (1, "2025年春尚大典活动实体报道", True),
 "AL047": (0, "北京延庆三个村老年餐桌泛指，异指海南「三村」品牌", False),
 "AL048": (1, "以「打造数字员工元曦IP」为成果陈述", True),
 "AL049": (0, "「食安封签」异指「小封智作」", False),
 "AL050": (1, "传播大脑两周年发布会主体报道", True),
}

# 抽取 Agent 报出的 false_positive_candidates（project_id, publication_id）
FP = [
 ("P02", 81484), ("P02", 81559), ("P02", 352921), ("P02", 353042), ("P02", 528045),
 ("P02", 81502), ("P02", 1911051), ("P02", 352985), ("P02", 528075), ("P02", 81518),
 ("P02", 353019), ("P02", 527933), ("P02", 528216), ("P02", 2255247),
 ("P26", 262050), ("P26", 327863), ("P26", 352921), ("P26", 431634), ("P26", 367908),
 ("P26", 262192),
 ("P35", 307263), ("P35", 453128), ("P35", 628026),
 ("P36", 352921), ("P36", 353042), ("P36", 528045), ("P36", 352985), ("P36", 528075),
 ("P58", 2030902), ("P58", 346131), ("P58", 2030914),
 ("P18", 874098), ("P18", 1580354), ("P18", 1787967), ("P18", 1939797), ("P18", 1952632),
 ("P18", 198493), ("P18", 881934), ("P18", 1582560), ("P18", 1941011), ("P18", 1579926),
 ("P18", 1596157), ("P18", 1920683),
]
FP_SET = set(FP)


def wilson(k, n, z=1.96):
    if n == 0:
        return (float("nan"), float("nan"))
    p = k / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * ((p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5) / denom
    return (max(0.0, centre - half), min(1.0, centre + half))


def rate(df, col):
    k = int((df[col] == 1).sum())
    n = len(df)
    d = int((df[col] == 0).sum())
    u = int((df[col].astype(str) == "unsure").sum())
    lo, hi = wilson(k, n)
    return dict(n=n, k=k, d=d, unsure=u, precision=(k / n if n else float("nan")),
                wilson_lo=lo, wilson_hi=hi)


def main(write=True):
    import duckdb
    s = pd.read_csv(SAMPLE, encoding="utf-8-sig", dtype={"publication_id": "Int64"})
    missing = [i for i in s.sample_id if i not in J]
    assert not missing, f"未判读: {missing}"

    s["judged_correct"] = s.sample_id.map(lambda x: J[x][0])
    s["judge_note"] = s.sample_id.map(lambda x: J[x][1])
    s["judge_loose"] = s.sample_id.map(lambda x: 1 if J[x][2] else 0)
    s["reason"] = s.judge_note  # 任务书要求列名 reason（与样本预置的 judge_note 同值）
    s["is_fp_flagged_by_extraction"] = [
        bool((p, int(q)) in FP_SET) for p, q in zip(s.project_id, s.publication_id)
    ]

    # 交叉核对：抽到的文档里被抽取 Agent 标为 FP 的
    ov = s[s.is_fp_flagged_by_extraction][["sample_id", "project_id", "publication_id", "judged_correct", "judge_note"]]
    print("\n=== 与抽取 Agent false_positive_candidates 重叠（%d 行）===" % len(ov))
    print(ov.to_string(index=False) if len(ov) else "（无重叠）")

    overall = rate(s, "judged_correct")
    loose = rate(s, "judge_loose")
    print("\n=== 总体（严格主体口径）===", overall)
    print("=== 总体（宽松指称口径）===", loose)

    # 从 retrieval_log_v2 回填 match_type（project_name / alias），只读
    con0 = duckdb.connect()
    mt = con0.execute("""
        SELECT DISTINCT publication_id, project_id, matched_term, match_type
        FROM 'outputs/staged/retrieval_log_v2.parquet'
    """).df()
    con0.close()
    s = s.merge(mt, on=["publication_id", "project_id", "matched_term"], how="left")
    print("[match_type 分布]", s.match_type.value_counts(dropna=False).to_dict())
    by_match_type = {str(r): rate(g, "judged_correct") for r, g in s.groupby("match_type", dropna=False)}

    by_risk = {r: rate(g, "judged_correct") for r, g in s.groupby("alias_risk")}
    by_type = {r: rate(g, "judged_correct") for r, g in s.groupby("alias_type")}
    for k, v in by_risk.items():
        print(f"[risk={k}]", v)
    for k, v in by_type.items():
        print(f"[type={k}]", v)

    main_sub = s[s.alias_risk.isin(["exact", "low", "medium"])]
    main_rate = rate(main_sub, "judged_correct")
    exact_low = s[s.alias_risk.isin(["exact", "low"])]
    exact_low_rate = rate(exact_low, "judged_correct")
    print("\n[主口径 exact+low+medium]", main_rate)
    print("[exact+low]", exact_low_rate)

    # 分层：抽样是否按 alias_risk 均衡（若非按比例，总体率需加权）
    print("\n=== alias_risk 样本构成 ===")
    print(s.alias_risk.value_counts().to_string())
    print("\n=== match_type 构成 ===")
    print(s.alias_type.value_counts().to_string())

    stats = dict(
        overall=overall, loose=loose, by_risk=by_risk, by_type=by_type,
        by_match_type=by_match_type,
        main_rule=main_rate, exact_low=exact_low_rate,
        overlap_with_extraction_fp=int(len(ov)),
        overlap_agree=int((ov.judged_correct == 0).sum()) if len(ov) else 0,
        n_rows=len(s),
    )
    (AUDIT / "_alias_precision_stats.json").write_text(
        json.dumps(stats, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    if write:
        s.to_csv(JUDGED, index=False, encoding="utf-8-sig")
        print("\n写出", JUDGED, len(s), "行")
    return s, stats


if __name__ == "__main__":
    main()
