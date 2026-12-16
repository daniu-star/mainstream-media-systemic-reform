# -*- coding: utf-8 -*-
"""论文 v2 Word 产出的公共模块：Markdown 解析 + 版式/字体/边框工具 + 字节级归一。

被以下脚本复用：
    build_sample_table_docx.py   产物 1（研究样本三线表）
    build_clean_docx.py          产物 2（论文全文_v2 干净版）
    build_revision_docx.py       产物 3（论文全文_v2 修订模式）

约定：字体只用 宋体 / 黑体 / Times New Roman；颜色只用 auto / 000000 / D9D9D9。
"""

import datetime
import os
import re
import shutil
import tempfile
import zipfile
from pathlib import Path

from docx import Document
from docx.enum.table import WD_ALIGN_VERTICAL, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt

# ---------------------------------------------------------------- 基本尺寸

PAGE_W, PAGE_H = Cm(21.0), Cm(29.7)
MARGIN_TB, MARGIN_LR = Cm(2.54), Cm(3.17)

FIXED_DT = datetime.datetime(2026, 11, 24, 23, 0, 0)
ZIP_DT = (2026, 11, 24, 23, 0, 0)

SONG, HEI, TNR = "宋体", "黑体", "Times New Roman"


# ---------------------------------------------------------------- 文档骨架


def new_document(tb=2.54, lr=None):
    """A4 + 页边距 + Normal 样式字体，并固定核心属性（保证字节级可复现）。"""
    doc = Document()
    lr = tb if lr is None else lr

    sec = doc.sections[0]
    sec.page_width, sec.page_height = PAGE_W, PAGE_H
    sec.top_margin = sec.bottom_margin = Cm(tb)
    sec.left_margin = sec.right_margin = Cm(lr)

    normal = doc.styles["Normal"]
    normal.font.name = TNR
    normal.font.size = Pt(12)
    rpr = normal.element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.append(rfonts)
    for attr, val in (("ascii", TNR), ("hAnsi", TNR), ("eastAsia", SONG),
                      ("cs", TNR)):
        rfonts.set(qn("w:" + attr), val)

    cp = doc.core_properties
    cp.author = "编辑部"
    cp.last_modified_by = "编辑部"
    cp.created = FIXED_DT
    cp.modified = FIXED_DT
    cp.revision = 1
    cp.title = ""
    cp.comments = ""
    return doc


def text_width_cm(tb=2.54, lr=None):
    lr = tb if lr is None else lr
    return 21.0 - 2 * lr


def add_page_number_footer(doc):
    """页脚居中页码（PAGE 域）。"""
    footer = doc.sections[0].footer
    p = footer.paragraphs[0] if footer.paragraphs else footer.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    pf = p.paragraph_format
    pf.space_before = Pt(0)
    pf.space_after = Pt(0)

    run = p.add_run()
    set_run_font(run, size=9, cn=SONG, en=TNR)
    fld_begin = OxmlElement("w:fldChar")
    fld_begin.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = " PAGE "
    fld_sep = OxmlElement("w:fldChar")
    fld_sep.set(qn("w:fldCharType"), "separate")
    t = OxmlElement("w:t")
    t.text = "1"
    fld_end = OxmlElement("w:fldChar")
    fld_end.set(qn("w:fldCharType"), "end")
    for el in (fld_begin, instr, fld_sep, t, fld_end):
        run._r.append(el)


def page_break(doc):
    p = doc.add_paragraph()
    style_paragraph(p, space_before=0, space_after=0)
    p.add_run().add_break(WD_BREAK.PAGE)
    return p


# ---------------------------------------------------------------- 字体与段落


def _rpr(run_or_el, size, cn, en, bold):
    if hasattr(run_or_el, "get_or_add_rPr"):
        rpr = run_or_el.get_or_add_rPr()
    else:
        rpr = run_or_el
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.insert(0, rfonts)
    for attr, val in (("ascii", en), ("hAnsi", en), ("eastAsia", cn),
                      ("cs", en)):
        rfonts.set(qn("w:" + attr), val)

    sz = OxmlElement("w:sz")
    sz.set(qn("w:val"), str(int(round(size * 2)))
            )
    old = rpr.find(qn("w:sz"))
    if old is not None:
        rpr.remove(old)
    rpr.append(sz)

    szcs = OxmlElement("w:szCs")
    szcs.set(qn("w:val"), str(int(round(size * 2))))
    old = rpr.find(qn("w:szCs"))
    if old is not None:
        rpr.remove(old)
    rpr.append(szcs)

    old = rpr.find(qn("w:b"))
    if old is not None:
        rpr.remove(old)
    if bold:
        b = OxmlElement("w:b")
        b.set(qn("w:val"), "1")
        rpr.append(b)
    return rpr


