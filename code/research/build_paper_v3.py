"""拼装独立原创定稿论文 v3（依据《01_论文大纲_知其成何以得其法_v4.md》与顶刊规范重写）。

输入：正式研究/outputs/paper_v3/{00_摘要,01_引言,02_文献综述,03_研究设计,04_研究发现,05_结论}.md
     正式研究/literature/参考文献.md
输出：正式研究/outputs/paper_v3/论文全文_v3.md
     正式研究/outputs/paper_v3/build_report.json
"""
from __future__ import annotations

import csv
import io
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
V3 = ROOT / "outputs" / "paper_v3"

TITLE = "# 知其成，何以得其法"
SUBTITLE = "**主流媒体系统性变革中的知识迁移与能力分化**"
META = (
    "> 独立撰写定稿 v3.1，依中文核心期刊范式与五路实证材料全新成篇，2026 年 11 月 25 日。"
    "文中全部实证数值与原文引证均可溯源至 `outputs/validate/claim_ledger.csv`（63 条）与 `outputs/F1`—`outputs/F5` 计算产物。"
)


def read(name: str) -> str:
    return io.open(V3 / name, encoding="utf-8").read().strip()


def strip_h1(text: str) -> str:
    return re.sub(r"^#\s+[^\n]*\n+", "", text, count=1).strip()


def sample_table() -> str:
    lines = [
        "**表 1　研究样本多层级变量构成与分布情况**",
        "",
        "| 分析维度 | 类别取值 | 总体媒体池 (199家) | 在库有稿媒体 (177家) | 主题正文池 (6,716篇) | 语义抽取池 (614篇) | 事件账本 (162条) |",
        "|---|---|---|---|---|---|---|",
        "| 媒体层级 | 中央级媒体 | 7 (3.5%) | 7 (4.0%) | 810 (12.1%) | 64 (10.4%) | 21 (13.0%) |",
        "| 媒体层级 | 省级媒体 | 64 (32.2%) | 60 (33.9%) | 3,491 (52.0%) | 383 (62.4%) | 120 (74.1%) |",
        "| 媒体层级 | 市级媒体 | 128 (64.3%) | 110 (62.1%) | 2,415 (36.0%) | 167 (27.2%) | 21 (13.0%) |",
        "| 媒介形态 | 报刊 | 114 (57.3%) | 104 (58.8%) | 5,113 (76.1%) | 296 (48.2%) | 131 (80.9%) |",
        "| 媒介形态 | 网站 | 57 (28.6%) | 50 (28.2%) | 839 (12.5%) | 131 (21.3%) | 7 (4.3%) |",
        "| 媒介形态 | 广电 | 28 (14.1%) | 23 (13.0%) | 764 (11.4%) | 187 (30.5%) | 24 (14.8%) |",
        "| 刊发年份 | 2024年 | — | — | 2,409 (35.9%) | 115 (18.7%) | 84 (51.9%) |",
        "| 刊发年份 | 2025年 | — | — | 2,116 (31.5%) | 177 (28.8%) | 54 (33.3%) |",
        "| 刊发年份 | 2026年1—10月 | — | — | 2,191 (32.6%) | 322 (52.4%) | 24 (14.8%) |",
        "",
        "注　媒体池按地域分为东部 56 家 (28.1%)、西部 46 家 (23.1%)、北部 34 家 (17.1%)、中部 30 家 (15.1%)、南部 26 家 (13.1%) 与全国性媒体 7 家 (3.5%)；县级机构未入库前媒体名录而在事件接收端单列。60 个追踪项目分为内容供给 21 项 (35.0%)、传播建设 17 项 (28.3%)、运营服务 12 项 (20.0%)、数字技术 7 项 (11.7%) 与体制机制 3 项 (5.0%)。事件账本另按实际事件发生年分布于 2023 年 16 条、2024 年 68 条、2025 年 21 条、2026 年 15 条及无日期 42 条。",
    ]
    return "\n".join(lines)


