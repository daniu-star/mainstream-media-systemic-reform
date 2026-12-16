"""拼装论文 v2（语言与结构重排版）。

输入：正式研究/outputs/paper_v2/{00_摘要,01_引言,02_文献综述,03_研究设计,04_研究发现,05_结论}.md
     正式研究/outputs/paper_v2/研究样本表.csv
     正式研究/literature/参考文献.md
输出：正式研究/outputs/paper_v2/论文全文_v2.md
     正式研究/outputs/paper_v2/build_report.json（风格自检）

用法：PYTHONUTF8=1 ./.venv/Scripts/python.exe 正式研究/code/build_paper_v2.py
"""
from __future__ import annotations

import csv
import io
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]          # 正式研究/
V2 = ROOT / "outputs" / "paper_v2"

TITLE = "# 知其成，何以得其法"
SUBTITLE = "**主流媒体系统性变革中的知识迁移与能力分化**"
META = (
    "> 工作稿 v3，语言层重写，2026 年 11 月 25 日。五项发现依次对应改革成果与生产知识的非对称流动、"
    "行业认可与实践可迁移性的分离、能力再生产的分化、组织间供给关系的稀薄以及技术覆盖与创新能力的逆向演化。"
    "文中数字与 `outputs/validate/claim_ledger.csv` 一一对应，可在 `outputs/paper/` 下各发现目录复算。"
)


def read(name: str) -> str:
    return io.open(V2 / name, encoding="utf-8").read().strip()


def strip_h1(text: str) -> str:
    return re.sub(r"^#\s+[^\n]*\n+", "", text, count=1).strip()


def sample_table() -> str:
    rows = list(csv.DictReader(io.open(V2 / "研究样本表.csv", encoding="utf-8-sig")))
    head = list(rows[0].keys())
    out = ["**表 1　研究样本的变量结构与各层规模**", ""]
    out.append("| " + " | ".join(head) + " |")
    out.append("|" + "|".join(["---"] * len(head)) + "|")
    for r in rows:
        out.append("| " + " | ".join(str(r.get(k, "")).replace("\n", " ") for k in head) + " |")
    out.append("")
    out.append("注　变量取值在数据接入阶段确定，规模为该取值下的入库记录数，口径见同列说明。三线表版见 `研究样本_三线表_灰度.docx`。")
    return "\n".join(out)


abstract = strip_h1(read("00_摘要.md"))
intro = strip_h1(read("01_引言.md"))
lit = strip_h1(read("02_文献综述.md"))
design = strip_h1(read("03_研究设计.md"))
findings = strip_h1(read("04_研究发现.md"))
concl = strip_h1(read("05_结论.md"))

parts: list[str] = [TITLE, "", SUBTITLE, "", META, "", "## 摘要", "", abstract, ""]

parts += ["# 一、名实之问　成功案例何以难成行业之法", "", intro, ""]
parts += ["# 二、源流之辨　知识流通、示范适配与能力积淀", "", lit, ""]
# 表 1 紧随 §3.1 首次引用处，正文续接 §3.2
_m_split = re.search(r"(?m)^##\s+3\.2\b", design)
assert _m_split is not None, "未找到 3.2 小节标题"
_i = _m_split.start()
_design_head, _design_tail = design[:_i].rstrip(), design[_i:]
parts += ["# 三、测度之道　多维语料与分层求证的路径", "", _design_head, "", sample_table(), "", _design_tail, ""]
parts += ["# 四、可见之界　主流媒体变革中的五重实证图景", "", findings, ""]
parts += ["# 五、返本之思　从叙事可见走向能力再生产", "", concl, ""]

refs = strip_h1(io.open(ROOT / "literature" / "参考文献.md", encoding="utf-8").read())
parts += ["# 参考文献", "", refs, ""]