def set_run_font(run, size=12.0, cn=SONG, en=TNR, bold=False):
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.name = en
    _rpr(run._r, size, cn, en, bold)
    return run


def _set_ind_chars(p, first_line_chars=None, hanging_chars=None):
    ppr = p._p.get_or_add_pPr()
    ind = ppr.find(qn("w:ind"))
    if ind is None:
        ind = OxmlElement("w:ind")
        ppr.append(ind)
    if first_line_chars is not None:
        ind.set(qn("w:firstLine"), str(int(first_line_chars / 100 * 480)))
        ind.set(qn("w:firstLineChars"), str(int(first_line_chars)))
    if hanging_chars is not None:
        ind.set(qn("w:hanging"), str(int(hanging_chars / 100 * 480)))
        ind.set(qn("w:hangingChars"), str(int(hanging_chars)))


def style_paragraph(p, align=None, line_spacing=None, space_before=0.0,
                    space_after=0.0, first_line_chars=None, hanging_chars=None,
                    keep_with_next=False):
    pf = p.paragraph_format
    pf.space_before = Pt(space_before)
    pf.space_after = Pt(space_after)
    if line_spacing is not None:
        pf.line_spacing = line_spacing
    if align is not None:
        p.alignment = align
    pf.keep_with_next = keep_with_next
    if first_line_chars is not None or hanging_chars is not None:
        _set_ind_chars(p, first_line_chars, hanging_chars)
    return p


# 各类块的版式：标题二号黑体居中、一级四号黑体、二级小四黑体、正文小四宋体 1.5 倍
# 首行缩进 2 字符、表题/图题五号加粗居中、注 9pt、参考文献 10.5pt 悬挂缩进 2 字符
BLOCK_STYLE = {
    "title": dict(cn=HEI, size=22, bold=False, ls=None, first=None, hang=None,
                  align=WD_ALIGN_PARAGRAPH.CENTER, sb=0, sa=6, keep=True),
    "subtitle": dict(cn=HEI, size=16, bold=False, ls=None, first=None, hang=None,
                     align=WD_ALIGN_PARAGRAPH.CENTER, sb=0, sa=12, keep=True),
    "h1": dict(cn=HEI, size=16, bold=True, ls=None, first=None, hang=None,
               align=WD_ALIGN_PARAGRAPH.LEFT, sb=12, sa=6, keep=True),
    "h2": dict(cn=HEI, size=14, bold=True, ls=None, first=None, hang=None,
               align=WD_ALIGN_PARAGRAPH.LEFT, sb=9, sa=3, keep=True),
    "h3": dict(cn=HEI, size=12, bold=False, ls=None, first=None, hang=None,
               align=WD_ALIGN_PARAGRAPH.LEFT, sb=6, sa=3, keep=True),
    "body": dict(cn=SONG, size=10.5, bold=False, ls=1.5, first=200, hang=None,
                 align=WD_ALIGN_PARAGRAPH.JUSTIFY, sb=0, sa=0, keep=False),
    "ref": dict(cn=SONG, size=10.5, bold=False, ls=1.25, first=None, hang=None,
                align=WD_ALIGN_PARAGRAPH.LEFT, sb=0, sa=6, keep=False),
    "caption": dict(cn=SONG, size=10.5, bold=True, ls=None, first=None, hang=None,
                    align=WD_ALIGN_PARAGRAPH.CENTER, sb=6, sa=3, keep=True),
    "note": dict(cn=SONG, size=9, bold=False, ls=1.0, first=None, hang=None,
                 align=WD_ALIGN_PARAGRAPH.LEFT, sb=0, sa=6, keep=False),
}


def apply_block_style(p, kind):
    st = BLOCK_STYLE.get(kind) or BLOCK_STYLE["body"]
    style_paragraph(p, align=st["align"], line_spacing=st["ls"],
                    space_before=st["sb"], space_after=st["sa"],
                    first_line_chars=st["first"], hanging_chars=st["hang"],
                    keep_with_next=st["keep"])
    return st


# ---------------------------------------------------------------- Markdown 解析