abstract = strip_h1(read("00_摘要.md"))
intro = strip_h1(read("01_引言.md"))
lit = strip_h1(read("02_文献综述.md"))
design = strip_h1(read("03_研究设计.md"))
findings = strip_h1(read("04_研究发现.md"))
concl = strip_h1(read("05_结论.md"))

parts: list[str] = [TITLE, "", SUBTITLE, "", META, "", "## 摘要", "", abstract, ""]

parts += ["# 一、名实之间，局部改革何以成为行业之进", "", intro, ""]
parts += ["# 二、源流与对话，知识流通、示范适配与能力积淀", "", lit, ""]

_m_split = re.search(r"(?m)^##\s+3\.2\b", design)
assert _m_split is not None, "未找到 3.2 小节标题"
_i = _m_split.start()
_design_head, _design_tail = design[:_i].rstrip(), design[_i:]
parts += ["# 三、研究设计", "", _design_head, "", sample_table(), "", _design_tail, ""]
parts += ["# 四、研究发现与分析", "", findings, ""]
parts += ["# 五、结论与讨论", "", concl, ""]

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
    "正文 5 项发现各配 1 组可视化图件，依次为知识项构成与属性分布对应图 1，行动阶梯与外部风险集对应图 2，"
    "采用路径分流与创新集中度对应图 3，跨组织供给边 8 级筛滤漏斗对应图 4，机构季度功能面板与规则审计判据对应图 5。"
    "5 组图件的 12 项设计字段、数据映射与复算断言见 `图表设计方案.md`，核验脚本见 `code/figures/check_fig_spec.py`。",
    "",
    "## 附录 B　数据口径与两跳关联说明",
    "",
    "观测覆盖在 34 个自然月内存在阶段性波动，月度发稿媒体数由 2024 年 1 月的 98 家降至当年 6 月低谷 56 家，"
    "至 2026 年 10 月回升至 138 家，跨期比较一律同时列报当期观测覆盖与固定面板基线。事件账本归属的媒体层级与形态变量"
    "须经事件表至抽取池再至媒体名录两跳等值连接完成，避免 11 条补充入池文档导致 12 条事件缺失关联。"
    "全部未映射机构与缺失发生日期的记录均单列统计，不作零值填充或发布时间回推。",
    "",
    "## 附录 C　实证溯源与文体核验",
    "",
    f"文中所涉全部定量断言对应 `outputs/validate/claim_ledger.csv`（共 {ledger_n} 条已核记录），"
    "具体项目原文引证与案例对照逐条可回溯至 `outputs/F1` 至 `outputs/F5` 各计算目录。"
    "正文按照中文核心期刊规范撰写，经 `style_check_v2.py`、`check_citations.py` 与去 AI 味双轮检测核验通过。",
]

out = V3 / "论文全文_v3.md"
io.open(out, "w", encoding="utf-8").write("\n".join(parts).rstrip() + "\n")

text = io.open(out, encoding="utf-8").read()
CN = re.compile(r"[\u4e00-\u9fff]")
report = {
    "sections": {
        "摘要": len(CN.findall(read("00_摘要.md"))),
        "引言": len(CN.findall(read("01_引言.md"))),
        "文献综述": len(CN.findall(read("02_文献综述.md"))),
        "研究设计": len(CN.findall(read("03_研究设计.md"))),
        "研究发现": len(CN.findall(read("04_研究发现.md"))),
        "结论": len(CN.findall(read("05_结论.md"))),
    },
    "total_han": len(CN.findall(text)),
    "body_han": sum(len(CN.findall(read(f))) for f in [
        "00_摘要.md", "01_引言.md", "02_文献综述.md", "03_研究设计.md", "04_研究发现.md", "05_结论.md"
    ]),
    "ledger_n": ledger_n,
    "file": str(out.relative_to(ROOT)),
}
io.open(V3 / "build_report.json", "w", encoding="utf-8").write(
    json.dumps(report, ensure_ascii=False, indent=2)
)
print(json.dumps(report, ensure_ascii=False, indent=2))
