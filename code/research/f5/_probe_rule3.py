# -*- coding: utf-8 -*-
"""临时探针3：一次扫描算 5 功能 × (mention, deploy-window40) 的 机构-季度 覆盖。"""
import time
import duckdb
import pandas as pd

PQ = "outputs/staged/documents.parquet"
CORE = {
    "F_EDIT": ["智能采编", "智能写作", "AI写作", "写稿机器人", "机器人写稿", "智能审校",
               "智能剪辑", "AI剪辑", "智能生成", "AIGC"],
    "F_ASSET": ["媒资", "媒体资产", "素材库", "版权管理", "内容中台", "媒资系统", "内容资产管理"],
    "F_OPS": ["技术运维", "运维", "云平台", "系统维护", "技术支撑", "私有云", "技术平台"],
    "F_CONTENT": ["内容供给", "供稿", "内容输出", "内容分发", "分发平台"],
    "F_TRAINING": ["培训", "研修", "实训", "培训班", "工作坊"],
}
BROAD = {
    "F_EDIT": CORE["F_EDIT"] + ["智能生产", "智能排版", "智能推荐", "算法推荐", "中央厨房", "采编系统"],
    "F_ASSET": CORE["F_ASSET"] + ["资源库", "内容库", "素材管理", "版权交易", "版权确权"],
    "F_OPS": CORE["F_OPS"] + ["中台", "机房", "网络安全", "等保", "调度系统", "监控系统"],
    "F_CONTENT": CORE["F_CONTENT"] + ["内容服务", "内容共享", "供稿服务", "内容池"],
    "F_TRAINING": CORE["F_TRAINING"] + ["训练营", "讲座"],
}
DEPLOY = ["部署", "上线", "接入", "启用", "建成", "投入运行", "投入使用", "正式运行",
          "开通", "落地", "投用", "试运行", "投产", "采购", "安装", "配置完成", "上线运行"]


def wpat(terms, win=40):
    f = "|".join(terms)
    d = "|".join(DEPLOY)
    sep = "[^。；！？\\n]{0," + str(win) + "}"
    return "(?:" + f + ")" + sep + "(?:" + d + ")|(?:" + d + ")" + sep + "(?:" + f + ")"


def run(name, lex):
    con = duckdb.connect()
    con.execute("SET threads=8; SET memory_limit='6GB'; SET preserve_insertion_order=false;")
    t = time.time()
    filters = []
    for code, terms in lex.items():
        filters.append("count(*) FILTER (WHERE regexp_matches(coalesce(body_text,''), '" + "|".join(terms) + "')) AS " + code + "_m")
        filters.append("count(*) FILTER (WHERE regexp_matches(coalesce(body_text,''), '" + wpat(terms) + "')) AS " + code + "_d")
    anyc = " OR ".join([f"regexp_matches(coalesce(body_text,''), '{wpat(t)}')" for t in lex.values()])
    sql = ("WITH c AS (SELECT media_id, CAST(year(publish_date) AS INT) y, CAST(quarter(publish_date) AS INT) q, "
           "body_text FROM read_parquet('" + PQ + "')) "
           "SELECT media_id, y, q, " + ", ".join(filters) + " FROM c GROUP BY 1,2,3")
    df = con.execute(sql).df()
    print(name, "agg rows", len(df), "elapsed", round(time.time() - t, 1), flush=True)
    out = {}
    for code in lex:
        d = df[df[code + "_d"] > 0]
        out[code] = {"cells": int(len(d)), "orgs": int(d["media_id"].nunique()),
                     "docs_deploy": int(df[code + "_d"].sum()), "docs_mention": int(df[code + "_m"].sum())}
        print("  ", code, out[code], flush=True)
    union = df[[code + "_d" for code in lex]].gt(0).any(axis=1)
    print("  UNION cells", int(union.sum()), "orgs", int(df.loc[union, "media_id"].nunique()), flush=True)
    return out


if __name__ == "__main__":
    print("== core win40", flush=True)
    run("core", CORE)