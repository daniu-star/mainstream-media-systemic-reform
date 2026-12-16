"""校验正文的括号引用是否与 literature_matrix.csv 一致，并检查断裂式引用表述（含作者充当主语）。"""
from __future__ import annotations

import csv
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MATRIX = ROOT / "literature" / "literature_matrix.csv"

SINGLE_CITE = r"[^（）\n；;]{1,60}?[，,]\s*(?:19|20)\d{2}(?:\s*[，、]\s*(?:19|20)\d{2})*"
CITE_BLOCK = re.compile(r"（(" + SINGLE_CITE + r"(?:\s*[；;]\s*" + SINGLE_CITE + r")*)）")
ITEM_RE = re.compile(r"^\s*([^，,]+?)\s*[，,]\s*((?:19|20)\d{2}(?:\s*[，、]\s*(?:19|20)\d{2})*)\s*$")
FRACTURED = re.compile(
    r"[A-Za-z\u4e00-\u9fff]{2,12}\s*在\s*(?:19|20)\d{2}\s*年(?:指出|认为|强调|提出|发现|证明|讨论|主张|批评)"
)


def norm(s: str) -> str:
    return re.sub(r"[\s,，、.&;；等]+", "", s).lower()


def build_keys(rows):
    keys = {}
    author_tokens = set()
    for r in rows:
        year = r["年份"][:4]
        for a in re.split(r"[;&；]", r["作者"]):
            a = a.strip()
            if not a or a == "等":
                continue
            if re.search(r"[\u4e00-\u9fff]", a):
                name = re.sub(r"[,，].*$", "", a).strip()
                keys.setdefault((norm(name), year), r["cite_key"])
                keys.setdefault((norm(name[:3]), year), r["cite_key"])
                if len(name) >= 2:
                    author_tokens.add(re.escape(name))
            else:
                surname = a.split(",")[0].strip()
                keys.setdefault((norm(surname), year), r["cite_key"])
                if len(surname) >= 3:
                    author_tokens.add(re.escape(surname))
    return keys, sorted(author_tokens, key=len, reverse=True)


def main() -> None:
    rows = list(csv.DictReader(MATRIX.open(encoding="utf-8-sig")))
    keys, author_tokens = build_keys(rows)
    subj_re = re.compile(
        r"(?:^|[，。；\s])(?:" + "|".join(author_tokens) + r")(?:\s*(?:与|和|等)\s*[A-Za-z\u4e00-\u9fff]{1,8})?\s*(?:把|指出|认为|强调|提出|发现|证明|讨论|主张|批评|考察|区分|归纳|梳理|论证|说明|记录|引入)"
    )
    files = sys.argv[1:] or ["outputs/paper_v2/02_文献综述.md"]
    total = 0
    bad = 0
    for f in files:
        text = (ROOT / f).read_text(encoding="utf-8")
        for m in CITE_BLOCK.finditer(text):
            for chunk in re.split(r"[；;]", m.group(1)):
                total += 1
                im = ITEM_RE.match(chunk)
                if not im:
                    bad += 1
                    print("MALFORMED", chunk, "|", f)
                    continue
                who = im.group(1).replace("等", "")
                years = [y.strip() for y in re.split(r"[，、]", im.group(2))]
                ok = False
                for part in re.split(r"[、&]|和", who):
                    p = part.strip()
                    if not p:
                        continue
                    if any((norm(p), y) in keys or (norm(p[:3]), y) in keys for y in years):
                        ok = True
                        break
                if not ok:
                    bad += 1
                    print("UNMATCHED", chunk, "|", f)
        text_no_cite = CITE_BLOCK.sub("", text)
        for m in FRACTURED.finditer(text_no_cite):
            bad += 1
            print("FRACTURED", m.group(0)[:40], "|", f)
        for m in subj_re.finditer(text_no_cite):
            bad += 1
            print("AUTHOR_SUBJECT", m.group(0).strip()[:40], "|", f)
    print(f"citations={total} problems={bad}")


if __name__ == "__main__":
    main()
