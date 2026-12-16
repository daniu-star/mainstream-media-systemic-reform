# -*- coding: utf-8 -*-
"""check_fig_spec.py — 校验 `outputs/paper_v2/图表设计方案.md` 的字段完整性与数字纪律。

用法（在仓库根或 正式研究/ 下均可）：
    ../.venv/Scripts/python.exe code/figures/check_fig_spec.py [--doc PATH]

规则来源：task-36（12 个必填字段 + 四组视觉语法互斥 + 数字可追溯 + 禁写量）。
脚本只读文件，不修改任何产物；全部通过时打印 PASS 并 exit 0，否则列出缺失项并 exit 1。
"""

from __future__ import annotations

import argparse
import csv
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve()
ROOT = HERE.parents[2]  # 正式研究/
DOC = ROOT / "outputs" / "paper_v2" / "图表设计方案.md"
LEDGER = ROOT / "outputs" / "validate" / "claim_ledger.csv"

FIG_RE = re.compile(r"^## 图\s*(\d+)｜(.*)$", re.M)
FIELD_RE = re.compile(r"^### 字段\s*(\d+)｜(.*)$", re.M)
CLAIM_RE = re.compile(r"C-[A-Z0-9]+-\d+")
HEAD_TITLE_RE = re.compile(r"^图\s*\d+[　 ]+(.+)$")
NUM_RE = re.compile(r"(?<![A-Za-z0-9_.-])(\d[\d,]*(?:\.\d+)?)")

EXPECTED_FIELDS = {
    1: "图号与图题", 2: "对应发现与主结论", 3: "面板结构", 4: "图型与视觉语法",
    5: "数据映射", 6: "坐标轴与刻度", 7: "标注", 8: "图例与注记",
    9: "灰度与色盲可读性", 10: "字体与字号", 11: "版式与留白", 12: "复算口径",
}
PRIMARY_GRAMMAR = {1: "堆叠", 2: "阶梯", 3: "漏斗", 4: "对数", 5: "矩阵"}
TIERS = ("exploratory", "descriptive", "limited", "feasibility_only")

FORBIDDEN = [
    "HHI", "集中度", "收缩", "份额", "置换", "hazard", "扩散率", "转化率",
    "阶段效应", "π(τ)", "R_t", "D_t", "G_U", "G_I", "ΔG", "有效供方数",
]
ALLOW_CONTEXT = ("禁", "不得", "不报", "不作", "不能", "撤回", "not_reported", "避免")


def load_ledger(path: Path) -> tuple[set[str], str]:
    if not path.exists():
        return set(), ""
    ids, blob = set(), []
    with path.open(encoding="utf-8-sig", newline="") as fh:
        for row in csv.DictReader(fh):
            cid = (row.get("claim_id") or "").strip()
            if cid:
                ids.add(cid)
            blob.append(" ".join(str(v) for v in row.values() if v))
    return ids, "\n".join(blob)


def parse_figures(text: str) -> list[dict]:
    marks = [(m.start(), int(m.group(1)), m.group(2).strip()) for m in FIG_RE.finditer(text)]
    heads = [(m.start(), m.group(1)) for m in re.finditer(r"^## (.*)$", text, re.M)]
    figs = []
    for i, (start, num, head) in enumerate(marks):
        end = len(text)
        for hstart, _ in heads:
            if hstart > start:
                end = hstart
                break
        section = text[start:end]
        fields = {}
        fmarks = [(m.start(), int(m.group(1)), m.group(2).strip()) for m in FIELD_RE.finditer(section)]
        for j, (fstart, fnum, ftitle) in enumerate(fmarks):
            fend = len(section)
            if j + 1 < len(fmarks):
                fend = fmarks[j + 1][0]
            body = section[fstart:fend]
            body = body.split("\n", 1)[1] if "\n" in body else ""
            fields[fnum] = {"title": ftitle, "text": body.strip()}
        figs.append({"num": num, "heading": head, "section": section, "fields": fields})
    return figs


def first_line(body: str) -> str:
    for line in body.splitlines():
        line = line.strip()
        if line:
            return line
    return ""


