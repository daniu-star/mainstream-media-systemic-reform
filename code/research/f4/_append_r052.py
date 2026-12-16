"""向 run_log.md 插入 R-052（f4_observability.md 交付），幂等且写后回读校验。"""
from __future__ import annotations

import re
from pathlib import Path

LOG = Path(__file__).resolve().parents[2] / "04_运行日志" / "run_log.md"

ENTRY = (
    "R-052 | 2026-11-24 19:15 | longitudinal | task-19 / P1-F4 | 补 f4_observability.md："
    "损失漏斗、6 条可验证边明细、噪声族构成与论文可用表述（全部复用已有产物，不新跑大查询） | "
    "`outputs/F4/provider_edges_stats.json`、`provider_edges_r2_stats.json`、`provider_edges_r3_stats.json`、"
    "`edge_precision_stats.json`、`edge_precision_judge.csv`、`edge_precision_r2_judge.csv`、"
    "`edge_precision_r3_judge.csv`、`edges_clean.parquet` | "
    "`outputs/F4/f4_observability.md`、`code/f4/_append_r052.py` | "
    "结论：①漏斗实测 18,398 候选 docs → R1 7,476 行/5,394 篇 → 方向已知 404 行（5.4%）→ 去噪 326 行 → "
    "去重 148 对 → R2 115 行/61 对 → R3 15 行/7 对 → 可验证 6 条；最大损失在“句内解析不出采用方”一层，"
    "说明新闻文本极少同句给出采用方与供给方。②6 边明细（含 publication_id、控制集团、引文、判读结论）："
    "北京日报×华为 1575386、央视网×华为 1920997、湖南日报×华为 358070、海南日报×腾讯 761559、"
    "湖南日报×腾讯 391850、安徽日报×传播大脑 1549860；5 家媒体/3 家供方/3 个控制集团。"
    "③噪声族：R1 判错 90 条中 third_party_receiver 47（52.2%）、distribution_channel 33（36.7%）、"
    "old_news_or_listing 7（7.8%）、generic_phrase 3（3.3%）；R2 他机构误归 42/61=68.9%。"
    "④可用表述 5 句，仅“可辨性极低/观测下界”，无“集中度/收缩/垄断”字样。"
    "⑤口径注记：clean 行/对按 parquet 实测为 326/148（343/150 为另一时点中间数），已在文中注明。"
    "下一步：等 shard4/5/6 到齐后做 F4 季度快照描述统计（只描述边数/机构数随时间）。\n"
)


def main() -> None:
    text = LOG.read_text(encoding="utf-8")
    if "R-052 |" in text:
        print("R-052 already present, skip")
    else:
        pos = text.find("R-053 |")
        if pos < 0:
            raise SystemExit("R-053 anchor not found; refuse to append blindly")
        text = text[:pos] + ENTRY + text[pos:]
        LOG.write_text(text, encoding="utf-8")
    back = LOG.read_text(encoding="utf-8")
    nums = re.findall(r"^R-(\d{3}) \|", back, re.M)
    print("entries:", len(nums), "max:", max(nums))
    print("R-052 count:", back.count("R-052 |"))
    i = back.find("R-052 |")
    print("order ok:", back.find("R-050 |") < i < back.find("R-053 |"))


if __name__ == "__main__":
    main()
