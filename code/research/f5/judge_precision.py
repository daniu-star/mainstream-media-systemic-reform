#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""F5 规则层精确率判读：合并高 n 样本与随机单元样本，出 judge CSV 与 report。

判读口径（人工逐条读上下文后固化，样本见两份 CSV 的 context 列）：
- yes = 该篇可支撑"该机构在该季度对该功能有部署/运行证据"（主体=本机构、事实=已部署/已运行、
  功能吻合）。签约、计划、第三方主体、同名泛词、政策论述、他领域共现一律 no。
- 输入：
  outputs/F5/rule_precision_sample50.csv        高 n_deploy 格（噪声上界）
  outputs/F5/rule_precision_sample50_random.csv 随机单元（cell 无偏）
- 输出：
  outputs/F5/rule_precision_judge.csv
  outputs/F5/rule_precision_report.md
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import pandas as pd

CODE = Path(__file__).resolve().parent
ROOT = CODE.parents[1]
OUT = ROOT / "outputs" / "F5"
HIGH = OUT / "rule_precision_sample50.csv"
RAND = OUT / "rule_precision_sample50_random.csv"
JUDGE = OUT / "rule_precision_judge.csv"
REPORT = OUT / "rule_precision_report.md"

FUNCS_CN = {
    "F_EDIT": "智能采编",
    "F_ASSET": "媒资管理",
    "F_OPS": "技术运维",
    "F_CONTENT": "内容供给",
    "F_TRAINING": "培训",
}

# 判读结果：sample_id -> (judged_correct, judge_note)
HIGH_JUDGE = {
    "J015": ("yes", "新华日报《历史报全量数据库产品发布》：本机构历史报纸全量数字化建成并对外发布，构成媒资管理部署/运行证据。"),
}
HIGH_NOTE = {
    "F_EDIT": "非本机构采编部署：涉银行/影企/数据标注/政务执法/学校实训等第三方 AIGC 场景，或仅畅想/计划。",
    "F_ASSET": "非本机构媒资系统：第三方素材库/本地部署/内容平台，主语非申报媒体。",
    "F_OPS": "非本机构技术运维：银行农机、电网、小区设施、停车、太空算力、电力、虚拟电厂等第三方运维。",
    "F_CONTENT": "非本机构内容供给：政策论述、会议表述、CDN/算法平台、体育文创供稿等。",
    "F_TRAINING": "非本机构培训：社区书记班、农职院、电商、仿真培训中心、医保、食品安全等第三方培训。",
}
RAND_JUDGE = {
    "R043": ("yes", "中山日报社把 AI 实战经验带进肇庆课堂、培训预约排到年底并已培养 600 名创作者，构成本机构培训能力部署/运行证据。"),
}
RAND_NOTE = {
    "F_EDIT": "非本机构智能采编部署：政策论述、他领域 AI 应用、第三方项目或仅签约/计划。",
    "F_ASSET": "非本机构媒资/版权系统：版权案例、第三方数据库、图书评论等。",
    "F_OPS": "非本机构技术运维：雄安巡检、物流枢纽、数字农业、村播学院等第三方系统。",
    "F_CONTENT": "非本机构内容供给：政策文件、思政/文化评论、其他行业供给。",
    "F_TRAINING": "非本机构培训：人大/公安/退役军人/应急/赛事等第三方培训。",
}


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return 0.0, 1.0
    p = k / n
    den = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / den
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return max(0.0, centre - half), min(1.0, centre + half)


def judge_one(row: pd.Series, design: str) -> tuple[str, str]:
    table, notes = (HIGH_JUDGE, HIGH_NOTE) if design == "high_n" else (RAND_JUDGE, RAND_NOTE)
    sid = row["sample_id"]
    if sid in table:
        return table[sid]
    fn = row["function_code"]
    return "no", notes.get(fn, "不构成该机构该季度该功能部署/运行证据。")


def fmt_pct(x: float) -> str:
    return f"{x * 100:.1f}%"