ledger_n = sum(
    1 for _ in csv.DictReader(io.open(ROOT / "outputs/validate/claim_ledger.csv", encoding="utf-8"))
)
parts += [
    "# 附录",
    "",
    "## 附录 A　图表设计方案索引",
    "",
    "正文五项发现各配一张可视化图件，依次为知识项构成与分层对应图 1，事件构成与项目可观测性对应图 2，"
    "采用路径与接收方分布对应图 3，供给边筛选漏斗与规则精度对应图 4，机构面板覆盖与能力模块规则精度边界对应图 5。"
    "五组设计的完整字段、数据映射与复算口径见 `图表设计方案.md`，核验脚本见 `code/figures/check_fig_spec.py`。"
    "本轮不出成图，v1 已绘制的四张候选图保留在 `outputs/paper/figures/`，供设计参照。",
    "",
    "## 附录 B　复现与证据包",
    "",
    "- 数据底座　`outputs/staged/{documents,filtered,index_stage,projects,aliases,retrieval_log,retrieval_log_v2,near_dup_clusters}.parquet`",
    "- 时间模块　`outputs/staged/panel/*.parquet` 十张表，`panel_manifest.json` 逐表记录 sha256",
    "- 抽取产物　`outputs/extract/events_shard{1..6}.jsonl`、`doc_level_shard{1..6}.jsonl`、`summary_shard{1..6}.json`、`EXTRACTION_SPEC_v1.2.md`",
    "- 账本　`outputs/staged/{events,doc_level,fact_ledger,receiver_org_map}.parquet`，契约报告见 `outputs/validate/contract_report.md`",
    "- 数字来源　`outputs/validate/claim_ledger.csv`，%d 条 claim，18 列，逐条附 table、figure 与 evidence id" % ledger_n,
    "- 冻结计划　`config/analysis_plan.yaml` 第三版，sha256 前缀 `7d0b29269ac1712a`，校验文件见 `config/frozen/`",
    "- 门禁记录　`04_运行日志/gate_G0.md` 至 `gate_G5.md`",
    "- 运行日志　`04_运行日志/run_log.md`，自 R-001 起连续编号",
    "",
    "## 附录 C　方法边界与数据口径",
    "",
    "观测覆盖在各月之间波动，月度活跃机构从 98 家降至 56 家再回升至 138 家，跨期比较一律同时列报当期覆盖与固定面板口径。"
    "项目名别名在原始集合上的主体精确率为 0.44，附加申报单位核心名同篇共现的条件后升至 0.909。接收方映射成功率 48.98%，"
    "未映射者单列统计。语义抽取的双编码一致率 1.0 中，十二篇里有八篇属双方均判无事件，正例基数较小，"
    "该数值仅反映边界清晰文档的一致性。二十条抽样的类型错误率为 20%，另按 v1.2 规范修正二十一行。"
    "供给边三套规则的精确率分别为 0.100、0.148 与 0.857，可核验边六条。能力面板规则层精确率 2.0%，"
    "两项均按可信度阈值退回观测下界与可行性判断。技术覆盖差距与创新能力差距的联合判据受既有公开文本精度制约而暂保留为待检边界。"
    "参考文献中张志安与丁超逸二〇二五年《新闻界》第一期一条，题名与页码暂缺，留待原刊核补。",
    "",
    "## 附录 D　语言与格式核查",
    "",
    "本稿按中文核心期刊惯例重排，全篇避免防御性叙事、断裂式序数、自我限定性话语与装饰性辞藻，标点以句号与逗号为主，"
    "括号仅用于随文文献引证，冒号与破折号已逐处清除。修订模式说明版见 `论文全文_v2_修订.docx`，"
    "干净版见 `论文全文_v2.docx`。",
    "",
]

out = V2 / "论文全文_v2.md"
io.open(out, "w", encoding="utf-8").write("\n".join(parts).rstrip() + "\n")

# ---------- 风格自检 ----------
text = io.open(out, encoding="utf-8").read()


def sec(name: str) -> str:
    return read(name)


CN = re.compile(r"[\u4e00-\u9fff]")
punct = {
    "括号": len(re.findall(r"[（）()]", text)),
    "破折号": len(re.findall(r"——", text)),
    "冒号": len(re.findall(r"：", text)),
    "分号": len(re.findall(r"；", text)),
}
ordinal = re.findall(r"第[一二三四五六七八九十]+[、，]|首先|其次|再者|最后，", text)
defensive = re.findall(r"不是[^。]{0,20}而是|不是[^。]{0,20}，不是", text)
selflimit = re.findall(r"有待研究|有待进一步|尚需|不能直接|不能拿来|难以一概而论|本文不试图", text)
passive = re.findall(r"被[^。]{0,12}(所)?[一-龥]{2}", text)

report = {
    "sections": {
        "摘要": len(CN.findall(sec("00_摘要.md"))),
        "引言": len(CN.findall(sec("01_引言.md"))),
        "文献综述": len(CN.findall(sec("02_文献综述.md"))),
        "研究设计": len(CN.findall(sec("03_研究设计.md"))),
        "研究发现": len(CN.findall(sec("04_研究发现.md"))),
        "结论": len(CN.findall(sec("05_结论.md"))),
    },
    "total_han": len(CN.findall(text)),
    "punct": punct,
    "ordinal_hits": ordinal,
    "defensive_hits": defensive,
    "self_limit_hits": selflimit,
    "passive_samples": passive[:20],
    "passive_count": len(passive),
    "ledger_n": ledger_n,
    "file": str(out.relative_to(ROOT)),
}
io.open(V2 / "build_report.json", "w", encoding="utf-8").write(
    json.dumps(report, ensure_ascii=False, indent=2)
)
print(json.dumps(report, ensure_ascii=False, indent=2))
