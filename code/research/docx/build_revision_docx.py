# -*- coding: utf-8 -*-
"""产物 3：论文全文_v2 修订模式 docx 生成器（v1 → v2 真实修订痕迹）。

用法：
    cd 正式研究
    ../.venv/Scripts/python.exe code/docx/build_revision_docx.py \
        --v1 outputs/paper/论文全文.md \
        --v2 outputs/paper_v2/论文全文_v2.md \
        --out outputs/paper_v2/论文全文_v2_修订.docx

规则：
    · 段落级对齐（difflib 相似度，阈值默认 0.55；title/subtitle 用 0.35）
    · 对齐段落在段内做词级 diff（中文按字、英文与数字按 token）
    · 未对齐的 v1 段落整段删除（w:del + w:delText），未对齐的 v2 段落整段插入（w:ins）
    · author 固定「编辑部」，date 固定 2026-11-24T23:00:00Z，w:id 自 1 递增
    · 删除线由修订本身呈现，不额外加 strike 格式；重复运行字节级稳定
"""

import argparse
import re
import sys
from difflib import SequenceMatcher
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm

import md_common as mc

AUTHOR = "编辑部"
DATE = "2026-11-25T12:00:00Z"
DEFAULT_THR = 0.55
REWRITE_RATIO_LIMIT = 0.30
MAX_CHANGED_SEGMENTS = 6
KIND_THR = {"title": 0.35, "subtitle": 0.35, "caption": 0.45, "note": 0.45}


class IdGen:
    def __init__(self, start=1):
        self.n = start

    def take(self):
        v = self.n
        self.n += 1
        return v


TOKEN_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._%\-]*|[\u4e00-\u9fff]|\S")


def tokenize(text):
    return TOKEN_RE.findall(text)


# ---------------------------------------------------------------- 修订 run 构造


def _run(text, st, bold, deleted):
    r = OxmlElement("w:r")
    rpr = OxmlElement("w:rPr")
    mc._rpr(rpr, st["size"], st["cn"], mc.TNR, bool(bold or st["bold"]))
    r.append(rpr)
    t = OxmlElement("w:delText" if deleted else "w:t")
    t.set(qn("xml:space"), "preserve")
    t.text = text
    r.append(t)
    return r


def _mark(el_name, ids, children):
    el = OxmlElement(el_name)
    el.set(qn("w:id"), str(ids.take()))
    el.set(qn("w:author"), AUTHOR)
    el.set(qn("w:date"), DATE)
    for c in children:
        el.append(c)
    return el


def _emit_equal(p, text, st):
    if text:
        p._p.append(_run(text, st, False, False))


def _emit_del(p, text, st, ids):
    if text:
        p._p.append(_mark("w:del", ids, [_run(text, st, False, True)]))


def _emit_ins(p, text, st, ids):
    if text:
        p._p.append(_mark("w:ins", ids, [_run(text, st, False, False)]))


def _paragraph(doc, kind):
    p = doc.add_paragraph()
    st = mc.apply_block_style(p, kind)
    return p, st


def _mark_para_mark(p, ids, side):
    """在段落标记（w:pPr/w:rPr）上打修订标记。

    整段删除时，若只把段内 run 包进 w:del，Word 接受修订后仍保留该段落的
    段落标记，结果留下一个空行；必须在 w:pPr/w:rPr 内写 w:del，接受后整段消失。
    整段插入同理写 w:ins，保证拒绝全部修订时不留空段。
    """
    ppr = p._p.get_or_add_pPr()
    for old in ppr.findall(qn("w:rPr")):
        ppr.remove(old)
    rpr = OxmlElement("w:rPr")
    rpr.append(_mark("w:ins" if side == "ins" else "w:del", ids, []))
    sect = ppr.find(qn("w:sectPr"))
    if sect is not None:
        ppr.insert(list(ppr).index(sect), rpr)
    else:
        ppr.append(rpr)


