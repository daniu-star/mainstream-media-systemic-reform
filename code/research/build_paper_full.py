"""拼装论文全文：sections + 内嵌图 + 参考文献 + 附录。

用法：PYTHONUTF8=1 ./.venv/Scripts/python.exe 正式研究/code/build_paper_full.py
输出：正式研究/outputs/paper/论文全文.md
"""
from __future__ import annotations

import csv
import io
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]          # 正式研究/
PAPER = ROOT / "outputs" / "paper"
FIG = "figures"

TITLE = "# 知其成，何以得其法？——主流媒体系统性变革中的知识迁移与能力分化"
META = (
    "> 工作稿 v1（分层证据标注版）｜2026-11-24｜"
    "五项发现按证据等级标注：F1 探索性、F2 描述性、F3 探索性、F4 受限、F5 可行性。\n"
    "> 文中所有数字均可在 `outputs/validate/claim_ledger.csv` 与各发现目录下复算脚本中追溯；"
    "正文不出现未经账本确认的显著性、效应量与引语。\n"
)


def read(name: str) -> str:
    return io.open(PAPER / name, encoding="utf-8").read().strip()


def strip_h1(text: str) -> str:
    return re.sub(r"^#\s+[^\n]*\n+", "", text, count=1).strip()


def demote(text: str) -> str:
    """把首行 '# 发现X' 降为 '## 发现X'。"""
    return re.sub(r"^#\s+(发现)", r"## \1", text, count=1)


def insert_figure(text: str, anchor: str, image: str, caption: str, note: str) -> str:
    """在包含 anchor 的段落之后插入图块（图 + 图题 + 注）。"""
    lines = text.split("\n")
    for i, line in enumerate(lines):
        if anchor in line and not line.startswith("!["):
            block = [
                "",
                f"![{caption}]({FIG}/{image})",
                "",
                f"**{caption}**　",
                f"注：{note}",
            ]
            lines[i + 1 : i + 1] = block
            return "\n".join(lines)
    raise SystemExit(f"anchor not found: {anchor}")


# ---------- 正文 ----------
abstract = strip_h1(read("00_摘要.md"))
abstract = re.sub(r"^\*\*关键词\*\*", "**关键词**", abstract)
body = [TITLE, "", META, "", "## 摘要", "", abstract, ""]

body.append(read("01_引言.md"))
body.append("")
body.append(read("02_文献综述.md"))
body.append("")

design = read("03_研究设计.md")
design = insert_figure(
    design,
    "（月度覆盖变化见图 2）",
    "fig2_coverage_drift.png",
    "图 2　月度发稿机构数与覆盖漂移（2024-01—2026-10）",
    "纵轴为当月有发稿的机构数，虚线为媒体池内机构总数（177 家）；数据见 `figures/fig2_data.csv`。"
    "2024 年 4—8 月为覆盖低谷（56—58 家），此后逐步回升至 138 家。",
)
body.append(design)
body.append("")

body.append("# 四、研究发现")
body.append("")
f1 = demote(read("04a_发现一.md"))
body.append(f1)
body.append("")

f2 = demote(strip_h1(read("04b_发现二.md")))
f2 = insert_figure(
    f2,
    "（事件类型构成见图 1）",
    "fig1_event_composition.png",
    "图 1　事件类型构成（n = 162）",
    "按事件类型计数，publicity（宣示）98 条占 60.5%；数据见 `figures/fig1_data.csv`。",
)
body.append(f2)
body.append("")

body.append(demote(read("04c_发现三.md")))
body.append("")

f45 = demote(read("04d_发现四与五.md"))
f45 = insert_figure(
    f45,
    "（筛选漏斗见图 3）",
    "fig3_f4_funnel.png",
    "图 3　从候选文档到可核验供给边的筛选漏斗",
    "各阶段数值见 `figures/fig3_data.csv`；18,398 篇为「供方别名 ∧ 部署/签约动词同篇」的候选，"
    "不含精度含义；最终可核验边 6 条。",
)
f45 = insert_figure(
    f45,
    "（证据层级分布见图 4）",
    "fig4_evidence_tiers.png",
    "图 4　五项发现的证据等级与可报告范围",
    "exploratory／descriptive／limited／feasibility_only 四级；"
    "各级可报告量与禁止报告的量为冻结计划 v3 的一部分，见 `figures/fig4_data.csv`。",
)
body.append(f45)
body.append("")

body.append(read("05_结论.md"))
body.append("")

# ---------- 参考文献 ----------
refs = read("../literature/参考文献.md") if False else io.open(
    ROOT / "literature" / "参考文献.md", encoding="utf-8"
).read().strip()
refs = strip_h1(refs)
body.append("# 参考文献")
body.append("")
body.append(refs)
body.append("")

