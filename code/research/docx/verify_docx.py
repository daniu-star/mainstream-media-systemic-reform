# -*- coding: utf-8 -*-
"""三份 Word 产物自检 + 写出 outputs/paper_v2/docx_report.json（字段名英文）。

用法：
    cd 正式研究
    ../.venv/Scripts/python.exe code/docx/verify_docx.py
"""

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from docx import Document
from docx.oxml.ns import qn
from lxml import etree

import md_common as mc

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "outputs" / "paper_v2"
TABLE_DOC = OUT / "研究样本_三线表_灰度.docx"
CLEAN_DOC = OUT / "论文全文_v2.docx"
REV_DOC = OUT / "论文全文_v2_修订.docx"
REPORT = OUT / "docx_report.json"
CLEAN_MD = OUT / "论文全文_v2.md"
BASELINE_MD = ROOT / "99_交付" / "论文_v2" / "_prev" / "论文全文_v2_v32重写前.md"

AUTHOR = "编辑部"
DATE = "2026-11-25T12:00:00Z"
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def part(path, name="word/document.xml"):
    with zipfile.ZipFile(path) as z:
        return z.read(name).decode("utf-8")


def basic(path):
    d = Document(path)
    s = d.sections[0]
    return {
        "paragraphs": len(d.paragraphs),
        "tables": len(d.tables),
        "page_size_cm": [round(s.page_width.cm, 2), round(s.page_height.cm, 2)],
        "margins_cm": {
            "top": round(s.top_margin.cm, 2),
            "bottom": round(s.bottom_margin.cm, 2),
            "left": round(s.left_margin.cm, 2),
            "right": round(s.right_margin.cm, 2),
        },
    }


def color_audit(path):
    xml = part(path)
    colors = sorted(set(re.findall(r'<w:color w:val="([^"]+)"', xml)))
    fills = sorted(set(re.findall(r'<w:shd[^>]*w:fill="([^"]+)"', xml)))
    return {
        "color_values": colors,
        "shading_fills": fills,
        "no_chromatic_color": all(c in {"auto", "000000"} for c in colors),
        "shading_only_grey": set(fills) <= {"D9D9D9"} if fills else True,
    }


def table_audit(path):
    out = []
    for i, info in enumerate(mc.table_border_info(path), 1):
        out.append({
            "table_index": i,
            "top": info.get("top"),
            "bottom": info.get("bottom"),
            "left": info.get("left"),
            "right": info.get("right"),
            "insideH": info.get("insideH"),
            "insideV": info.get("insideV"),
            "three_line_ok": (
                info.get("top") == "single" and info.get("bottom") == "single"
                and info.get("left") == "nil" and info.get("right") == "nil"
                and info.get("insideH") == "nil" and info.get("insideV") == "nil"),
        })
    return out


def revision_audit(path):
    xml = part(path)
    n_ins = len(re.findall(r"<w:ins [^>]*>", xml))
    del_all = re.findall(r"<w:del [^>]*/>|<w:del [^>]*>.*?</w:del>", xml, re.S)
    n_del = len(del_all)
    n_del_run = sum(1 for x in del_all if "<w:r>" in x or "<w:r " in x)
    n_del_row = sum(1 for x in del_all if "<w:r" not in x)
    n_deltext = len(re.findall(r"<w:delText", xml))
    authors = sorted(set(re.findall(r'w:author="([^"]*)"', xml)))
    dates = sorted(set(re.findall(r'w:date="([^"]*)"', xml)))
    ids = [int(x) for x in re.findall(r'<w:(?:ins|del) w:id="(\d+)"', xml)]
    settings = part(path, "word/settings.xml")
    samples = sample_deletions(path, 5)
    return {
        "ins_count": n_ins,
        "del_count": n_del,
        "delText_count": n_deltext,
        "authors": authors,
        "dates": dates,
        "all_author_fixed": authors == [AUTHOR],
        "all_date_fixed": dates == [DATE],
        "w_id_unique": len(ids) == len(set(ids)),
        "w_id_min": min(ids) if ids else 0,
        "w_id_max": max(ids) if ids else 0,
        "track_revisions_enabled": "<w:trackRevisions" in settings,
        "del_run_level_count": n_del_run,
        "del_row_level_count": n_del_row,
        "delText_covers_every_run_level_del": n_deltext >= n_del_run,
        "sample_deletions": samples,
        "editor_visibility_note": (
            "修订元素 w:ins/w:del 带 author=编辑部、date=" + DATE + "，"
            "被删段落同时在 w:pPr/w:rPr 内标记 w:del（接受后整段消失，不留空行），"
            "删除文字以 w:delText 承载，settings.xml 含 w:trackRevisions，"
            "Word 打开后【审阅】面板即显示修订并可接受/拒绝"),
    }


