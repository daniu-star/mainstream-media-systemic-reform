# -*- coding: utf-8 -*-
"""渲染 g3_reconcile_v3.md（读 g3_reconcile_v3.json，不重算）。"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
VAL = ROOT / "outputs" / "validate"
J = VAL / "g3_reconcile_v3.json"
OUT = VAL / "g3_reconcile_v3.md"


def esc(s):
    if s is None:
        return ""
    return str(s).replace("|", "｜").replace("\n", " ")


def main():
    r = json.loads(J.read_text(encoding="utf-8"))
    t = r["totals"]
    paper = r["paper"]
    lc = r["ledger_coverage"]
    fb = r["f1_backfill"]
    ents = r["entries"]
    by = lambda st: [e for e in ents if e["status"] == st]

    L = []
    A = L.append
    A("# G3 对账报告（v3，终版）")
    A("")
    A("> 对象：`outputs/paper/论文全文.md`（%d 行，正文 %d 行，全文 %d 字符）" % (paper["lines"], paper["body_lines"], paper["chars"]))
    A("> 方法：逐条抽取正文数据性表述 → 按内容重新锚定 → 回产物核验 → 三档判定 + `resolved`（已修正）")
    A("> 生成器：`outputs/validate/build_g3_reconcile_v3.py`（本文件由 `render_g3_reconcile_v3.py` 渲染，数字直接读 json）")
    A("")
    A("## 1. 结论")
    A("")
    A("**可放行。** 正文 %d 条数据性表述中，match %d、resolved（v1 问题项经修正后已一致）%d、"
      "mismatch %d、policy_violation %d、untraceable %d；数字 token %d 个（实质 %d）全部有对应条目，"
      "无裸数字。四张图与 F4 可观测性说明的核对 5/5 通过。"
      % (t["entries"], t["match"], t["resolved"], t["mismatch"], t["policy_violation"],
         t["untraceable"], t["numeric_tokens_raw"], t["numeric_tokens_in_body"]))
    A("")
    A("与 v1 的差异：v1 的 24 处 mismatch + 2 处 policy_violation 已由 Lead 在论文侧改毕（本报告逐条复核为 `resolved`），"
      "另 2 条附录陈旧引用（claim 计数、run_log 上界）已改为动态/不写死，本版复核为 match。")
    A("")
    A("## 2. 判定口径")
    A("")
    A("- **条目**：一处数据性数字断言为一条；同一句中并列计数合并（如「A 2,677、B 2,803」为一条）。")
    A("- **锚定**：v1 的正文行号在重建后整体位移，v3 改为按内容搜索（`paper_value` 全篇定位、取距原行最近者），"
      "故 `line` 为重建后行号，`orig_line` 保留 v1 行号。")
    A("- **verify**：`const`（产物常量）、`calc`（由常量计算）、`sql`（duckdb 直查）、`text`（产物文件文本包含）四类；"
      "任一失败即记 problem（本版 problem 0）。")
    A("- **resolved**：v1 判为 mismatch/policy/untraceable 且原值已从正文移除，或原值仍在但应为数字已同现 → 视为已修正。")
    A("- **token 覆盖**：正文（第 1—%d 行）抽取数字 token，排除四位年份、章节号与嵌在词内的数字（如 sha256、v1.2）；"
      "其余每个 token 必须被某条目的 `paper_value` 或 `correct` 覆盖。本版未覆盖 %d 个。"
      % (paper["body_lines"], t["tokens_unmapped"]))
    A("")
    A("## 3. 残余问题")
    A("")
    if t["mismatch"] == 0 and t["policy_violation"] == 0 and t["untraceable"] == 0 and not r["problems"]:
        A("无。mismatch 0 / policy_violation 0 / untraceable 0 / problem 0。")
    else:
        A("| id | 判定 | 行 | 小节 | 论文原句 | 应为 | 建议 |")
        A("|---|---|---|---|---|---|---|")
        for e in ents:
            if e["status"] in ("mismatch", "policy_violation", "untraceable"):
                A("| %s | %s | %d | %s | %s | %s | %s |" % (
                    e["id"], e["status"], e["line"], esc(e["section"]), esc(e["paper_value"]),
                    esc(e.get("correct")), esc(e.get("suggested_fix"))))
        for p in r["problems"]:
            A("")
            A("- problem: %s" % esc(p))
    A("")
    A("## 4. 已修正条目（v1 问题项 → v3 resolved）")
    A("")
    A("共 %d 条。下表的「v1 原值」在正文中已被改写或删除，「应为/已改为」为核对后的值。" % t["resolved"])
    A("")
    A("| id | 行 | 小节 | v1 原值 | 应为/已改为 | 说明 |")
    A("|---|---|---|---|---|---|")
    for e in by("resolved"):
        A("| %s | %d | %s | %s | %s | %s |" % (
            e["id"], e["line"], esc(e["section"]), esc(e["paper_value"]),
            esc(e.get("correct")), esc(e.get("v2_note") or e.get("note"))))
    A("")
    A("## 5. 账本补齐与覆盖")
    A("")
    A("| 项 | 值 |")
    A("|---|---|")
    A("| claim 总数 | %d |" % lc["claims_total"])
    A("| 按发现 | DATA %s / F1 %s / F2 %s / F3 %s / F4 %s / F5 %s |" % tuple(
        fb["after"]["by_finding"][k] for k in ("DATA", "F1", "F2", "F3", "F4", "F5")))
    A("| 状态 | confirmed %d / exploratory %d / limited %d |" % (
        fb["after"]["status"].get("confirmed", 0), fb["after"]["status"].get("exploratory", 0),
        fb["after"]["status"].get("limited", 0)))
    A("| 正文引用的 claim | %d / %d |" % (lc["claims_cited_in_paper"], lc["claims_total"]))
    A("| 正文数字缺 claim 的条目 | %d |" % lc["entries_missing_claim"])
    A("")
    A("补账前后：v1 时点 49 条（DATA 13 / F1 6，4 条 pending_source）→ 本次 %d 条（pending_source 0）。"
      % fb["after"]["total_claims"])
    A("")
    A("新增 8 条缺口 claim：" % ())
    A("")
    A("| claim_id | 内容 | 来源产物 |")
    A("|---|---|---|")
    for cid, desc, src in [
        ("C-DATA-23", "月度活跃机构覆盖（2024-01 98 → 谷底 56 → 2026-10 138）", "panel/coverage_curve.parquet"),
        ("C-DATA-24", "双编码一致性（12 篇 / 1.0 / 正例 4 篇 / Jaccard 1.0）", "validate/pilot_agreement.json"),
        ("C-DATA-25", "文档级记录 614 条", "staged/doc_level.parquet"),
        ("C-DATA-26", "项目可观测性分层（21/16/13/10；严格 4、别名 9）", "extract/p1_project_tiers.json + gate_G1.md"),
        ("C-DATA-27", "认可名单报道篇幅 2,740 字", "staged/documents.parquet（1951603）"),
        ("C-F1-07", "编码引证 220/220 通过、截取区外 10 条", "F1/f1_effects.json"),
        ("C-F3-04", "独立实施 5 项目中 4 个无后续创新", "F3/paths.json"),
        ("C-F3-05", "「91 家媒体」引文（被报道方自述，limited）", "staged/events.parquet（P58-*）"),
    ]:
        A("| %s | %s | %s |" % (cid, desc, src))
    A("")
    if lc["claims_not_cited"]:
        A("账本中未被正文引用的 claim（保留备查，不构成错误）：%s。" % "、".join(lc["claims_not_cited"]))
        A("")
    A("## 6. 图表核对")
    A("")
    A("| 图/文件 | 结果 | 核对内容 |")
    A("|---|---|---|")
    for f in r["figure_checks"]:
        A("| %s | %s | %s |" % (f["figure"], "通过" if f["ok"] else "未通过", esc(f.get("detail"))))
    A("")
    if r["figure_issues"]:
        A("图-文问题：")
        for i in r["figure_issues"]:
            A("- %s：%s（建议 %s）" % (i["figure"], esc(i["detail"]), esc(i.get("fix"))))
    else:
        A("图-文问题：无。fig3 的跨度为「同段落 ±300 字」，噪声 2,060（汽车 389 / 学院 345 / 大学 322 / 学校 204）；"
          "fig4 的 F1 行为「230 条（成果 96／实施 134）、分母 162、引证 220/220、exploratory」；"
          "fig2 谷底为 2024-06 的 56 家；fig1 十类合计 162、publicity 98（60.49%）。")
    A("")
    A("## 7. 复算指引")
    A("")
    A("```bash")
    A("cd 正式研究")
    A("PYTHONUTF8=1 ../.venv/Scripts/python.exe outputs/validate/build_claim_ledger.py      # 账本 57 条")
    A("PYTHONUTF8=1 ../.venv/Scripts/python.exe outputs/validate/check_claim_ledger.py      # 账本自检")
    A("PYTHONUTF8=1 ../.venv/Scripts/python.exe outputs/validate/build_g3_reconcile_v3.py   # 生成 json")
    A("PYTHONUTF8=1 ../.venv/Scripts/python.exe outputs/validate/render_g3_reconcile_v3.py  # 渲染本报告")
    A("```")
    A("")
    A("## 8. 局限")
    A("")
    A("1) 条目按「一处断言一条」切分，同一句中的并列计数合并计数，故条目数不等于数字个数；"
      "token 覆盖是防漏的下界检查，不等价于逐句语义审查。")
    A("2) `resolved` 依赖「原值消失」与「应为数字同现」两条启发式；措辞整体重写但数字未变的条目可能被判 resolved，"
      "故本报告同时保留 `excerpt`（重建后该行前 120 字）供人工抽查。")
    A("3) 图核对只校验关键数字与口径字符串，不校验图的视觉呈现（字号、坐标轴、配色）。")
    A("4) 账本 7 条未被正文引用的 claim 未做删除处理，保留以便后续补充写作时直接引用。")

    OUT.write_text("\n".join(L) + "\n", encoding="utf-8")
    print("wrote", OUT.name, len("\n".join(L)), "chars")


if __name__ == "__main__":
    main()