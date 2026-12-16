"""向 04_运行日志/run_log.md 追加 R-050（F4 裁决），写后回读校验无重复。"""
from pathlib import Path

LOG = Path(__file__).resolve().parents[2] / "04_运行日志" / "run_log.md"
ENTRY = (
    "R-050 | 2026-11-24 19:22 | longitudinal | task-19 / P1-F4 | "
    "F4 机构—供方边表精度裁决：R1/R2/R3 三套规则逐条判读，写裁决与可验证边表 | "
    "`outputs/staged/documents.parquet`（只读，222 万篇）、`outputs/staged/panel/media_map.parquet`、"
    "`outputs/F4/_r2_context.txt`、`_r3_context.txt` | "
    "`outputs/F4/edge_precision_judge.csv`（R1 100 条）、`edge_precision_r2_judge.csv`（61 对）、"
    "`edge_precision_r3_judge.csv`（7 对）、`edges_clean.parquet`（6 条可验证边）、"
    "`control_group_map.csv`、`network_summary.json`、`f4_verdict.md`、"
    "`code/f4/provider_lexicon.py`、`build_provider_edges.py`、`r2_strict.py`、`r3_subject.py`、`f4_verdict_build.py` | "
    "结论：①R1 原始规则（供方别名+动词±300 字）100 条抽样判对 10 条，precision 0.10（Wilson [0.055,0.174]），"
    "错误四族为 third_party_receiver（他机构/政府/院校采用被误归发布媒体，最多）、distribution_channel（抖音/视频号渠道分发，"
    "字节系 25 条全错）、generic_phrase（共建/战略合作泛词）、old_news_or_listing（榜单/公益/赞助/旧闻）；"
    "②R2 收紧（排除渠道别名、同句连接词、跨度≤60）后 115 行/61 对，全量判读 9/61=0.148（Wilson [0.075,0.271]），"
    "self_reference 病灶未除：句中任意“本报/本报讯”即把发布机构当接收方，42/61 属他机构误归；"
    "③R3 结构主语规则（媒体名紧邻连接词、为并列结构第一项，媒体与供方间仅 ≤14 字机构后缀，署名不作主语）"
    "得 7 对，全量判读 6/7=0.857（Wilson [0.487,0.973]），点估计接近 0.85 但下界远低于 0.80，"
    "且池内只有 7 条（即使 7/7 全对下界也仅 0.61），样本量本身无法达标；④按二选一裁决为（b）F4 不可支撑集中度分析："
    "可验证边仅 6 条、覆盖 5 家媒体/3 家供方/3 个控制集团（其中 2 条 intra_group），"
    "`network_summary.json` 只留描述性计数（concentration_indices.computed=false），不产出任何 HHI/集中度/收缩数字；"
    "⑤已触发 DG-F4-2（F4 降级），需走冻结变更（新 plan 版本+全量重算），本任务不改 `config/`。"
    "下一步：Lead 依据 `f4_verdict.md` 决定是否走冻结变更并把该限制写入论文限制节。"
)


def main() -> None:
    text = LOG.read_text(encoding="utf-8")
    assert "R-050" not in text, "R-050 已存在，勿重复追加"
    assert text.endswith("\n")
    LOG.write_text(text + ENTRY + "\n", encoding="utf-8")
    back = LOG.read_text(encoding="utf-8")
    assert back.count("R-050 |") == 1, "R-050 追加后计数异常"
    import re
    ids = [int(x) for x in re.findall(r"^R-(\d{3})", back, re.M)]
    print("appended R-050; entries=", len(ids), "max=", max(ids), "dup=", len(ids) - len(set(ids)))
    print("chars=", len(back))


if __name__ == "__main__":
    main()