_IMG = re.compile(r"^!\[[^\]]*\]\([^)]*\)\s*$")
_CAPTION = re.compile(r"^\*\*(图|表)\s?\d[^[]*$")
_BOLD_ONLY = re.compile(r"^\*\*[^*]+(\*\*)?[^*]*\*\*$")
_NOTE = re.compile(r"^注[0-9]?[：:]")
_REF_SECTIONS = {"参考文献"}


def _strip_inline(s):
    """去掉行内 ** 与反引号，返回纯文本。"""
    s = s.replace("`", "")
    s = re.sub(r"\*\*", "", s)
    return s.strip()


def _rich(s):
    """把行内 **粗体** 解析成 [(text, bold)]。"""
    out, bold = [], False
    for part in re.split(r"\*\*", s.replace("`", "")):
        if part:
            out.append((part, bold))
        bold = not bold
    return out or [(s, False)]


def _table_row(line):
    s = line.strip()
    s = s.strip("|")
    return [c.strip() for c in s.split("|")]


def parse_markdown(path):
    """Markdown → 块列表。块类型：title/subtitle/h1/h2/h3/body/ref/caption/note/table。"""
    raw = Path(path).read_text(encoding="utf-8")
    lines = raw.splitlines()

    blocks = []
    in_ref = False
    seen_title = False
    head_meta = True
    i = 0
    while i < len(lines):
        line = lines[i]
        s = line.strip()
        i += 1
        if not s:
            continue
        if s.startswith(">"):
            continue
        if head_meta and s.startswith("## 摘要"):
            head_meta = False
        if s.startswith("|"):
            rows = []
            while i - 1 < len(lines) and lines[i - 1].strip().startswith("|"):
                cur = _table_row(lines[i - 1])
                if not all(set(c) <= set("-: ") for c in cur):
                    rows.append(cur)
                i += 1
            i -= 1
            if rows:
                blocks.append({"kind": "table", "rows": rows,
                               "text": " / ".join(rows[0]),
                               "rich": [(rows[0][0], True)]})
            continue
        if _IMG.match(s):
            continue
        if s.startswith("#"):
            level = len(s) - len(s.lstrip("#"))
            text = _strip_inline(s[level:].strip())
            if level == 1 and not seen_title:
                seen_title = True
                blocks.append({"kind": "title", "text": text,
                               "rich": _rich(text)})
                continue
            if level == 1:
                in_ref = text in _REF_SECTIONS
            elif text.startswith("附"):
                in_ref = False
            kind = "h1" if level == 1 else ("h2" if level == 2 else "h3")
            if in_ref and level == 2:
                # 参考文献下的「一、二、三」子类保持小一号，避免与一级标题同字号
                kind = "h3"
            if text == "摘要" and level == 2:
                kind = "h1"
            blk = {"kind": kind, "text": text, "rich": _rich(text)}
            if text == "附录":
                blk["page_break"] = True
            blocks.append(blk)
            continue
        if _CAPTION.match(s):
            blocks.append({"kind": "caption", "text": _strip_inline(s),
                           "rich": _rich(s)})
            continue
        if _NOTE.match(s):
            blocks.append({"kind": "note", "text": _strip_inline(s),
                           "rich": _rich(s)})
            continue
        if (seen_title and len(blocks) >= 1 and blocks[-1]["kind"] == "title"
                and _BOLD_ONLY.match(s) and not blocks[-1].get("_sub_seen")):
            blocks[-1]["_sub_seen"] = True
            blocks.append({"kind": "subtitle", "text": _strip_inline(s),
                           "rich": _rich(s)})
            continue
        blocks.append({"kind": "ref" if in_ref else "body",
                       "text": _strip_inline(s), "rich": _rich(s)})
    for b in blocks:
        b.pop("_sub_seen", None)
    return blocks


# ---------------------------------------------------------------- 三线表


TBLPR_ORDER = [
    "w:tblStyle", "w:tblpPr", "w:tblOverlap", "w:bidiVisual",
    "w:tblStyleRowBandSize", "w:tblStyleColBandSize", "w:tblW", "w:jc",
    "w:tblCellSpacing", "w:tblInd", "w:tblBorders", "w:shading",
    "w:tblLayout", "w:tblCellMar", "w:tblLook", "w:tblCaption",
    "w:tblDescription",
]
TCPR_ORDER = [
    "w:tcW", "w:gridSpan", "w:hMerge", "w:vMerge", "w:tcBorders", "w:shd",
    "w:noWrap", "w:tcMar", "w:textDirection", "w:tcFitText", "w:vAlign",
    "w:hideMark",
]