def sample_deletions(path, k=5):
    """从修订稿中抽 5 处删除片段：删除文本 + 前后文（按全文偏移定位）。"""
    doc = Document(path)
    cands = []
    for p in doc.paragraphs:
        full, marks = _walk_paragraph(p._p)
        if not marks:
            continue
        for off, deleted in marks:
            cands.append((full, off, deleted))
    if not cands:
        return []
    # 优先挑含"不宜"的一处（自我限定性话语的典型），其余按文档位置均匀取
    chosen = []
    for c in cands:
        if "不宜" in c[2]:
            chosen.append(c)
            break
    step = max(1, len(cands) // (k - len(chosen)))
    for idx in range(len(chosen), k):
        pos = min(len(cands) - 1, idx * step)
        if cands[pos] not in chosen:
            chosen.append(cands[pos])
    out = []
    for full, off, deleted in chosen[:k]:
        out.append({
            "deleted": deleted[:60],
            "context_before": full[max(0, off - 18):off],
            "context_after": full[off + len(deleted):off + len(deleted) + 18],
            "paragraph_head": full[:34],
        })
    return out


def _walk_paragraph(p_el):
    """返回（含删除文字的全文, [(删除片段起点, 删除文字), ...]）。"""
    buf, marks = [], []
    pos = 0
    for child in p_el:
        tag = child.tag
        if tag == W + "r":
            for t in child.findall(W + "t"):
                buf.append(t.text or "")
                pos += len(t.text or "")
        elif tag == W + "ins":
            for r in child.findall(W + "r"):
                for t in r.findall(W + "t"):
                    buf.append(t.text or "")
                    pos += len(t.text or "")
        elif tag == W + "del":
            bits = []
            for r in child.findall(W + "r"):
                for dt in r.findall(W + "delText"):
                    bits.append(dt.text or "")
            text = "".join(bits)
            if text:
                marks.append((pos, text))
            buf.append(text)
            pos += len(text)
    return "".join(buf), marks


def text_ok(x):
    return x is not None


def accepted_paragraph_text(p_el):
    """接受全部修订后的段落文本（保留插入、丢弃删除）。"""
    return _paragraph_text(p_el, accept=True)


def full_paragraph_text(p_el):
    return _paragraph_text(p_el, accept=False)


def _paragraph_text(p_el, accept=True):
    buf = []
    for child in p_el:
        tag = child.tag
        if tag == W + "r":
            buf.extend(t.text or "" for t in child.findall(W + "t"))
            buf.extend("" for _ in child.findall(W + "delText"))
        elif tag == W + "ins":
            for r in child.findall(W + "r"):
                buf.extend(t.text or "" for t in r.findall(W + "t"))
        elif tag == W + "del" and not accept:
            for r in child.findall(W + "r"):
                buf.extend(dt.text or "" for dt in r.findall(W + "delText"))
        elif tag == W + "hyperlink":
            for r in child.findall(W + "r"):
                buf.extend(t.text or "" for t in r.findall(W + "t"))
    return "".join(buf)


def _han(text):
    return len(re.findall(r"[\u4e00-\u9fff]", text))


def _para_mark_deleted(p_el):
    """段落标记是否被标为删除（接受修订后整段消失）。"""
    ppr = p_el.find(W + "pPr")
    if ppr is None:
        return False
    rpr = ppr.find(W + "rPr")
    return rpr is not None and rpr.find(W + "del") is not None


def _row_deleted(p_el):
    """段落是否位于被标记删除的表格行内。"""
    par = p_el.getparent()
    while par is not None:
        if par.tag == W + "tr":
            trPr = par.find(W + "trPr")
            return trPr is not None and trPr.find(W + "del") is not None
        par = par.getparent()
    return False


def paragraph_stream(path, accept):
    """按文档顺序取 body 内全部 w:p 文本（含表格单元格、含空段落）。

    accept=True 时按「接受全部修订」口径：跳过段落标记被删的段落，
    丢弃 w:del 内文字、保留 w:ins 内文字。
    """
    doc = Document(path)
    out = []
    for p in doc.element.body.iter(W + "p"):
        if accept and (_para_mark_deleted(p) or _row_deleted(p)):
            continue
        out.append(accepted_paragraph_text(p) if accept else full_paragraph_text_clean(p))
    return out


def full_paragraph_text_clean(p_el):
    buf = []
    for r in p_el.iter(W + "r"):
        buf.extend(t.text or "" for t in r.findall(W + "t"))
    return "".join(buf)


def accept_all_compare(rev_path, clean_path):
    """接受修订后与干净版逐段比对（全文段落流，含空段落与表格单元格段落）。"""
    rev = Document(rev_path)
    clean = Document(clean_path)

    accepted = [t for t in paragraph_stream(rev_path, True) if t.strip()]
    clean_texts = [t for t in paragraph_stream(clean_path, False) if t.strip()]
    acc_stream = paragraph_stream(rev_path, True)
    clean_stream = paragraph_stream(clean_path, False)

    empty_clean = [i for i, t in enumerate(clean_stream) if not t.strip()]
    empty_acc = [i for i, t in enumerate(acc_stream) if not t.strip()]
    diffs = sum(1 for x, y in zip(accepted, clean_texts) if x != y)

    # 表格：整表删除以行级 w:del 标记，接受后整表消失
    body = rev.element.body
    rev_tables = 0
    for tbl in body.findall(W + "tbl"):
        alive = 0
        for r in tbl.findall(W + "tr"):
            trPr = r.find(W + "trPr")
            is_del = trPr is not None and any(el.tag == W + "del"
                                              for el in trPr)
            if not is_del:
                alive += 1
        if alive:
            rev_tables += 1

    return {
        "paragraphs_total_clean": len(clean_stream),
        "paragraphs_total_after_accept": len(acc_stream),
        "paragraphs_total_identical": len(clean_stream) == len(acc_stream),
        "empty_paragraphs_clean": empty_clean,
        "empty_paragraphs_after_accept": empty_acc,
        "empty_paragraphs_identical": empty_clean == empty_acc,
        "paragraphs_clean": len(clean_texts),
        "paragraphs_after_accept": len(accepted),
        "characters_clean": sum(len(t) for t in clean_texts),
        "characters_after_accept": sum(len(t) for t in accepted),
        "paragraphs_identical": accepted == clean_texts,
        "non_empty_text_mismatches": diffs,
        "characters_identical": (
            sum(len(t) for t in accepted) == sum(len(t) for t in clean_texts)),
        "tables_clean": len(clean.tables),
        "tables_after_accept": rev_tables,
        "first_mismatch": _first_mismatch(accepted, clean_texts),
        "paragraphs_with_cells_clean": len(clean_texts),
        "paragraphs_with_cells_after_accept": len(accepted),
        "paragraphs_with_cells_identical": accepted == clean_texts,
        "characters_with_cells_clean": sum(len(t) for t in clean_texts),
        "characters_with_cells_after_accept": sum(len(t) for t in accepted),
        "han_characters_clean": sum(_han(t) for t in clean_texts),
        "han_characters_after_accept": sum(_han(t) for t in accepted),
        "han_characters_identical": (
            sum(_han(t) for t in clean_texts) == sum(_han(t) for t in accepted)),
        "streams_identical": clean_stream == acc_stream,
    }


def _first_mismatch(a, b):
    for i, (x, y) in enumerate(zip(a, b)):
        if x != y:
            return {"index": i, "accepted": x[:60], "clean": y[:60]}
    if len(a) != len(b):
        return {"index": min(len(a), len(b)), "note": "length differs"}
    return None


def font_inventory(path):
    """按角色列出字号与字体（中文字体取 eastAsia，西文取 ascii）。"""
    doc = Document(path)
    roles = {}
    for i, p in enumerate(doc.paragraphs):
        if not p.text.strip() or not p.runs:
            continue
        role = classify(p, i)
        for r in p.runs:
            if not r.text.strip():
                continue
            rpr = r._r.find(qn("w:rPr"))
            fonts = sizes = None
            bold = False
            if rpr is not None:
                rf = rpr.find(qn("w:rFonts"))
                sz = rpr.find(qn("w:sz"))
                fonts = (rf.get(qn("w:eastAsia"), ""),
                         rf.get(qn("w:ascii"), "")) if rf is not None else None
                sizes = int(sz.get(qn("w:val"))) / 2 if sz is not None else None
                bold = r.font.bold is True
            roles.setdefault(role, set()).add((sizes, fonts, bold))
            break
    out = {}
    for role, vals in roles.items():
        sizes = sorted({v[0] for v in vals if v[0]})
        fonts = sorted({("%s / %s" % v[1]) for v in vals if v[1]})
        bolds = sorted({v[2] for v in vals})
        out[role] = {"size_pt": sizes, "fonts": fonts, "bold": bolds}
    return out


def classify(p, idx):
    t = p.text.strip()
    if idx == 0:
        return "title"
    if idx == 1:
        return "subtitle"
    if not p.runs:
        return "body"
    runs = p.runs
    sizes = [r.font.size.pt for r in runs if r.font.size]
    size = sizes[0] if sizes else None
    rpr0 = runs[0]._r.find(qn("w:rPr"))
    eastasia = None
    if rpr0 is not None and rpr0.find(qn("w:rFonts")) is not None:
        eastasia = rpr0.find(qn("w:rFonts")).get(qn("w:eastAsia"))
    bold = bool(runs[0].font.bold)
    ppr = p._p.find(qn("w:pPr"))
    ind = ppr.find(qn("w:ind")) if ppr is not None else None
    has_first = ind is not None and (ind.get(qn("w:firstLineChars")) or "0") != "0"
    if eastasia == "黑体":
        # 一级标题 16pt 加粗；二级标题 14pt 加粗；更小的黑体（参考文献子类等）记 h3
        if size and size >= 16:
            return "h1"
        if size and size >= 14:
            return "h2"
        return "h3"
    if size is not None and size <= 9:
        return "note"
    if has_first:
        return "body"
    if size is not None and size <= 10.5:
        return "ref_or_caption"
    return "body"


def clean_format_audit(path):
    d = Document(path)
    xml = part(path)
    ref, indent, body = 0, 0, 0
    for p in d.paragraphs:
        if not p.text.strip():
            continue
        ppr = p._p.pPr
        ind = ppr.find(qn("w:ind")) if ppr is not None else None
        if ind is not None and ind.get(qn("w:firstLineChars")) == "200":
            indent += 1
        if re.match(r"^\s?\[[0-9]+\]", p.text):
            ref += 1
        if p.paragraph_format.line_spacing and \
                abs(p.paragraph_format.line_spacing - 1.5) < 1e-6:
            body += 1
    footer = part(path, "word/footer1.xml")
    return {
        "first_line_indent_2chars_paragraphs": indent,
        "line_spacing_1_5_paragraphs": body,
        "reference_paragraphs": ref,
        "appendix_page_break_present": 'w:type="page"' in xml,
        "footer_page_field_present": "PAGE" in footer,
        "title_and_subtitle_centered": [
            bool(d.paragraphs[i].alignment == 1) for i in range(2)
            if d.paragraphs[i].text.strip()],
    }


def idempotent_audit():
    """重跑两个生成器到临时目录，比较 sha256，确认两次生成字节一致。"""
    tmp = OUT / "_idem_tmp"
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    env = dict(os.environ, PYTHONUTF8="1")
    py = sys.executable
    base = str(Path(__file__).resolve().parent)
    try:
        subprocess.run([py, base + "/build_clean_docx.py", "--md", str(CLEAN_MD),
                        "--out", str(tmp / "c.docx")],
                       check=True, env=env, capture_output=True)
        subprocess.run([py, base + "/build_revision_docx.py",
                        "--v1", str(BASELINE_MD), "--v2", str(CLEAN_MD),
                        "--out", str(tmp / "r.docx")],
                       check=True, env=env, capture_output=True)
        out = {}
        for key, cur, rb in (("clean", CLEAN_DOC, tmp / "c.docx"),
                             ("revision", REV_DOC, tmp / "r.docx")):
            a, b = sha256(cur), sha256(rb)
            out[key] = {"sha256_current": a, "sha256_rebuild": b,
                        "same": a == b}
        out["both_same"] = out["clean"]["same"] and out["revision"]["same"]
        return out
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def nesting_audit(path):
    """检查修订 XML 嵌套合法性：同一 w:r 不得同时落在 w:ins 与 w:del 里。"""
    doc = Document(path)
    body = doc.element.body
    runs = body.findall(".//" + qn("w:r"))
    both = 0
    del_in_ins = 0
    ins_in_del = 0
    for r in runs:
        par = r.getparent()
        tags = set()
        while par is not None and par is not body:
            t = etree.QName(par).localname
            if t in ("ins", "del"):
                tags.add(t)
            par = par.getparent()
        if tags == {"ins", "del"}:
            both += 1
        if len(tags) == 2:
            pass
    for el in body.iter():
        t = etree.QName(el).localname
        if t in ("ins", "del"):
            par = el.getparent()
            while par is not None and par is not body:
                pt = etree.QName(par).localname
                if pt in ("ins", "del"):
                    if pt == "del" and t == "ins":
                        ins_in_del += 1
                    if pt == "ins" and t == "del":
                        del_in_ins += 1
                par = par.getparent()
    return {"runs_total": len(runs), "runs_in_both_ins_and_del": both,
            "ins_inside_del": ins_in_del, "del_inside_ins": del_in_ins,
            "legal": both == 0 and ins_in_del == 0 and del_in_ins == 0}


def main():
    files = {
        "研究样本_三线表_灰度.docx": TABLE_DOC,
        "论文全文_v2.docx": CLEAN_DOC,
        "论文全文_v2_修订.docx": REV_DOC,
    }
    report = {"script": "code/docx/verify_docx.py",
              "generated_at": DATE}

    report["files"] = {}
    for name, path in files.items():
        assert path.exists(), path
        info = {"path": str(path), "bytes": path.stat().st_size,
                "sha256": sha256(path)}
        info.update(basic(path))
        report["files"][name] = info

    report["colors"] = {n: color_audit(p) for n, p in files.items()}
    report["table_borders"] = {
        "研究样本_三线表_灰度.docx": table_audit(TABLE_DOC),
        "clean_docx": table_audit(CLEAN_DOC),
        "revision_docx": table_audit(REV_DOC),
    }
    report["revision"] = revision_audit(REV_DOC)
    report["revision"]["nesting"] = nesting_audit(REV_DOC)
    report["accept_all_equivalence"] = accept_all_compare(REV_DOC, CLEAN_DOC)
    report["fonts"] = {
        "clean_docx": font_inventory(CLEAN_DOC),
        "revision_docx": font_inventory(REV_DOC),
    }
    report["page_setup"] = {
        n: {"page_size_cm": report["files"][n]["page_size_cm"],
            "margins_cm": report["files"][n]["margins_cm"]}
        for n in files
    }
    report["clean_format"] = clean_format_audit(CLEAN_DOC)
    report["table_format"] = {
        "caption": "表 1　研究样本的变量结构与各层规模（表上方，10.5pt 加粗居中）",
        "note": "注　变量取值在数据接入阶段确定，规模为该取值下的入库记录数，口径见同列说明。（表下方 9pt）",
        "cell_font_size_pt": {"header": 10, "body": 10, "note": 9},
        "header_shading": "D9D9D9",
        "column_ratio": "1.45 : 4.55 : 1.70 : 1.75 : 5.20",
        "rows": "表头 1 行 + 数据 13 行，5 列",
        "cell_line_spacing": "固定 14pt，首行缩进 0",
    }
    report["revision_baseline"] = {
        "baseline_md": str(BASELINE_MD.relative_to(ROOT)).replace("\\", "/"),
        "baseline_sha256": sha256(BASELINE_MD),
        "target_md": str(CLEAN_MD.relative_to(ROOT)).replace("\\", "/"),
        "target_sha256": sha256(CLEAN_MD),
        "author": AUTHOR,
        "date": DATE,
    }
    report["idempotent"] = idempotent_audit()

    REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2),
                      encoding="utf-8")

    eq = report["accept_all_equivalence"]
    print(json.dumps({
        "files": {n: {"bytes": v["bytes"], "sha256": v["sha256"][:16],
                      "paragraphs": v["paragraphs"], "tables": v["tables"]}
                  for n, v in report["files"].items()},
        "revision": {k: report["revision"][k] for k in
                     ("ins_count", "del_count", "delText_count",
                      "w_id_unique", "track_revisions_enabled")},
        "accept_equiv": eq,
        "colors_ok": all(v["no_chromatic_color"] and v["shading_only_grey"]
                         for v in report["colors"].values()),
        "three_line_ok": all(t["three_line_ok"]
                             for v in report["table_borders"].values()
                             for t in v),
        "fonts_clean": report["fonts"]["clean_docx"],
        "clean_format": report["clean_format"],
    }, ensure_ascii=False, indent=2))
    print("report ->", REPORT)


if __name__ == "__main__":
    main()