def main() -> int:
    frames = []
    for path, design in ((HIGH, "high_n"), (RAND, "random_cell")):
        df = pd.read_csv(path, encoding="utf-8-sig")
        df["sample_design"] = design
        df[["judged_correct", "judge_note"]] = df.apply(
            lambda r: pd.Series(judge_one(r, design)), axis=1
        )
        frames.append(df)
    judge = pd.concat(frames, ignore_index=True)
    cols = [
        "sample_design", "sample_id", "publication_id", "function_code", "function_name",
        "org_id", "org_name", "quarter", "n_deploy_docs_cell", "title", "publish_date",
        "judged_correct", "judge_note",
    ]
    judge[cols].to_csv(JUDGE, index=False, encoding="utf-8-sig")

    rows = []
    for design in ("high_n", "random_cell"):
        sub = judge[judge["sample_design"] == design]
        for fn in FUNCS_CN:
            s = sub[sub["function_code"] == fn]
            k = int((s["judged_correct"] == "yes").sum())
            n = int(len(s))
            lo, hi = wilson(k, n)
            rows.append({"sample_design": design, "function_code": fn,
                         "function_name": FUNCS_CN[fn], "n": n, "yes": k,
                         "precision": k / n if n else float("nan"),
                         "ci_low": lo, "ci_high": hi})
    per = pd.DataFrame(rows)

    comb = []
    for fn in FUNCS_CN:
        s = judge[judge["function_code"] == fn]
        k = int((s["judged_correct"] == "yes").sum())
        n = int(len(s))
        lo, hi = wilson(k, n)
        comb.append({"function_code": fn, "function_name": FUNCS_CN[fn], "n": n,
                     "yes": k, "precision": k / n if n else float("nan"),
                     "ci_low": lo, "ci_high": hi})
    comb = pd.DataFrame(comb)
    k_all = int((judge["judged_correct"] == "yes").sum())
    n_all = int(len(judge))
    lo_all, hi_all = wilson(k_all, n_all)

    lines = []
    lines.append("# F5 规则层精确率判读报告（T0.8/T1 证据层口径检验）\n")
    lines.append(f"- 判读样本：`rule_precision_sample50.csv`（高 n_deploy 格，噪声上界，n=50）+ "
                 f"`rule_precision_sample50_random.csv`（随机单元，cell 无偏，n=50）。")
    lines.append("- 判读口径：yes = 该篇可支撑「该机构在该季度对该功能有部署/运行证据」（主体=本机构、"
                 "事实=已部署/已运行、功能吻合）；签约/计划/第三方主体/同名泛词/政策论述一律 no。")
    lines.append("- 判读方式：人工逐条阅读 `context` 列（函数词±40 字窗口 + 部署词共现），"
                 "结果见 `rule_precision_judge.csv`。\n")
    lines.append("## 分功能精确率（合并 20 篇/功能：10 高 n + 10 随机）\n")
    lines.append("| 功能 | 判读 n | yes | 精确率 | Wilson 95% CI |")
    lines.append("|---|---|---|---|---|")
    for _, r in comb.iterrows():
        lines.append(f"| {r.function_name} | {r.n} | {r.yes} | {fmt_pct(r.precision)} | "
                     f"[{fmt_pct(r.ci_low)}, {fmt_pct(r.ci_high)}] |")
    lines.append(f"| **合计** | {n_all} | {k_all} | **{fmt_pct(k_all / n_all)}** | "
                 f"[{fmt_pct(lo_all)}, {fmt_pct(hi_all)}] |\n")
    lines.append("## 抽样设计对照\n")
    lines.append("| 样本设计 | n | yes | 精确率 | Wilson 95% CI |")
    lines.append("|---|---|---|---|---|")
    for design, label in (("high_n", "高 n_deploy 格（噪声上界）"), ("random_cell", "随机单元（cell 无偏）")):
        s = judge[judge["sample_design"] == design]
        k = int((s["judged_correct"] == "yes").sum())
        n = int(len(s))
        lo, hi = wilson(k, n)
        lines.append(f"| {label} | {n} | {k} | {fmt_pct(k / n)} | [{fmt_pct(lo)}, {fmt_pct(hi)}] |")
    lines.append("")
    lines.append("## 结论与处置建议\n")
    lines.append(f"- 两种设计精确率一致（高 n 1/50，随机 1/50），说明证据格中「本机构真实部署」占比极低；"
                 f"合并精确率 {fmt_pct(k_all / n_all)}（Wilson 95% CI [{fmt_pct(lo_all)}, {fmt_pct(hi_all)}]）。")
    lines.append("- 主要误差机制：①同名泛词（运维/培训/内容供给/素材库）把第三方主体大量吸进证据格；"
                 "②媒体机构自身的技术部署报道在语料中占比极低，且常以「某某平台上线」等不点名功能词的形式出现。"
                 "→ 关键词规则层无法单独承担 F5 证据判定，mention ≠ deploy。")
    lines.append("- `panel_build.py` 的 `precision_weight` 采用本表分功能精确率（Laplace 平滑 "
                 "(k+1)/(n+2)，避免 0 值把整列抹平）：" +
                 "、".join(f"{r.function_name} {r.precision:.3f}" for _, r in comb.iterrows()) + "。")
    lines.append("- 按任务阈值（精确率 <0.5 → F5 判 limited/feasibility_only），本轮规则层直接触发降级；"
                 "后续如需恢复 F5 主分析，须先用 LLM 抽取对证据格逐篇判读（300 篇判读包已备）。")
    lines.append(f"- 抽样限制：两次抽样都只覆盖「规则层判为有证据」的格，估计的是**精确率**，"
                 f"不覆盖漏召（recall）；不能据此推断未提及机构没有部署。")
    lines.append("")
    lines.append("## 复现\n")
    lines.append("```bash")
    lines.append("cd 正式研究 && PYTHONUTF8=1 ../.venv/Scripts/python.exe code/f5/make_precision_sample.py")
    lines.append("cd 正式研究 && PYTHONUTF8=1 ../.venv/Scripts/python.exe code/f5/make_random_sample.py")
    lines.append("cd 正式研究 && PYTHONUTF8=1 ../.venv/Scripts/python.exe code/f5/judge_precision.py")
    lines.append("```")
    REPORT.write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(json.dumps({
        "judge_rows": len(judge), "yes": k_all,
        "precision": round(k_all / n_all, 4),
        "ci": [round(lo_all, 4), round(hi_all, 4)],
        "by_func": {r.function_code: round(r.precision, 4) for _, r in comb.iterrows()},
        "report": str(REPORT), "judge_csv": str(JUDGE),
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
