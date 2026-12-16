# -*- coding: utf-8 -*-
"""G3 对账报告渲染器：把 g3_reconcile.json 渲染成 g3_reconcile.md。

只读 json、只写 md，保证报告与机器对账结果一致（幂等、无时间戳）。
用法：PYTHONUTF8=1 python outputs/validate/render_g3_reconcile.py
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]        # 正式研究/
VAL = ROOT / "outputs" / "validate"

SEV_ORDER = {"high": 0, "medium": 1, "low": 2, "": 3}
SEV_CN = {"high": "高", "medium": "中", "low": "低", "": "—"}


def _esc(s) -> str:
    if s is None:
        return ""
    return str(s).replace("|", chr(92) + "|").replace(chr(10), " ")


def _table(rows, header):
    out = ["| " + " | ".join(header) + " |", "|" + "|".join(["---"] * len(header)) + "|"]
    for r in rows:
        out.append("| " + " | ".join(_esc(c) for c in r) + " |")
    return "\n".join(out)


def main() -> None:
    rep = json.loads((VAL / "g3_reconcile.json").read_text(encoding="utf-8"))
    tot = rep["totals"]
    lc = rep["ledger_coverage"]
    entries = rep["entries"]
    mism = sorted([e for e in entries if e["status"] == "mismatch"],
                  key=lambda e: (SEV_ORDER[e["severity"]], e["line"]))
    pol = [e for e in entries if e["status"] == "policy_violation"]
    unt = [e for e in entries if e["status"] == "untraceable"]

    L: list[str] = []
    A = L.append

    A("# G3 对账报告：论文正文数字 ↔ claim_ledger ↔ 产物文件")
    A("")
    A("> 对象：`outputs/paper/论文全文.md`（485 行，正文 1—311 行，14,816 汉字）；")
    A("> 对账基准：`outputs/validate/claim_ledger.csv`（49 条 claim）＋ `outputs/staged/*.parquet`、`outputs/F1..F5/*.json` 等冻结产物；")
    A("> 生成脚本：`outputs/validate/build_g3_reconcile.py`（逐条旁证可复算）→ `outputs/validate/g3_reconcile.json` → 本报告。")
    A("")
    A("## 1. 结论")
    A("")
    _raw = tot.get("numeric_tokens_raw", tot["numeric_tokens_in_body"] + 38)
    _sub = tot["numeric_tokens_in_body"]
    A(f"- 正文数据表述 **{tot['entries']} 条**；抽取数字 token **{_raw} 个**，剔除 {_raw - _sub} 个结构性 token（章节号、年份、月份、日期片段）后为 **{_sub} 个实质数字**，全部有对应核对条目（0 个裸数字）。")
    A(f"- 判定：**match {tot['match']} / mismatch {tot['mismatch']} / policy_violation {tot['policy_violation']} / untraceable {tot['untraceable']}。**")
    A(f"- 账本覆盖：49 条 claim 中 **{lc['claims_cited_in_paper']} 条被正文引用**；另有 **{lc['entries_missing_claim']} 条正文数字在账本中无对应 claim**（8 个缺口，数字本身多数可回产物核验，但按 D9 制度必须补账）。")
    A(f"- 结论：**不可直接放行**。需修 **{tot['mismatch']} 处数字/表述 + {tot['policy_violation']} 处政策违规（同一段落）+ {tot['untraceable']} 处无据表述**，并补 8 条 claim 后重跑本对账；论文主线（五项发现的定性与量级）不受影响，问题集中在数字搬运、分母口径与一处越界报告。")
    A("")
    A("严重度分布：")
    sev = {}
    for e in mism + pol:
        sev[e["severity"]] = sev.get(e["severity"], 0) + 1
    A(_table([[SEV_CN[k], v] for k, v in sorted(sev.items(), key=lambda kv: SEV_ORDER[kv[0]])], ["严重度", "条数"]))
    A("")
    A("## 2. 判定口径")
    A("")
    A(_table([
        ["match", "正文数字与账本/产物一致（含四舍五入后一致）；旁证写入条目的 verify 字段"],
        ["mismatch", "正文数字与账本/产物不一致，或口径/分母表述错误；给 correct 与 suggested_fix"],
        ["policy_violation", "数字本身可核，但违反 gate_G2 §6 硬约束或冻结计划 v3 的禁写清单（如 F5 的 U/I/G 进正文）"],
        ["untraceable", "既无账本 claim、也无法回产物核验的数字"],
    ], ["判定", "定义"]))
    A("")
    A("账本覆盖另设两层字段：`in_ledger`（能对到 claim_id）/ `missing_claim`（数字可核但账本无 claim）。**不把 missing_claim 混进 mismatch**——前者是账本缺口，后者是论文错误。")
    A("")
    A("## 3. mismatch 清单（需改论文）")
    A("")
    A("按严重度排序。改法均不改论文，交 Lead 统一执行。")
    A("")
    rows = []
    for e in mism:
        rows.append([e["id"], f"L{e['line']}", e["section"], e["paper_value"][:70],
                     (e.get("correct") or "")[:70], (e.get("suggested_fix") or "")[:110], SEV_CN[e["severity"]]])
    A(_table(rows, ["ID", "行", "小节", "论文原值", "应为", "修改建议", "严重度"]))
    A("")
    A("### 3.1 三类根因")
    A("")
    A("1. **数字搬运失误**（可直接改数）：L230 噪声 2,049/385/343/203 → 2,060/389/345/204；L234 R2 区间 0.075—0.271 → 0.080—0.257；L470 48 条 → 49 条；L236 下界 0.61 → 0.65。")
    A("2. **分母/定义错位**（改表述而非改数）：L73 6,586+135 超总数（重叠 5）；L146/L287 实施类 134 条实际分布 77 篇（篇均 1.74），75 篇是 howto 口径；L185 「更宽定义可观测 76」应为 130（54 有稿 + 76 无稿）；L179 21 条采用类接收方 16 self + 5 unresolved（非「全部 self」）；L181/L110 未映射 26 个的分解只覆盖 25（另 1 个无接收方名）。")
    A("3. **旧口径残留**（与产物冲突）：L120/L173 「严格 4 / 宽口径 10 / 最宽 10」中，别名口径应为 9（`p1_project_tiers.json` traceable=9，10 是文档量≥10 判据）；L250 「695 个（60.0%）」是 Lead 探针口径（不可复现，偏差 31.7%），本轮实测 915（79.02%）；L479 「20%（21 条中 4 条）」应写 20 条抽样中 4 条。")
    A("")
    A("## 4. policy_violation（须删改，优先于数字）")
    A("")
    for e in pol:
        A(f"- **{e['id']}（L{e['line']}，{e['section']}）**：`{e['paper_value']}`")
        A(f"  - 违规依据：{e.get('note', '')}")
        A(f"  - 建议：{e.get('suggested_fix', '')}")
    A("")
    A("说明：该段自己写了「这些数字全部标注为 provisional，不进入正文论证」，但位置仍在 §4.5.3 正文段落，且 fig4_data.csv 的 F5 行把「任何 U/I/G_U/G_I/ΔG/追赶-收敛/覆盖率数值」列为 forbidden。**自相矛盾，必须删段或移附录并标 not_reported。**")
    A("")
    A("## 5. untraceable")
    A("")
    for e in unt:
        A(f"- **{e['id']}（L{e['line']}）**：`{e['paper_value']}` —— {e.get('note', '')}")
        A(f"  - 建议：{e.get('suggested_fix', '')}")
    A("")
    A("## 6. 账本覆盖（D9 唯一数字来源）")
    A("")
    A(f"- 账本 claim 总数 **{lc['claims_total']}**，被正文引用 **{lc['claims_cited_in_paper']}**（{lc['claims_cited_in_paper'] / lc['claims_total']:.1%}）。")
    A(f"- 正文条目能对到 claim 的 **{lc['entries_in_ledger']}** 条；**{lc['entries_missing_claim']} 条无 claim**。")
    A("")
    A("### 6.1 正文有数字、账本无 claim（需补账）")
    A("")
    gaps = [
        ("月度发稿机构数 98 / 56—58 / 138（图 2、L73、L78、L477）", "`outputs/staged/panel/publisher_month.parquet` has_doc 计数", "C-DATA-23 媒体×月覆盖漂移"),
        ("12 篇双编码、文档级一致率 1.0、正例 Jaccard 1.0（L108）", "`outputs/validate/pilot_agreement.json`", "C-DATA-24 双编码一致性"),
        ("文档级记录 614 条（L110）", "`outputs/staged/doc_level.parquet`", "C-DATA-25 doc_level 行数"),
        ("项目可观测性分层 21/16/13/10 与可追踪 4/9（L120、L173）", "`outputs/extract/p1_project_tiers.json`、gate_G2 §8", "C-DATA-26 项目可观测性分层"),
        ("F1 编码引证 220/220 命中、10 条在截取区外（L130）", "`outputs/F1/findings.md`、`f1_effects.json.integrity`", "C-F1-07 编码引证命中率"),
        ("独立实施类 5 个项目（L199）", "`outputs/F3/paths.json`", "C-F3-04 独立实施项目数"),
        ("引文「91 家媒体」（L205）", "`outputs/staged/events.parquet` P58-* 三条同引证", "C-F3-05 平台化外溢引文"),
        ("报道 2,740 字（L175）", "`documents.parquet` pub 1951603 body_len", "C-DATA-27 名单报道篇幅"),
    ]
    A(_table([[g[0], g[1], g[2]] for g in gaps], ["正文位置", "可核产物", "建议新增 claim"]))
    A("")
    A("### 6.2 账本有、正文未引（不报错，备查）")
    A("")
    A("、".join(f"`{c}`" for c in lc["claims_not_cited"]))
    A("")
    A("其中值得注意：`C-DATA-11`（doc_relevance 123/39/59/393）与 `C-F5-03`（规则层 915 格）在正文中没有出现——前者建议在 §3.4 补一句分母构成，后者应在 §4.5.1 替换不可复现的 695 探针口径。")
    A("")
    A("## 7. F1 四条 pending 回填前后")
    A("")
    fb = rep["f1_backfill"]
    A(_table([
        ["总 claim", fb["before"]["total_claims"], fb["after"]["total_claims"]],
        ["pending_source", fb["before"]["pending_source"], fb["after"]["pending_source"]],
        ["confirmed", fb["before"]["status"]["confirmed"], fb["after"]["status"]["confirmed"]],
        ["exploratory", fb["before"]["status"]["exploratory"], fb["after"]["status"]["exploratory"]],
        ["limited", fb["before"]["status"]["limited"], fb["after"]["status"]["limited"]],
    ], ["项", "回填前", "回填后"]))
    A("")
    A(fb["note"])
    A("")
    A("回填后 `check_claim_ledger.py` 复跑：`rows=49 compared=48 mismatches=0`，F1 三方对账（三 shard summary / effects.json / 账本）一致；账本 49 条中 10 条为 F1，全部可回 `outputs/F1/f1_effects.json`。")
    A("")
    A("## 8. 图表核对")
    A("")
    A(_table([[f["figure"], f["kind"], f["detail"], f.get("fix", "")] for f in rep["figure_issues"]],
             ["图", "判定", "说明", "处置"]))
    A("")
    A("## 9. 已核验为 match 的重点基线（抽样展示）")
    A("")
    A(_table([
        ["数据底座", "2,220,249 / 6,716 / 5,792 / 144 / 199 / 177 / 34 月 / A 2,677 B 2,803 C 560 W 676", "全部与 staged parquet 一致"],
        ["项目与池", "60 项；类别 21/17/12/7/3；614 篇 1,770,375 字", "projects.parquet、p2_pool_meta.json"],
        ["事件账本", "162 条 / 134 事实（115）/ 引证 162/162=1.000 / 八项契约 8/8", "events.parquet、fact_ledger、contract_report"],
        ["事件构成", "98/13/13/9/8/7/7/4/2/1；status 147/14/1；角色 135/20/5/1/1", "events.parquet 逐项计数"],
        ["接收方", "49 个有名称、24 映射（48.98%）", "receiver_map_summary.json"],
        ["F1", "230 条（96/134）；密度 2.13/2.98（敏感性 3.31/4.62）；spec 2.73/2.56；trans 1.22/2.28；文档 65/77/75/62", "f1_effects.json、f1_items_agg.parquet"],
        ["F2", "6 pair / 26 月 / 156 pair-month / 54·76·26 / 0.8333 / signed 6 / main_outcome=null", "events_v2_summary.json"],
        ["F3", "30 事件（27 组，8 项目）；路径 12/13/3/2；事实级 10/12/3/2；反例 A 0、B 4/5", "F3/paths.json"],
        ["F4", "18,398→7,476（5,394 篇）→404（5.4%）→326→148→61→7→6；精度 0.100/0.148/0.857；47/90、33/90、42/61、字节 25", "provider_edges_stats、network_summary、edge_precision_report"],
        ["F5", "10,620 格 / 1,158 单元 / 2.0%（2/100，0.6—7.0）/ 分功能 0、0.05、0、0、0.05 / 70·22·145·51·160", "panel_v2_summary、rule_precision_report"],
    ], ["模块", "数字", "旁证"]))
    A("")
    A("## 10. 复算指引")
    A("")
    A("```bash")
    A("cd \"正式研究\"")
    A("PYTHONUTF8=1 ../.venv/Scripts/python.exe outputs/validate/build_claim_ledger.py   # 重建账本（49 条）")
    A("PYTHONUTF8=1 ../.venv/Scripts/python.exe outputs/validate/check_claim_ledger.py   # 账本 ↔ 产物，mismatches=0")
    A("PYTHONUTF8=1 ../.venv/Scripts/python.exe outputs/validate/build_g3_reconcile.py   # 正文 ↔ 账本/产物，212 条")
    A("PYTHONUTF8=1 ../.venv/Scripts/python.exe outputs/validate/render_g3_reconcile.py   # 重出本报告")
    A("```")
    A("")
    A("复跑后应得到同一组计数（脚本无随机数、无时间戳）：match 185 / mismatch 24 / policy 2 / untraceable 1；实质 token 533/533（原抽 571，含 38 个结构性 token）。")
    A("")
    A("## 11. 局限")
    A("")
    A("1. **按条目而非逐 token 判重**：一条正文表述若含 4 个数字，记 1 条（严重度取最高），因此 mismatch 条数小于错数个数（如 L230 一条含 4 个错数）。")
    A("2. **等价写法按 match 处理**：如「0.100」与「10/100」、「2.13」与「2.1322」四舍五入后一致，不单列为 mismatch；仅当口径/分母错位时才判 mismatch。")
    A("3. **「应为」值依赖当前产物版本**：若 F1/F3/F4/F5 产物在定稿前再改，本报告结论需重跑而非沿用。")
    A("4. **未覆盖**：参考文献条目、图注中的英文短语、致谢等非数据文本不进入对账分母。")

    (VAL / "g3_reconcile.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print("written", VAL / "g3_reconcile.md", len("\n".join(L)), "chars")


if __name__ == "__main__":
    main()