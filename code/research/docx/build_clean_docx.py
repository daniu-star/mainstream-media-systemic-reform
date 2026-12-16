# -*- coding: utf-8 -*-
"""产物 2：论文全文_v2 干净版 docx（Markdown → Word，按论文版式）。

用法：
    cd 正式研究
    ../.venv/Scripts/python.exe code/docx/build_clean_docx.py \
        --md outputs/paper_v2/论文全文_v2.md \
        --out outputs/paper_v2/论文全文_v2.docx
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import md_common as mc


def build(md_path, out_path):
    blocks = mc.parse_markdown(md_path)
    doc = mc.new_document(tb=2.54)
    mc.render_blocks(doc, blocks)
    mc.add_page_number_footer(doc)
    mc.save_docx(doc, out_path)
    return blocks


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--md", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    blocks = build(args.md, args.out)
    kinds = {}
    for b in blocks:
        kinds[b["kind"]] = kinds.get(b["kind"], 0) + 1
    print("blocks:", len(blocks), kinds)
    print("written:", Path(args.out).resolve())
    print("bytes:", Path(args.out).stat().st_size)
    print("summary:", mc.docx_summary(args.out))
    colors, fills = mc.iter_color_vals(args.out)
    print("colors:", sorted(set(colors)) or "none",
          "| fills:", sorted(set(fills)) or "none")
    print("borders:", mc.table_border_info(args.out))


if __name__ == "__main__":
    main()