def emit_matched(doc, a_text, b_text, b_kind, ids):
    a_tok, b_tok = tokenize(a_text), tokenize(b_text)
    sm = SequenceMatcher(None, a_tok, b_tok, autojunk=False)
    opcodes = sm.get_opcodes()
    # 段内改写比例过高时退化为整段删＋整段增，避免修订稿出现碎片化字词交错
    changed = sum((i2 - i1) + (j2 - j1) for tag, i1, i2, j1, j2 in opcodes
                  if tag != "equal")
    nseg = sum(1 for tag, *_ in opcodes if tag != "equal")
    total = len(a_tok) + len(b_tok)
    if total and (changed / total > REWRITE_RATIO_LIMIT
                  or nseg > MAX_CHANGED_SEGMENTS):
        p, st = _paragraph(doc, b_kind)
        _emit_del(p, a_text, st, ids)
        _emit_ins(p, b_text, st, ids)
        return p
    p, st = _paragraph(doc, b_kind)
    for tag, i1, i2, j1, j2 in opcodes:
        if tag == "equal":
            _emit_equal(p, _join(b_text, j1, j2), st)
        elif tag == "delete":
            _emit_del(p, _join(a_text, i1, i2), st, ids)
        elif tag == "insert":
            _emit_ins(p, _join(b_text, j1, j2), st, ids)
        else:  # replace
            _emit_del(p, _join(a_text, i1, i2), st, ids)
            _emit_ins(p, _join(b_text, j1, j2), st, ids)
    return p


def _join(src, start, end):
    """从 token 列表回到原文片段：按源文本重新切片，保证空格原样保留。"""
    if start == end:
        return ""
    toks = tokenize(src)
    # 用 token 顺序叠加定位（token 之间可能有空格，逐字符搜索）
    pos = 0
    for k in range(start):
        pos = src.index(toks[k], pos) + len(toks[k])
    end_pos = pos
    for k in range(start, end):
        end_pos = src.index(toks[k], end_pos) + len(toks[k])
    return src[pos:end_pos]


def emit_whole(doc, block, ids, side):
    if block["kind"] == "table":
        emit_table_tracked(doc, block["rows"], ids, side)
        return
    p, st = _paragraph(doc, block["kind"])
    for part in [block["text"]]:
        if side == "ins":
            _emit_ins(p, part, st, ids)
        else:
            _emit_del(p, part, st, ids)
    _mark_para_mark(p, ids, side)


def emit_table_tracked(doc, rows, ids, side="ins"):
    """整表插入或整表删除：把每个单元格 run 包进 w:ins / w:del。"""
    table = mc.add_three_line_table(doc, rows, width_cm=mc.text_width_cm(2.54))
    el_name = "w:ins" if side == "ins" else "w:del"
    for row in table.rows:
        if side == "del":
            # 行级修订：接受全部修订时整行（整表）一并消失
            trPr = row._tr.get_or_add_trPr()
            trPr.append(_mark("w:del", ids, []))
        for cell in row.cells:
            for p in cell.paragraphs:
                for run in list(p._p.findall(qn("w:r"))):
                    rpr = run.find(qn("w:rPr"))
                    size, cn = 10.5, mc.SONG
                    if rpr is not None:
                        sz = rpr.find(qn("w:sz"))
                        rf = rpr.find(qn("w:rFonts"))
                        if sz is not None:
                            size = int(sz.get(qn("w:val"))) / 2
                        if rf is not None and rf.get(qn("w:eastAsia")):
                            cn = rf.get(qn("w:eastAsia"))
                    text = "".join(t.text or "" for t in run.findall(qn("w:t")))
                    p._p.remove(run)
                    if text:
                        p._p.append(_mark(
                            el_name, ids,
                            [_run(text, {"size": size, "cn": cn, "bold": False},
                                  False, side == "del")]))
    return table


# ---------------------------------------------------------------- 段落对齐


def _sim(a_blocks, b_blocks, i, j, cache):
    """表格块只允许「完全相同」配对；其余一律视为未对齐（整表删除/整表插入）。"""
    ka, kb = a_blocks[i]["kind"], b_blocks[j]["kind"]
    if "table" in (ka, kb):
        if ka != "table" or kb != "table":
            return 0.0
        return 1.0 if a_blocks[i]["rows"] == b_blocks[j]["rows"] else 0.0
    return _sim_text(a_blocks[i]["text"], b_blocks[j]["text"], cache, i, j)


def _sim_text(a_text, b_text, cache, i, j):
    key = (i, j)
    if key not in cache:
        cache[key] = SequenceMatcher(None, a_text, b_text, autojunk=False).ratio()
    return cache[key]


