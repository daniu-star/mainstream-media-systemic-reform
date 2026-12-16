"""用 DeepSeek v4 Pro 逐节重写论文 v2 分稿，并做硬校验。

产出：
- 候选稿 `_tmp/llm_candidates/<节名>.md`
- 报告 `_tmp/llm_report.json`：数字 token 差集、标点计数、禁用式命中、字数
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from llm_write import rewrite  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "outputs" / "paper_v2"
OUT = ROOT / "_tmp" / "llm_candidates"

SECTIONS = [
    ("00_摘要", "摘要"),
    ("01_引言", "引言"),
    ("03_研究设计", "研究设计"),
    ("04_研究发现", "研究发现"),
    ("05_结论", "结论"),
]

NUM = re.compile(r"\d[\d,\.]*%?")
FORBID = {
    "defensive": re.compile(r"不是[^。]{0,30}?而是|不是[^。]{0,10}?不是"),
    "self_limit": re.compile(r"还有待|有待进一步|不能直接概括|难以一概而论|不能拿来|本文不试图|尚未可知"),
    "ordinal": re.compile(r"首先|其次|再者|其一|其二|第一，|第二，|第三，"),
    "colon": re.compile(r"[:：]"),
    "dash": re.compile(r"—"),
    "comma_start": re.compile(r"(?m)^[^。\n]{1,22}。"),
}


def numset(text: str) -> dict[str, int]:
    out: dict[str, int] = {}
    for tok in NUM.findall(text):
        out[tok] = out.get(tok, 0) + 1
    return out


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    report = {}
    for stem, name in SECTIONS:
        src = (SRC / f"{stem}.md").read_text(encoding="utf-8")
        raw = rewrite(src, name)
        # 去掉模型可能加上的标题行
        body = re.sub(r"^#{1,3}\s*[^\n]*\n+", "", raw).strip()
        (OUT / f"{stem}.md").write_text(body + "\n", encoding="utf-8")
        a, b = numset(src), numset(body)
        missing = {k: a[k] - b.get(k, 0) for k in a if a[k] > b.get(k, 0)}
        added = {k: b[k] - a.get(k, 0) for k in b if b[k] > a.get(k, 0)}
        hits = {k: len(p.findall(body)) for k, p in FORBID.items()}
        report[stem] = {
            "han": sum(1 for c in body if "\u4e00" <= c <= "\u9fff"),
            "han_src": sum(1 for c in src if "\u4e00" <= c <= "\u9fff"),
            "missing_numbers": missing,
            "added_numbers": added,
            "forbidden": hits,
            "paras": len([p for p in body.split("\n\n") if p.strip()]),
            "paras_src": len([p for p in src.split("\n\n") if p.strip()]),
        }
        print(stem, json.dumps(report[stem], ensure_ascii=False))
    (ROOT / "_tmp" / "llm_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
