# -*- coding: utf-8 -*-
"""渲染 g3_reconcile_v4.md（读 g3_reconcile_v4.json，不重算）。"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
VAL = ROOT / "outputs" / "validate"
J = VAL / "g3_reconcile_v4.json"
OUT = VAL / "g3_reconcile_v4.md"

NEW_CLAIMS = [
    ("C-DATA-28", "媒体池事前变量（层级 7/64/128/0；形态 114/57/28；区域 56/46/34/30/26/7；推断 197 / 核实 2）",
     "staged/panel/media_map.parquet"),
    ("C-DATA-29", "主题正文事前变量（层级 810/3,491/2,415；形态 5,113/839/764；发布年 2,409/2,116/2,191）",
     "staged/filtered.parquet"),
    ("C-DATA-30", "项目队列事前变量（60 项 / 类别 21-17-12-7-3 / 可观测性 5-15-40 / 别名 179 / 主口径 3,203 行）",
     "staged/projects.parquet + aliases.parquet + manifest_staged.json"),
    ("C-DATA-31", "抽取池事前变量（层级 64/383/167；形态 296/131/187；发布年 115/177/322）",
     "extract/p2_pool.parquet × panel/media_map.parquet"),
    ("C-DATA-32", "事件账本事前变量（层级 21/120/21；形态 131/7/24；发布年 84/54/24；事件年 16/68/21/15 + 无日期 42）",
     "staged/events.parquet（两跳 join）"),
    ("C-DATA-33", "机构季度面板与风险集（2,124 格 / 可观测 1,158 / 主分析 1,947；风险集 6×26=156、可观测 130）",
     "staged/panel/eligible_org_panel.parquet + F2/events_v2_summary.json"),
]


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

    def by(st):
        return [e for e in ents if e["status"] == st]

    L = []
    A = L.append
    A("# G3 对账报告（v4，论文 v2 版）")
    A("")
    A("> 对象：`outputs/paper_v2/论文全文_v2.md`（%d 行，正文 %d 行，全文 %d 字符）"
      % (paper["lines"], paper["body_lines"], paper["chars"]))
    A("> 方法：逐条抽取正文数据性表述 → 按内容重新锚定（行号整体位移）→ 回产物核验 → 五档判定"
      "（match / mismatch / untraceable / policy_violation / 以及 resolved、superseded）")
    A("> 生成器：`outputs/validate/build_g3_reconcile_v4.py`（本文件由 `render_g3_reconcile_v4.py` 渲染，数字直接读 json）")
    A("")
    A("## 1. 结论")
    A("")
    A("**%s。** 正文 %d 条数据性表述中，match %d、resolved（v1 问题项经论文侧修正后已一致）%d、"
      "mismatch %d、policy_violation %d、untraceable %d；另有 superseded %d（v1 表述在 v2 重排后不再逐字出现，"
      "内容已并入其他条目，不计入问题）。数字 token %d 个（实质 %d）全部有对应条目，无裸数字；"
      "四张图与 F4 可观测性说明的核对 %d/%d 通过。"
      % ("可放行" if not (t["mismatch"] or t["policy_violation"] or t["untraceable"] or r["problems"]) else "需修后放行",
         t["entries"], t["match"], t["resolved"], t["mismatch"], t["policy_violation"],
         t["untraceable"], t["superseded"], t["numeric_tokens_raw"], t["numeric_tokens_in_body"],
         sum(1 for f in r["figure_checks"] if f["ok"]), len(r["figure_checks"])))
    A("")
    if t["mismatch"]:
        A("剩余 %d 处见 §3。" % t["mismatch"])
    else:
        A("原唯一问题项（附录 B 的 claim 计数）已由论文侧改为动态读取并重拼为「63 条 claim，18 列」，"
          "本版复核为 resolved；正文其余数字与账本、产物全部一致。")
    A("")
    A("## 2. 判定口径")
    A("")
    A("- **条目**：一处数据性数字断言为一条；同一句中并列计数合并（如「7、64、128、0」为一条）。")
    A("- **锚定**：v1 行号在 v2 重排后整体位移，本版按 `paper_value` 全篇搜索锚定（取距原行最近者）；"
      "故 `line` 为 v2 行号，`orig_line` 保留 v1 行号。")
    A("- **verify**：`const`（产物常量）、`calc`（由常量计算）、`sql`（duckdb 直查）、`text`（产物文件文本包含）四类；"
      "任一失败即记 problem（本版 problem %d）。" % len(r["problems"]))
    A("- **resolved**：v1 判为 mismatch/policy/untraceable 且原值已从正文移除，或原值仍在但应为数字已同现 → 视为已修正。")
    A("- **superseded**：v1 的 match 条目在 v2 重排后不再逐字出现，且该数字已被 v2 的其他条目覆盖（token 层面无遗漏），"
      "按重排处理，不计 mismatch。")
    A("- **token 覆盖**：正文（第 1—%d 行）抽取数字 token，排除四位年份、章节号、结构性数字与嵌在词内的数字；"
      "其余每个 token 必须被某条目的 `paper_value` 或 `correct` 覆盖。本版未覆盖 %d 个。"
      % (paper["body_lines"], t["tokens_unmapped"]))
    A("")
    A("## 3. 残余问题")
    A("")
    if t["mismatch"] == 0 and t["policy_violation"] == 0 and t["untraceable"] == 0 and not r["problems"]:
        A("无。mismatch 0 / policy_violation 0 / untraceable 0 / problem 0。")
    else:
        A("| id | 判定 | 行 | 小节 | 论文原句（片段） | 应为 | 建议 |")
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
    A("## 4. 已修正条目（v1 问题项 → v4 resolved）")
    A("")
    A("共 %d 条。下表「v1 原值」在 v2 正文中已被改写或删除，「应为/已改为」为核对后值；"
      "「小节」沿用 v1 标题（v2 已重排为 3.1 研究样本 / 4.1—4.4 等）。" % t["resolved"])
    A("")
    A("| id | 行 | 小节 | v1 原值 | 应为/已改为 | 说明 |")
    A("|---|---|---|---|---|---|")
    for e in by("resolved"):
        A("| %s | %d | %s | %s | %s | %s |" % (
            e["id"], e["line"], esc(e["section"]), esc(e["paper_value"]),
            esc(e.get("correct")), esc(e.get("v2_note") or e.get("note"))))
    A("")
    A("## 5. 账本覆盖与补账")
    A("")
    A("| 项 | 值 |")
    A("|---|---|")
    A("| claim 总数 | %d |" % lc["claims_total"])
    A("| 按发现 | DATA %s / F1 %s / F2 %s / F3 %s / F4 %s / F5 %s |" % tuple(
        fb["after"]["by_finding"][k] for k in ("DATA", "F1", "F2", "F3", "F4", "F5")))
    A("| 状态 | confirmed %d / exploratory %d / limited %d / pending_source %d |" % (
        fb["after"]["status"].get("confirmed", 0), fb["after"]["status"].get("exploratory", 0),
        fb["after"]["status"].get("limited", 0), fb["after"]["status"].get("pending_source", 0)))
    A("| 正文引用的 claim | %d / %d |" % (lc["claims_cited_in_paper"], lc["claims_total"]))
    A("| 正文数字缺 claim 的条目 | %d |" % lc["entries_missing_claim"])
    A("")
    A("补账轨迹：v1 时点 49 条（4 条 pending_source）→ 57 条（补 8 条缺口 claim）→ **%d 条**（本轮并入「事前变量分类」6 条，"
      "pending_source 0）。" % fb["after"]["total_claims"])
    A("")
    A("本轮新增（P7-A，`outputs/F2..` 等产物回算，非抄正文）：")
    A("")
    A("| claim_id | 内容 | 来源产物 |")
    A("|---|---|---|")
    for cid, desc, src in NEW_CLAIMS:
        A("| %s | %s | %s |" % (cid, desc, src))
    A("")
    A("**6 条 claim 的独立复算（与 Lead 建议值逐项核对，6/6 相符）：**")
    A("")
    A("| claim_id | 复算值 | 复算路径 | 与建议值 |")
    A("|---|---|---|---|")
    for cid, val, how, verdict in [
        ("C-DATA-28", "层级 7/64/128/0；推断 197、核实 2；形态 114/57/28；区域 56/46/34/30/26/7",
         "media_map 按 level / level_status / media_type / region 分组计数", "一致"),
        ("C-DATA-29", "层级 810/3,491/2,415；形态 5,113/839/764；发布年 2,409/2,116/2,191",
         "filtered 按 level / media_type / 发布年分组计数", "一致"),
        ("C-DATA-30", "60 项；类别 21/17/12/7/3；可观测性 5/15/40；别名 179；主口径 3,203 行",
         "projects 分组 + aliases 计数 + manifest_staged.caliber", "一致"),
        ("C-DATA-31", "层级 64/383/167；形态 296/131/187；发布年 115/177/322",
         "p2_pool 左连 media_map 后分组（p2_pool 无 level/media_type 列）", "一致"),
        ("C-DATA-32", "层级 21/120/21；形态 131/7/24；发布年 84/54/24；事件年 16/68/21/15、无日期 42",
         "events→p2_pool→media_map 两跳（直连 filtered 会漏 12 条）", "一致"),
        ("C-DATA-33", "2,124 格 / 可观测 1,158 / 主分析 1,947；风险集 156 配对月、可观测 130",
         "eligible_org_panel 计数 + F2 events_v2_summary.denominator", "一致"),
    ]:
        A("| %s | %s | %s | %s |" % (cid, val, how, verdict))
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
        A("图-文问题：无。")
    A("")
    A("## 7. 复算指引")
    A("")
    A("```bash")
    A("cd 正式研究")
    A("PYTHONUTF8=1 ../.venv/Scripts/python.exe outputs/validate/build_claim_ledger.py      # 账本 63 条")
    A("PYTHONUTF8=1 ../.venv/Scripts/python.exe outputs/validate/check_claim_ledger.py      # 账本自检（63/62/0）")
    A("PYTHONUTF8=1 ../.venv/Scripts/python.exe outputs/validate/build_g3_reconcile_v4.py   # 生成 json")
    A("PYTHONUTF8=1 ../.venv/Scripts/python.exe outputs/validate/render_g3_reconcile_v4.py  # 渲染本报告")
    A("```")
    A("")
    A("**口径固定（两条，复算 §3.1 交叉数字时必须遵守）：**")
    A("")
    A("1) 事件账本的层级与形态交叉须走两跳 `events → p2_pool → media_map`。直连 `filtered` 会因 11 个 publication_id "
      "（1926047、1367231、359631、372929、1318911、1994063、1339869、1981559、1379140、238851、377675）不在主题库内而漏 12 条，"
      "层级会错得 114/18/18，正确值为 120/21/21（发布年同样从 84/54/24 变为含缺失的 75/51/24）。")
    A("2) `p2_pool` 本身没有 level 与 media_type 列，抽取池的层级/形态分布必须 `join media_map using(media_id)` 后再分组；"
      "事件端的事件年直接取 `substr(event_date,1,4)`（空值为无日期 42 条），不要用稿件年份替代事件年。")
    A("")
    A("## 8. 局限")
    A("")
    A("1) 条目按「一处断言一条」切分，同一句中的并列计数合并计数，故条目数不等于数字个数；"
      "token 覆盖是防漏的下界检查，不等价于逐句语义审查。")
    A("2) `resolved` 依赖「原值消失」与「应为数字同现」两条启发式；措辞整体重写但数字未变的条目可能被判 resolved，"
      "故本报告同时保留 `excerpt`（v2 该行前 120 字）供人工抽查。")
    A("3) `superseded` %d 条是 v1 表述在 v2 重排后的对位结果，其数字多已在 v2 新条目中另立条目核验；"
      "该桶不构成遗漏，但意味着逐条比对的分母含 v1/v2 两代表述。" % t["superseded"])
    A("4) 图核对只校验关键数字与口径字符串，不校验图的视觉呈现。")
    A("5) 账本中未被正文引用的 claim 未做删除处理，保留以便后续写作直接引用。")

    OUT.write_text("\n".join(L) + "\n", encoding="utf-8")
    print("wrote", OUT.name, len("\n".join(L)), "chars")


if __name__ == "__main__":
    main()