def align(a_blocks, b_blocks, thr=DEFAULT_THR):
    n, m = len(a_blocks), len(b_blocks)
    cache = {}

    def thr_for(i, j):
        ka, kb = a_blocks[i]["kind"], b_blocks[j]["kind"]
        return max(KIND_THR.get(ka, thr), KIND_THR.get(kb, thr)) if (
            ka == kb and ka in KIND_THR) else thr

    dp = [[0.0] * (m + 1) for _ in range(n + 1)]
    for i in range(n - 1, -1, -1):
        for j in range(m - 1, -1, -1):
            best = max(dp[i + 1][j], dp[i][j + 1])
            s = _sim(a_blocks, b_blocks, i, j, cache)
            if s >= thr_for(i, j):
                best = max(best, dp[i + 1][j + 1] + s)
            dp[i][j] = best

    ops = []
    i = j = 0
    while i < n and j < m:
        s = _sim(a_blocks, b_blocks, i, j, cache)
        if s >= thr_for(i, j) and abs(dp[i][j] - (dp[i + 1][j + 1] + s)) < 1e-9:
            ops.append(("match", i, j))
            i += 1
            j += 1
        elif abs(dp[i][j] - dp[i + 1][j]) < 1e-9:
            ops.append(("del", i, None))
            i += 1
        else:
            ops.append(("ins", None, j))
            j += 1
    while i < n:
        ops.append(("del", i, None))
        i += 1
    while j < m:
        ops.append(("ins", None, j))
        j += 1
    return ops


# ---------------------------------------------------------------- 主流程


def _guard_last_para_mark(doc):
    """文末段落的段落标记不能标 w:del（Word 会判文档损坏），发现即去掉。"""
    body = doc.element.body
    ps = body.findall(qn("w:p"))
    if not ps:
        return
    last = ps[-1]
    ppr = last.find(qn("w:pPr"))
    if ppr is None:
        return
    rpr = ppr.find(qn("w:rPr"))
    if rpr is None:
        return
    for del_el in rpr.findall(qn("w:del")):
        rpr.remove(del_el)


def build(v1_path, v2_path, out_path, thr=DEFAULT_THR):
    a_blocks = mc.parse_markdown(v1_path)
    b_blocks = mc.parse_markdown(v2_path)
    ops = align(a_blocks, b_blocks, thr)

    doc = mc.new_document(tb=2.54)
    ids = IdGen(1)

    for op, i, j in ops:
        if op == "match":
            a, b = a_blocks[i], b_blocks[j]
            if b.get("page_break"):
                mc.page_break(doc)
            if b["kind"] == "table":
                # 两版该表逐行完全相同：原样保留，不加修订痕迹
                mc.add_three_line_table(doc, b["rows"],
                                        width_cm=mc.text_width_cm(2.54))
            else:
                emit_matched(doc, a["text"], b["text"], b["kind"], ids)
        elif op == "del":
            a = a_blocks[i]
            if a["kind"] == "table":
                emit_table_tracked(doc, a["rows"], ids, "del")
            else:
                emit_whole(doc, a, ids, "del")
        else:
            b = b_blocks[j]
            if b.get("page_break"):
                mc.page_break(doc)
            emit_whole(doc, b, ids, "ins")

    mc.add_page_number_footer(doc)
    _guard_last_para_mark(doc)
    mc.save_docx(doc, out_path)
    mc.enable_track_revisions(out_path)
    return ops, len(a_blocks), len(b_blocks), ids.n - 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--v1", required=True)
    ap.add_argument("--v2", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--thr", type=float, default=DEFAULT_THR)
    args = ap.parse_args()

    ops, na, nb, last_id = build(args.v1, args.v2, args.out, args.thr)
    n_match = sum(1 for o in ops if o[0] == "match")
    n_del = sum(1 for o in ops if o[0] == "del")
    n_ins = sum(1 for o in ops if o[0] == "ins")

    print("v1 blocks:", na, "| v2 blocks:", nb)
    print("ops: match %d / del %d / ins %d" % (n_match, n_del, n_ins))
    print("revision ids used:", last_id)
    print("written:", Path(args.out).resolve())
    print("bytes:", Path(args.out).stat().st_size)
    print("summary:", mc.docx_summary(args.out))


if __name__ == "__main__":
    main()
