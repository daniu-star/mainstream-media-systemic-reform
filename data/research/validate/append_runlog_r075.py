# -*- coding: utf-8 -*-
"""追加 run_log（当前最大号+1），幂等并回读校验。"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LOG = ROOT / "04_运行日志" / "run_log.md"

text = LOG.read_text(encoding="utf-8")
ids = sorted({int(m.group(1)) for m in re.finditer(r"^R-(\d{3})\b", text, re.M)})
cur_max = ids[-1]
NEW = cur_max + 1
ENTRY_ID = "R-%03d" % NEW
print("current max R-%03d, entries=%d -> new %s" % (cur_max, len(ids), ENTRY_ID))
if NEW < 75:
    raise SystemExit("unexpected max %d" % cur_max)

body = (
    "G3 v3 终版对账 + 8 条缺口 claim 补账 + 图表复核 | "
    "输入：`outputs/paper/论文全文.md`（485 行，正文 14,986 汉字）、`outputs/paper/figures/*`、"
    "`outputs/validate/claim_ledger.csv`、`outputs/F1/f1_effects.json`、`outputs/F3/paths.json`、"
    "`outputs/validate/g3_reconcile.json`（v1） | "
    "产出：`outputs/validate/claim_ledger.csv`（49→57 条）、`g3_reconcile_v3.{json,md}`、"
    "`build_g3_reconcile_v3.py`、`render_g3_reconcile_v3.py`、`build_claim_ledger.py` 与 `check_claim_ledger.py` 补丁 | "
    "结论：①账本 57 条（DATA 18/F1 7/F2 11/F3 5/F4 8/F5 8；confirmed 28/exploratory 11/limited 18，pending_source 0），"
    "自检 56/56 一致；②补 8 条缺口 claim：C-DATA-23 月度覆盖（98→56—58→138）、C-DATA-24 双编码（12 篇/1.0/正例 4）、"
    "C-DATA-25 doc_level 614、C-DATA-26 项目分层（21/16/13/10；严格 4、别名 9）、C-DATA-27 名单 2,740 字、"
    "C-F1-07 引证 220/220、C-F3-04 独立实施 5 项目、C-F3-05「91 家」自述引文（limited）；"
    "③G3 v3：正文 215 条数据表述，match 189 / resolved 26 / mismatch 0 / policy 0 / untraceable 0，"
    "数字 token 616（实质 510）全部有源，problem 0 → 可放行；"
    "④图表 5/5 通过（fig1 十类合计 162、publicity 98；fig2 谷底 2024-06=56；fig3 ±300 与噪声 2060/389/345/204；"
    "fig4 F1 行 230/96-134/162/220-220；F4 可观测性说明 R1 ±300）；"
    "⑤`pytest tests -q` 151 passed / 0 failed；"
    "⑥账本 57 条中 50 条被正文引用、7 条未引用（C-DATA-11、C-F1-04、C-F2-02、C-F2-08、C-F2-09、C-F2-10、C-F2-11），"
    "正文数字缺 claim 的条目 0"
)
line = "%s | 2026-11-24 | validation | task-34 | %s" % (ENTRY_ID, body)

if ENTRY_ID + " |" in text:
    print("entry already present, skip")
else:
    if not text.endswith("\n"):
        text += "\n"
    text += "\n" + line + "\n"
    LOG.write_text(text, encoding="utf-8")

back = LOG.read_text(encoding="utf-8")
assert back.count(ENTRY_ID + " |") == 1, back.count(ENTRY_ID + " |")
ids2 = sorted({int(m.group(1)) for m in re.finditer(r"^R-(\d{3})\b", back, re.M)})
print("verified: %s x1; entries=%d; max=R-%03d" % (ENTRY_ID, len(ids2), ids2[-1]))
blank = [i for i, l in enumerate(back.splitlines(), 1) if l.strip() in (ENTRY_ID, "| | ", "、、、")]
print("blank/placeholder lines:", blank)