# ---------- 附录 ----------
body.append("# 附录")
body.append("")
body.append("## 附录 A　图表清单")
body.append("")
body.append("| 编号 | 文件 | 数据 | 说明 |")
body.append("|---|---|---|---|")
body.append("| 图 1 | `figures/fig1_event_composition.pdf/.png` | `fig1_data.csv` | 事件类型构成（n=162） |")
body.append("| 图 2 | `figures/fig2_coverage_drift.pdf/.png` | `fig2_data.csv` | 月度覆盖漂移 |")
body.append("| 图 3 | `figures/fig3_f4_funnel.pdf/.png` | `fig3_data.csv` | 供给边筛选漏斗 |")
body.append("| 图 4 | `figures/fig4_evidence_tiers.pdf/.png` | `fig4_data.csv` | 证据等级与可报告范围 |")
body.append("")
body.append("绘图代码：`code/figures/make_figs.py`（matplotlib，300 dpi，中文字体宋体、西文与数字 Times New Roman）。")
body.append("")
_ledger_n = sum(1 for _ in csv.DictReader(io.open(ROOT / "outputs/validate/claim_ledger.csv", encoding="utf-8")))
body.append("## 附录 B　复现与证据包")
body.append("")
body.append("- 数据底座：`outputs/staged/{documents,filtered,index_stage,projects,aliases,retrieval_log,retrieval_log_v2,near_dup_clusters}.parquet`")
body.append("- 时间模块：`outputs/staged/panel/*.parquet`（10 表，`panel_manifest.json` 逐表 sha256）")
body.append("- 抽取产物：`outputs/extract/events_shard{1..6}.jsonl`、`doc_level_shard{1..6}.jsonl`、`summary_shard{1..6}.json`、`EXTRACTION_SPEC_v1.2.md`")
body.append("- 账本：`outputs/staged/{events,doc_level,fact_ledger,receiver_org_map}.parquet`；`outputs/validate/contract_report.{md,json}`")
body.append("- 数字来源：`outputs/validate/claim_ledger.csv`（%d 条 claim，18 列，逐条附 table/figure/evidence id）" % _ledger_n)
body.append("- 冻结计划：`config/analysis_plan.yaml`（v3，sha256 `7d0b2926…`）与 `config/frozen/analysis_plan_v3.sha256`")
body.append("- 门禁记录：`04_运行日志/gate_G0.md`、`gate_G1.md`、`gate_G2.md`")
body.append("- 运行日志：`04_运行日志/run_log.md`（自 R-001 起连续编号，最新条目见文件末尾）")
body.append("")
body.append("## 附录 C　限制与未决问题")
body.append("")
body.append("1. **观测覆盖**：月度活跃机构从 98 家降到 56—58 家再升到 138 家，任何跨期比较都附当期覆盖与固定面板版本，趋势不作一般化解读。")
body.append("2. **别名与接收方**：项目名别名在原始集合上的主体精确率为 0.44，附加「申报单位核心名同篇共现」后为 0.909；接收方映射成功率为 48.98%，未映射者一律单列，不填零。")
body.append("3. **语义抽取**：双编码一致率 1.0 的计算中 8/12 为双方均判「无事件」，正例基数小，该数值不能当作语义准确率；事件类型错误率在审计中为 20%（20 条抽样中 4 条），另按 v1.2 规范修正 21 行，未重判全部记录。")
body.append("4. **F4/F5**：供给边判定三套规则的精确率分别为 0.100、0.148、0.857，可核验边仅 6 条；能力面板规则层精确率 2.0%。二者均按降级规则撤回实质数字，只保留观测下界与可行性判断。")
body.append("5. **未检验的命题**：技术覆盖差距与创新能力差距的联合判据（「追赶的悖论」）在本轮不可检验，需更精细的功能级编码才能重做。")
body.append("")
body.append("## 附录 D　写作与核查说明")
body.append("")
body.append("本稿为工作稿，语言层尚未经过去 AI 化改写与逐句对账（G3）。交付前仍需完成：①与 `claim_ledger.csv` 的逐条数值核对；②与图表数据的逐一比对；③语言层检测报告与改写；④参考文献「待核」条目的最终复核或降级处理。")
body.append("")

out = PAPER / "论文全文.md"
io.open(out, "w", encoding="utf-8").write("\n".join(body).rstrip() + "\n")
text = io.open(out, encoding="utf-8").read()
cn = len(re.findall(r"[\u4e00-\u9fff]", text))
print(f"written {out}  lines={text.count(chr(10))}  汉字={cn}")