# -*- coding: utf-8 -*-
"""临时探针：测试功能词×部署词在 机构-季度 层的覆盖规模，用于校准 rule layer 词表。"""
import time
import duckdb

PQ = "outputs/staged/documents.parquet"

FUNC = {
    "F_EDIT": ["智能采编", "智能写作", "AI写作", "写稿机器人", "机器人写稿", "智能审校",
               "智能剪辑", "AI剪辑", "智能生成", "AIGC", "智能生产", "智能排版",
               "智能推荐", "算法推荐", "中央厨房", "采编系统", "智能采编系统"],
    "F_ASSET": ["媒资", "媒体资产", "素材库", "图片库", "版权管理", "内容中台", "资源库",
                "内容库", "素材管理", "媒资系统", "版权交易", "版权确权", "内容资产管理"],
    "F_OPS": ["技术运维", "运维", "云平台", "系统维护", "技术支撑", "中台", "私有云",
              "机房", "网络安全", "等保", "技术平台", "调度系统", "监控系统"],
    "F_CONTENT": ["内容供给", "供稿", "内容输出", "供稿平台", "内容分发", "分发平台",
                  "内容服务", "内容共享", "供稿服务", "内容池"],
    "F_TRAINING": ["培训", "研修", "实训", "培训班", "工作坊", "训练营", "讲座"],
}
DEPLOY = ["部署", "上线", "接入", "启用", "建成", "投入运行", "投入使用", "正式运行",
          "开通", "落地", "投用", "试运行", "投产", "采购", "安装", "配置完成", "上线运行"]
NEG = ["尚未", "并未", "未部署", "未上线", "没有部署", "尚未部署", "尚未上线", "未接入",
       "没有接入", "不具备", "未启用", "未建成"]
PLAN = ["计划", "拟", "将于", "筹备", "招标", "预计", "规划", "意向", "即将", "正在建设"]


def alt(words):
    return "|".join(words)


def main():
    t0 = time.time()
    con = duckdb.connect()
    con.execute("SET threads=8; SET memory_limit='6GB'")
    dep = alt(DEPLOY)
    neg = alt(NEG)
    plan = alt(PLAN)

    # 每功能：文档数、文档∧部署数
    exprs = []
    for k, words in FUNC.items():
        pat = alt(words)
        exprs.append(f"count(*) FILTER (WHERE regexp_matches(coalesce(body_text,''), '{pat}')) AS {k}_docs")
        exprs.append(
            f"count(*) FILTER (WHERE regexp_matches(coalesce(body_text,''), '{pat}') "
            f"AND regexp_matches(coalesce(body_text,''), '{dep}')) AS {k}_deploy"
        )
    row = con.execute(f"SELECT {', '.join(exprs)} FROM read_parquet('{PQ}')").fetchone()
    print("doc-level:")
    for i, k in enumerate(FUNC):
        print(f"  {k}: docs={row[2*i]:,} deploy={row[2*i+1]:,}")
    print("elapsed", round(time.time() - t0, 1))

    # union of cells with any function ∧ deploy
    conds = []
    for k, words in FUNC.items():
        pat = alt(words)
        conds.append(
            f"(regexp_matches(coalesce(body_text,''), '{pat}') "
            f"AND regexp_matches(coalesce(body_text,''), '{dep}'))"
        )
    anycond = " OR ".join(conds)
    q = f"""
    WITH d AS (
      SELECT media_id, CAST(year(publish_date) AS INT) y, CAST(quarter(publish_date) AS INT) q
      FROM read_parquet('{PQ}')
      WHERE {anycond}
    )
    SELECT count(*) FROM (SELECT DISTINCT media_id, y, q FROM d)
    """
    t = time.time()
    print("cells with any function+deploy:", con.execute(q).fetchone()[0], "elapsed", round(time.time() - t, 1))

    # per-function cells
    for k, words in FUNC.items():
        pat = alt(words)
        q = f"""
        WITH d AS (
          SELECT media_id, CAST(year(publish_date) AS INT) y, CAST(quarter(publish_date) AS INT) q
          FROM read_parquet('{PQ}')
          WHERE regexp_matches(coalesce(body_text,''), '{pat}')
            AND regexp_matches(coalesce(body_text,''), '{dep}')
        )
        SELECT count(*) FROM (SELECT DISTINCT media_id, y, q FROM d)
        """
        print(f"  cells {k}:", con.execute(q).fetchone()[0])
    print("total elapsed", round(time.time() - t0, 1))


if __name__ == "__main__":
    main()
