# -*- coding: utf-8 -*-
"""产物 1：研究样本三线表（灰度，变量式）→ outputs/paper_v2/研究样本_三线表_灰度.docx

输入：outputs/paper_v2/研究样本表.csv（表头 + 13 行，列：变量 / 取值 / 观测单位 /
规模 / 口径说明）。

版式：A4 纵向；页边距 上下 2.54cm / 左右 3.17cm；真三线表（顶线 1.5pt、表头线
0.75pt、底线 1.5pt，左右与内部竖线/横线全部 nil）；表头底纹 D9D9D9；无彩色；
中文宋体、英文与数字 Times New Roman；表题 10.5pt 加粗居中、表头 10pt、表体
10pt、注 9pt；表格占满版心，长文本列加宽换行；单元格内首行缩进 0、行距固定 14pt。
"""

import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Pt

import md_common as mc

ROOT = Path(__file__).resolve().parents[2]
CSV_PATH = ROOT / "outputs" / "paper_v2" / "研究样本表.csv"
OUT_PATH = ROOT / "outputs" / "paper_v2" / "研究样本_三线表_灰度.docx"

CAPTION_TEXT = "表 1\u3000研究样本的变量结构与各层规模"
NOTE_TEXT = "注\u3000变量取值在数据接入阶段确定，规模为该取值下的入库记录数，口径见同列说明。"
# 变量 / 取值 / 观测单位 / 规模 / 口径说明：长文本列（取值、口径说明）加宽
COL_RATIO = (1.45, 4.55, 1.70, 1.75, 5.20)


def main():
    with CSV_PATH.open(encoding="utf-8", newline="") as fh:
        rows = list(csv.reader(fh))
    header, body = rows[0], [r for r in rows[1:] if any(c.strip() for c in r)]
    assert len(header) == 5, "表头应为 5 列，实际 %d：%r" % (len(header), header)
    assert len(body) == 13, "期望 13 行数据，实际 %d" % len(body)
    for r in body:
        assert len(r) == 5, r

    doc = mc.new_document(tb=2.54, lr=3.17)

    cap = doc.add_paragraph()
    mc.style_paragraph(cap, align=WD_ALIGN_PARAGRAPH.CENTER, space_before=0,
                       space_after=6, keep_with_next=True)
    run = cap.add_run(CAPTION_TEXT)
    mc.set_run_font(run, size=10.5, cn=mc.SONG, en=mc.TNR, bold=True)

    mc.add_three_line_table(
        doc, [header] + body,
        ratios=COL_RATIO,
        width_cm=mc.text_width_cm(2.54, 3.17),
        body_size=10, header_size=10,
        cell_line_spacing=Pt(14),
    )

    note = doc.add_paragraph()
    mc.style_paragraph(note, align=WD_ALIGN_PARAGRAPH.LEFT, space_before=6,
                       space_after=0, line_spacing=1.0)
    run = note.add_run(NOTE_TEXT)
    mc.set_run_font(run, size=9, cn=mc.SONG, en=mc.TNR, bold=False)

    mc.add_page_number_footer(doc)
    mc.save_docx(doc, OUT_PATH)

    print("written:", OUT_PATH)
    print("bytes:", OUT_PATH.stat().st_size)
    colors, fills = mc.iter_color_vals(OUT_PATH)
    print("w:color:", sorted(set(colors)) or "none")
    print("w:shd fill:", sorted(set(fills)) or "none")
    print("borders:", mc.table_border_info(OUT_PATH))
    print("summary:", mc.docx_summary(OUT_PATH))


if __name__ == "__main__":
    main()