def put_child(parent, el, order):
    """按 OOXML 规定顺序插入子元素（同名旧元素先删，避免重复元素）。"""
    tags = [qn(t) for t in order]
    tag = el.tag
    idx = tags.index(tag) if tag in tags else len(tags)
    for child in list(parent):
        if child.tag == tag:
            parent.remove(child)
    for child in list(parent):
        cidx = tags.index(child.tag) if child.tag in tags else len(tags)
        if cidx > idx:
            child.addprevious(el)
            return el
    parent.append(el)
    return el


def _border(tag, val, sz=None):
    el = OxmlElement(tag)
    el.set(qn("w:val"), val)
    if sz is not None:
        el.set(qn("w:sz"), str(sz))
    if val != "nil":
        el.set(qn("w:space"), "0")
        el.set(qn("w:color"), "auto")
    return el


def style_three_line_table(table, header_fill="D9D9D9"):
    """三线表：顶线 1.5pt、表头线 0.75pt、底线 1.5pt，左右与内部线全部 nil。"""
    tblPr = table._tbl.tblPr

    borders = OxmlElement("w:tblBorders")
    borders.append(_border("w:top", "single", 12))
    borders.append(_border("w:left", "nil"))
    borders.append(_border("w:bottom", "single", 12))
    borders.append(_border("w:right", "nil"))
    borders.append(_border("w:insideH", "nil"))
    borders.append(_border("w:insideV", "nil"))
    put_child(tblPr, borders, TBLPR_ORDER)

    for cell in table.rows[0].cells:
        tcPr = cell._tc.get_or_add_tcPr()
        tcB = OxmlElement("w:tcBorders")
        tcB.append(_border("w:top", "nil"))
        tcB.append(_border("w:left", "nil"))
        tcB.append(_border("w:bottom", "single", 6))
        tcB.append(_border("w:right", "nil"))
        put_child(tcPr, tcB, TCPR_ORDER)

        shd = OxmlElement("w:shd")
        shd.set(qn("w:val"), "clear")
        shd.set(qn("w:color"), "auto")
        shd.set(qn("w:fill"), header_fill)
        put_child(tcPr, shd, TCPR_ORDER)

    layout = OxmlElement("w:tblLayout")
    layout.set(qn("w:type"), "fixed")
    put_child(tblPr, layout, TBLPR_ORDER)

    jc = OxmlElement("w:jc")
    jc.set(qn("w:val"), "center")
    put_child(tblPr, jc, TBLPR_ORDER)

    mar = OxmlElement("w:tblCellMar")
    for side, w in (("left", 113), ("right", 113), ("top", 28), ("bottom", 28)):
        el = OxmlElement("w:%s" % side)
        el.set(qn("w:w"), str(w))
        el.set(qn("w:type"), "dxa")
        mar.append(el)
    put_child(tblPr, mar, TBLPR_ORDER)

    trPr = table.rows[0]._tr.get_or_add_trPr()
    th = OxmlElement("w:tblHeader")
    th.set(qn("w:val"), "true")
    trPr.append(th)


def _col_ratios(rows):
    """按各列最大字符数定列宽比例（中文按 2 计），限制在 0.8—6 之间。"""
    ncol = max(len(r) for r in rows)
    lens = []
    for j in range(ncol):
        m = 0
        for r in rows:
            if j < len(r):
                t = r[j]
                w = sum(2 if ord(ch) > 127 else 1 for ch in t)
                m = max(m, w)
        lens.append(max(0.8, min(6.0, m ** 0.75)))
    return lens


def add_three_line_table(doc, rows, ratios=None, width_cm=14.66,
                         body_size=10.5, header_bold=True, header_size=None,
                         cell_line_spacing=1.0):
    table = doc.add_table(rows=len(rows), cols=max(len(r) for r in rows))
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False

    style_three_line_table(table)

    ratios = ratios or _col_ratios(rows)
    s = sum(ratios)
    widths = [Cm(width_cm * r / s) for r in ratios]
    grid = table._tbl.find(qn("w:tblGrid"))
    if grid is not None:
        for gcol, w in zip(grid.findall(qn("w:gridCol")), widths):
            gcol.set(qn("w:w"), str(int(w.twips)))

    for i, row in enumerate(rows):
        size = header_size if (i == 0 and header_size) else body_size
        for j, text in enumerate(row):
            cell = table.rows[i].cells[j]
            cell.width = widths[j]
            cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
            p = cell.paragraphs[0]
            style_paragraph(p, align=WD_ALIGN_PARAGRAPH.LEFT,
                            line_spacing=cell_line_spacing, space_before=0,
                            space_after=0)
            run = p.add_run(text)
            set_run_font(run, size=size, cn=SONG, en=TNR,
                         bold=bool(header_bold and i == 0))
    return table