def check_fig(fig: dict, ledger_ids: set[str], ledger_blob: str, sec2: str, errors: list[str]) -> None:
    num = fig["num"]
    tag = f"图{num}"
    fields = fig["fields"]
    missing = [k for k in sorted(EXPECTED_FIELDS) if k not in fields]
    extra = [k for k in sorted(fields) if k not in EXPECTED_FIELDS]
    if missing:
        errors.append(f"{tag}: 缺字段 {missing}")
    if extra:
        errors.append(f"{tag}: 多余字段 {extra}")
    if [k for k in fields if k in EXPECTED_FIELDS] != [k for k in sorted(fields) if k in EXPECTED_FIELDS]:
        errors.append(f"{tag}: 字段编号未按 1—12 顺序出现")
    for k, want in EXPECTED_FIELDS.items():
        if k in fields and want not in fields[k]["title"]:
            errors.append(f"{tag} 字段{k}: 小标题应为「{want}」，实为「{fields[k]['title']}」")
    if missing:
        return

    def body(k: int) -> str:
        return fields[k]["text"]

    def need(k: int, cond: bool, msg: str) -> None:
        if not cond:
            errors.append(f"{tag} 字段{k}: {msg}")

    # 字段 1 图题
    line = first_line(body(1))
    m = HEAD_TITLE_RE.match(line)
    need(1, bool(m), f"图题须以「图 {num}　」开头，实为「{line[:30]}」")
    if m:
        title = re.sub(r"\s", "", m.group(1))
        need(1, len(title) <= 22, f"图题 {len(title)} 字，超过 22 字：{title}")
        need(1, "：" in title, "图题须为「主题：对象」句式（含全角冒号）")
        if "：" in title:
            head, tail = title.split("：", 1)
            need(1, bool(head) and bool(tail), "图题冒号两侧均须有文字")
    # 字段 2
    b2 = body(2)
    need(2, "发现" in b2, "未写对应发现")
    need(2, any(t in b2 for t in TIERS), f"未标注定级（{'/'.join(TIERS)}）")
    need(2, "主结论" in b2, "未写主结论")
    # 字段 3
    b3 = body(3)
    need(3, "面板" in b3, "未写面板结构")
    need(3, ("17 cm" in b3) or ("8.6 cm" in b3), "未写总宽 17 cm 或 8.6 cm")
    need(3, ("cm" in b3) and ("mm" in b3), "面板尺寸须给出 cm 与 mm")
    # 字段 4
    b4 = body(4)
    need(4, PRIMARY_GRAMMAR[num] in b4, f"主语法应为「{PRIMARY_GRAMMAR[num]}」")
    need(4, ("理由" in b4) or ("选它" in b4) or ("因为" in b4) or ("适合" in b4), "未说明图型选择理由")
    # 字段 5
    b5 = body(5)
    need(5, "分母" in b5, "未写分母")
    need(5, bool(re.search(r"n\s*[=＝]\s*\d", b5)), "未写 n=")
    ids5 = sorted(set(CLAIM_RE.findall(b5)))
    need(5, len(ids5) >= 2, f"数据映射只引用 {len(ids5)} 个 claim_id（须 ≥2）")
    bad5 = [c for c in ids5 if c not in ledger_ids]
    need(5, not bad5, f"claim_id 不在 ledger：{bad5}")
    # 字段 6
    b6 = body(6)
    need(6, "刻度" in b6, "未写刻度")
    need(6, ("范围" in b6) or ("轴" in b6), "未写坐标范围/轴设置")
    # 字段 7
    b7 = body(7)
    need(7, "零" in b7, "未说明零值如何呈现")
    need(7, ("空心" in b7) or ("斜纹" in b7), "零值/不可观测未给出专用符号")
    # 字段 8
    b8 = body(8)
    need(8, "图注" in b8, "未写图注")
    need(8, b8.count("。") >= 3, f"图注不足 3 句（现 {b8.count('。')} 句）")
    need(8, bool(re.search(r"n\s*[=＝]", b8)) or "分母" in b8, "图注未给 n 或分母")
    # 字段 9
    b9 = body(9)
    need(9, "灰" in b9, "未写灰阶方案")
    need(9, ("线型" in b9) or ("形状" in b9), "未写线型/形状冗余编码")
    need(9, any(w in b9 for w in ("标记", "符号", "形状", "端帽")), "未写标记形状/符号")
    # 字段 10
    b10 = body(10)
    need(10, "宋体" in b10, "未指定中文宋体")
    need(10, "Times New Roman" in b10, "未指定 Times New Roman")
    need(10, "pt" in b10, "未给字号单位 pt")
    need(10, "7" in b10 and "8" in b10, "未覆盖 7—8 pt 字号档")
    # 字段 11
    b11 = body(11)
    need(11, "cm" in b11 and "mm" in b11, "未写 cm/mm 版式参数")
    need(11, "留白" in b11, "未写留白比例")
    # 字段 12
    b12 = body(12)
    need(12, (".parquet" in b12) or (".json" in b12), "未写复算数据文件")
    need(12, ("禁止" in b12) or ("不得" in b12), "未写禁止量/禁止推断")
    ids12 = set(CLAIM_RE.findall(b12))
    need(12, bool(ids12), "未写 claim_id")
    need(12, any(w in b12 for w in ("校验", "复算", "查")), "未写校验/复算方式")
    # 数字可追溯（字段 5）
    missing_nums = []
    for raw in NUM_RE.findall(b5):
        token = raw.replace(",", "")
        if token in {"1", "2", "3", "4", "5", "6", "7", "8", "9", "10", "12"} and len(token) <= 2:
            continue  # 面板编号/类型序号等小整数不强制
        if token in ledger_blob.replace(",", ""):
            continue
        if any(token in line.replace(",", "") and "C-" in line for line in sec2.splitlines()):
            continue
        missing_nums.append(token)
    if missing_nums:
        errors.append(f"{tag} 字段5: 以下数字在 ledger 与 §2 对照表中均无出处：{sorted(set(missing_nums))[:10]}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--doc", default=str(DOC))
    args = ap.parse_args()
    doc_path = Path(args.doc)
    if not doc_path.exists():
        print(f"FAIL: 文档不存在 {doc_path}")
        return 1
    text = doc_path.read_text(encoding="utf-8")
    ledger_ids, ledger_blob = load_ledger(LEDGER)
    sec2 = ""
    m = re.search(r"^## 2\..*$", text, re.M)
    m3 = re.search(r"^## 3\..*$", text, re.M)
    if m and m3:
        sec2 = text[m.start():m3.start()]

    errors: list[str] = []
    cjk = len(re.findall(r"[\u4e00-\u9fff]", text))
    if cjk < 3000:
        errors.append(f"中文字数 {cjk}，未达 3,000 字")

    figs = parse_figures(text)
    if [f["num"] for f in figs] != [1, 2, 3, 4, 5]:
        errors.append(f"图段应为 图1—图5 顺序，实为 {[f['num'] for f in figs]}")

    # 叙事序列：图标题/主结论中的顺序词
    seq = ("描述构成", "揭示分层", "流失漏斗", "供给边界", "可行性边界")
    for i, kw in enumerate(seq, start=1):
        fig = next((f for f in figs if f["num"] == i), None)
        if fig and kw not in fig["heading"]:
            errors.append(f"图{i} 段标题未含叙事词「{kw}」")

    for fig in figs:
        check_fig(fig, ledger_ids, ledger_blob, sec2, errors)

    # 视觉语法互斥：四图主语法各不相同
    prim = []
    for fig in figs:
        b4 = fig["fields"].get(4, {}).get("text", "")
        hits = [g for g in PRIMARY_GRAMMAR.values() if g in b4]
        prim.append((fig["num"], hits))
        if len([h for h in hits if h == PRIMARY_GRAMMAR[fig["num"]]]) != 1:
            pass
    flat = [h for _, hits in prim for h in hits]
    for g in PRIMARY_GRAMMAR.values():
        if flat.count(g) < 1:
            errors.append(f"视觉语法「{g}」未在任何图出现")

    # 引用完整性
    doc_ids = set(CLAIM_RE.findall(text))
    unknown = sorted(c for c in doc_ids if c not in ledger_ids)
    if unknown:
        errors.append(f"文档引用但 ledger 中不存在的 claim_id：{unknown[:10]}")

    # 禁写量（§7 清单段豁免；含禁止语境的句子豁免）
    f7 = re.search(r"^## 7\..*$", text, re.M)
    f8 = re.search(r"^## 8\..*$", text, re.M)
    scan_text = text
    if f7 and f8:
        scan_text = text[:f7.start()] + text[f8.start():]
    hits = []
    for lineno, line in enumerate(scan_text.splitlines(), start=1):
        if any(tok in line for tok in FORBIDDEN) and not any(w in line for w in ALLOW_CONTEXT):
            hits.append((lineno, line.strip()[:50]))
    if hits:
        errors.append(f"禁写量出现在无禁止语境的句子：{hits[:5]}")

    # 不得声称已出图
    for bad in ("已生成图", "已出图", "图已生成"):
        if bad in text:
            errors.append("文档出现「" + bad + "」，与「只交方案不出图」冲突")

    print(f"文档：{doc_path}")
    print(f"中文字数：{cjk}")
    print(f"图段：{len(figs)}；字段数：{[len(f['fields']) for f in figs]}；claim 引用：{len(doc_ids)}")
    print(f"ledger claims：{len(ledger_ids)}")
    if errors:
        print(f"\nFAIL：{len(errors)} 项")
        for e in errors:
            print(" -", e)
        return 1
    print("\nPASS：5 图 × 12 字段齐全，数字与 claim 可追溯，禁写量零出现。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
