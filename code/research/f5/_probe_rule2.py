# -*- coding: utf-8 -*-
"""临时探针2：句子窗口共现（功能词与部署词）校准。"""
import time
import duckdb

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


def window_pattern(func_words, deploy_words, win=40):
    f = "|".join(func_words)
    d = "|".join(deploy_words)
    sep_l = f"[^。；！？\\n]{{0,{win}}}"
    return f"(?:{f}){sep_l}(?:{d})|(?:{d}){sep_l}(?:{f})"


def main():
    con = duckdb.connect()
    con.execute("SET threads=8; SET memory_limit='6GB'")
    for name, lex in [("core", CORE), ("broad", BROAD)]:
        for win in (40, 60):
            t = time.time()
            conds = [f"regexp_matches(coalesce(body_text,''), '{window_pattern(v, DEPLOY, win)}')" for v in lex.values()]
            anycond = " OR ".join(conds)
            q = f"""
            WITH d AS (
              SELECT media_id, CAST(year(publish_date) AS INT) y, CAST(quarter(publish_date) AS INT) q
              FROM read_parquet('{PQ}')
              WHERE {anycond}
            )
            SELECT count(*) FROM (SELECT DISTINCT media_id, y, q FROM d)
            """
            cells = con.execute(q).fetchone()[0]
            print(f"{name} win={win}: union cells={cells} elapsed={round(time.time()-t,1)}")
            for k, words in lex.items():
                cond1 = f"regexp_matches(coalesce(body_text,''), '{window_pattern(words, DEPLOY, win)}')"
                q1 = f"""
                WITH d AS (
                  SELECT media_id, CAST(year(publish_date) AS INT) y, CAST(quarter(publish_date) AS INT) q
                  FROM read_parquet('{PQ}') WHERE {cond1}
                ) SELECT count(*) FROM (SELECT DISTINCT media_id, y, q FROM d)
                """
                print(f"   {k}: {con.execute(q1).fetchone()[0]}")
            print("   batch elapsed", round(time.time() - t, 1))


if __name__ == "__main__":
    main()