# ---------------------------------------------------------------- 写字工具


def add_rich_paragraph(doc, block):
    p = doc.add_paragraph()
    st = apply_block_style(p, block["kind"])
    for text, bold in block["rich"]:
        run = p.add_run(text)
        set_run_font(run, size=st["size"], cn=st["cn"], en=TNR,
                     bold=st["bold"] or bold)
    return p


def render_blocks(doc, blocks):
    """把块列表渲染进 doc（干净版与修订版共用的非修订部分）。"""
    for b in blocks:
        if b.get("page_break"):
            page_break(doc)
        if b["kind"] == "table":
            add_three_line_table(doc, b["rows"],
                                 width_cm=text_width_cm(2.54))
            continue
        if b["kind"] == "title":
            p = doc.add_paragraph()
            st = apply_block_style(p, "title")
            run = p.add_run(b["text"])
            set_run_font(run, size=st["size"], cn=st["cn"], en=TNR,
                         bold=st["bold"])
            continue
        add_rich_paragraph(doc, b)


# ---------------------------------------------------------------- 检查工具


def iter_color_vals(docx_path):
    with zipfile.ZipFile(docx_path) as z:
        xml = z.read("word/document.xml").decode("utf-8")
    colors = re.findall(r'<w:color w:val="([^"]+)"', xml)
    fills = re.findall(r'<w:shd[^>]*w:fill="([^"]+)"', xml)
    return colors, fills


def docx_summary(docx_path):
    d = Document(docx_path)
    return {
        "paragraphs": len(d.paragraphs),
        "tables": len(d.tables),
        "sections": len(d.sections),
    }


def table_border_info(docx_path):
    with zipfile.ZipFile(docx_path) as z:
        xml = z.read("word/document.xml").decode("utf-8")
    out = []
    for m in re.findall(r"<w:tblBorders>(.*?)</w:tblBorders>", xml, re.S):
        info = dict(re.findall(r'<w:(top|left|bottom|right|insideH|insideV) '
                               r'w:val="([^"]+)"', m))
        out.append(info)
    return out


# ---------------------------------------------------------------- 字节级归一


def normalize_zip(path, stamp=ZIP_DT):
    path = Path(path)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with zipfile.ZipFile(path) as zin:
        data = [(i.filename, zin.read(i.filename)) for i in zin.infolist()]
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zout:
        for name, payload in data:
            zi = zipfile.ZipInfo(name, date_time=stamp)
            zi.compress_type = zipfile.ZIP_DEFLATED
            zi.external_attr = 0o600 << 16
            zout.writestr(zi, payload)
    os.replace(tmp, path)
    return path


SETTINGS_ORDER_HINT = "w:trackRevisions"


def enable_track_revisions(path):
    """在 word/settings.xml 的 <w:settings> 下补 <w:trackRevisions/>，再归一化 zip。"""
    path = Path(path)
    with zipfile.ZipFile(path) as zin:
        parts = [(i.filename, zin.read(i.filename)) for i in zin.infolist()]
    out = []
    for name, payload in parts:
        if name == "word/settings.xml":
            xml = payload.decode("utf-8")
            if "<w:trackRevisions" not in xml:
                # 插到 w:defaultTabStop 之前（CT_Settings 中 trackRevisions 先于 defaultTabStop）
                anchor = "<w:defaultTabStop"
                if anchor in xml:
                    xml = xml.replace(anchor, "<w:trackRevisions/>" + anchor, 1)
                else:
                    xml = xml.replace("</w:settings>",
                                      "<w:trackRevisions/></w:settings>", 1)
            payload = xml.encode("utf-8")
        out.append((name, payload))
    tmp = path.with_suffix(path.suffix + ".tmp")
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zout:
        for name, payload in out:
            zi = zipfile.ZipInfo(name, date_time=ZIP_DT)
            zi.compress_type = zipfile.ZIP_DEFLATED
            zi.external_attr = 0o600 << 16
            zout.writestr(zi, payload)
    os.replace(tmp, path)
    return path


def save_docx(doc, path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmpdir = Path(tempfile.mkdtemp())
    tmp = tmpdir / "t.docx"
    doc.save(str(tmp))
    shutil.copyfile(tmp, path)
    normalize_zip(path)
    shutil.rmtree(tmpdir, ignore_errors=True)
    return path
