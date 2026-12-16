"""论文 v2/v3+ 语言风格自检：按 AGENTS.md 与 05_写作风格规范.md 硬约束逐条扫描并给出定位。

用法：PYTHONUTF8=1 ./.venv/Scripts/python.exe 正式研究/code/style_check_v2.py
输出：正式研究/outputs/paper_v2/style_check.json（含每类命中的行号与上下文）
"""
from __future__ import annotations

import io
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "outputs" / "paper_v2"
OUT = SRC / "style_check.json"

SECTIONS = [
    "00_摘要.md",
    "01_引言.md",
    "02_文献综述.md",
    "03_研究设计.md",
    "04_研究发现.md",
    "05_结论.md",
]

RULES: list[tuple[str, str, str]] = [
    ("defensive", r"不是[^。；]{0,25}而是|不是[^。；]{0,15}，不是|并非[^。；]{0,15}而是|然而，|诚然|不可否认|推到了边界", "防御性叙事"),
    (
        "self_limit",
        r"有待研究|有待进一步|有待检验|尚需|不能直接|不能拿来|难以一概而论|本文不试图|不足以|无法据此"
        r"|只报[^。]{0,16}不[做报]|本文也不|不再报告|无法计算|不可估计|止于[市省]级|不作同比推断|不进主结论",
        "自我限定话语",
    ),
    ("ordinal", r"第[一二三四五六七八九十]+[、，]|首先|其次|再者|其一|其二|其三|最后，", "断裂式序数"),
    ("colon", r"[：:]", "冒号"),
    ("dash", r"——|—", "破折号"),
    ("paren", r"[（）()]", "括号"),
    ("filler", r"值得注意的是|需要指出的是|事实上|众所周知|换言之|也就是说|综上所述|不难看出", "主观化或复述开场"),
    ("inflated", r"深刻变革|前所未有|极大推动|赋能|抓手|闭环|生态位|范式转换|全新建构|重大突破", "空洞或浮夸修饰"),
    ("colloquial", r"写起来|照着做|最费力|的东西|令人放心|传抄方便|看得多而", "口语化表达"),
    ("capsule", r"如同|仿佛|犹如|宛若", "散文式比喻"),
    ("exclaim", r"[！!]", "感叹号"),
]

# 允许的括号片段：严格限定为句内后置文献引用（单篇或分号隔开的多篇）
_SINGLE_CITE = r"[A-Za-z\u4e00-\u9fff][^（）\n；;]{0,55}?(?:，|,)\s*(?:19|20)[0-9]{2}(?:(?:，|、)(?:19|20)[0-9]{2})*"
ALLOW_PAREN = re.compile(r"（" + _SINGLE_CITE + r"(?:\s*[；;]\s*" + _SINGLE_CITE + r")*）")

# 极少数既定复合学术术语白名单（非被动句式）
PASSIVE_ALLOW = ("被动积累",)


def scan(text: str) -> list[dict]:
    hits: list[dict] = []
    lines = text.split("\n")
    for lineno, line in enumerate(lines, 1):
        stripped = line.strip()
        if not stripped or stripped.startswith("|") or stripped.startswith(">"):
            continue
        if stripped.startswith("#"):
            # 标题行仅检查感叹号、冒号、破折号、括号
            for key, pat, label in RULES:
                if key in ("exclaim", "colon", "dash", "paren"):
                    for m in re.finditer(pat, line):
                        hits.append(
                            {
                                "rule": key,
                                "label": label,
                                "line": lineno,
                                "match": m.group(0),
                                "context": line.strip()[:48],
                            }
                        )
            continue
        for key, pat, label in RULES:
            probe = line
            if key == "paren":
                probe = ALLOW_PAREN.sub("", line)
            for m in re.finditer(pat, probe):
                hits.append(
                    {
                        "rule": key,
                        "label": label,
                        "line": lineno,
                        "match": m.group(0),
                        "context": probe[max(0, m.start() - 24) : m.start() + 24],
                    }
                )
        for p_hit in passive_hits_in_line(line, lineno):
            hits.append(p_hit)
    return hits


def passive_hits_in_line(line: str, lineno: int) -> list[dict]:
    """筛查被动式「被+动作」，仅放行明确白名单复合术语。"""
    out = []
    for m in re.finditer(r"被[\u4e00-\u9fff]{1,6}", line):
        frag = m.group(0)
        if any(frag.startswith(allow) for allow in PASSIVE_ALLOW):
            continue
        out.append(
            {
                "rule": "passive",
                "label": "被动语态",
                "line": lineno,
                "match": frag,
                "context": line[max(0, m.start() - 20) : m.start() + 20],
            }
        )
    return out


def main() -> None:
    per_file: dict[str, dict] = {}
    all_hits: list[dict] = []
    rule_keys = [k for k, _, _ in RULES] + ["passive"]
    for name in SECTIONS:
        text = io.open(SRC / name, encoding="utf-8").read()
        hits = scan(text)
        cn = len(re.findall(r"[\u4e00-\u9fff]", text))
        per_file[name] = {
            "han": cn,
            "hits": len(hits),
            "by_rule": {k: sum(1 for h in hits if h["rule"] == k) for k in rule_keys},
        }
        for h in hits:
            h["file"] = name
            all_hits.append(h)
    report = {
        "files": per_file,
        "total_hits": len(all_hits),
        "hits": all_hits,
        "verdict": "pass" if len(all_hits) == 0 else "review",
    }
    io.open(OUT, "w", encoding="utf-8").write(json.dumps(report, ensure_ascii=False, indent=2))
    print(json.dumps({k: v for k, v in report.items() if k != "hits"}, ensure_ascii=False, indent=2))
    for h in all_hits:
        print(f'{h["file"]}:{h["line"]} [{h["label"]}] {h["match"]} … {h["context"]}')


if __name__ == "__main__":
    main()
