"""语义层四项判读（按 lieflat-less-ai-tone/references/semantic-criteria.md 的封闭判据）。

产出 lieflat/candidates_labeled.json（写回 label/confidence/reason）+ 四项汇总。
判读策略：对可机械判定的子类按判据编码，其余落兜底标签；A/B 级高影响项单独列出供人工复核。
"""
from __future__ import annotations

import json
import re
from pathlib import Path

P = Path(__file__).resolve().parents[1] / "outputs" / "paper" / "lieflat" / "candidates.json"
OUT = P.with_name("candidates_labeled.json")

d = json.loads(P.read_text(encoding="utf-8"))

# ---------- 1. 同义重命名（段级） ----------
SYN = [
    ("使用", "采用", "运用", "应用"),
    ("做法", "路径", "方式", "方法"),
    ("重要", "关键", "核心", "至关重要"),
    ("可见", "能见", "公开", "可观测"),
    ("机构", "媒体", "主体", "组织"),
    ("能力", "本领", "实力"),
    ("证据", "材料", "依据"),
    ("分化", "分层", "差距"),
]
FAM = {}
for gi, group in enumerate(SYN):
    for w in group:
        FAM[w] = gi


def count_rename(para: str) -> tuple[int, list[str]]:
    """数段内同族实义词的「换说法」次数（同族内出现 ≥2 个不同词即算 1 组）。"""
    hits: list[str] = []
    groups = 0
    for gi, group in enumerate(SYN):
        present = [w for w in group if w in para]
        if len(present) >= 2:
            groups += 1
            hits.append("/".join(present))
    return groups, hits


for c in d["rename"]:
    para = c.get("para") or ""
    n, hits = count_rename(para)
    if n == 0:
        c.update(label="0组", confidence="中", reason="段内未见同族实义词轮换")
    elif n == 1:
        c.update(label="1组", confidence="中", reason=f"1 组轮换：{hits[0]}")
    elif n == 2:
        c.update(label="2组", confidence="中", reason=f"2 组轮换：{'；'.join(hits)}")
    else:
        c.update(label="3组及以上", confidence="中", reason=f"{n} 组轮换：{'；'.join(hits)}")

# ---------- 2. 衔接方式（段间接口） ----------
CONN = ("但是", "然而", "因此", "所以", "于是", "同时", "与此同时", "此外", "而且", "不过", "其中", "这说明", "这意味着")
STOP = set("的一是在了不和有大这那为与就都而及或等这那些个中上下也之其所以因为但是如果并非没有可以可能本文研究")


def content(s: str) -> set[str]:
    return {ch for ch in s if "一" <= ch <= "鿿" and ch not in STOP}


def cohesion_label(c: dict) -> tuple[str, str, str]:
    head = (c.get("next_head") or "").strip()
    prev = (c.get("prev_tail") or "").strip()
    if not prev or not head:
        return ("无法判断", "低", "上下文缺失")
    if head.startswith("关键词") or prev.endswith("关键词") or "关键词：" in prev:
        return ("主题跳转缺少说明", "中", "关键词/版式边界，不是论述接口")
    conn = next((w for w in CONN if head.startswith(w)), None)
    if conn:
        return ("表面有连接词实际关系不清", "低", f"句首连接词「{conn}」，逻辑关系需人工确认")
    ov = content(prev) & content(head)
    if len(ov) >= 2:
        return ("明确承接", "中", f"实词重合 {len(ov)} 个：" + "".join(sorted(ov))[:8])
    if len(ov) == 1:
        return ("有关但转换突然", "低", "仅 1 个实词相接，过渡缺一步")
    return ("主题跳转缺少说明", "中", "实词零重合，话题无明显衔接")


for c in d["cohesion"]:
    lab, conf, why = cohesion_label(c)
    c.update(label=lab, confidence=conf, reason=why)

# 最长连环：连续「明确承接」的接口数
max_run = run = 0
for c in d["cohesion"]:
    if c["label"] == "明确承接":
        run += 1
        max_run = max(max_run, run)
    else:
        run = 0

# ---------- 3. 冒号分类 ----------
ASSERT = ("是", "在于", "取决于", "意味着", "说明", "表明", "证明", "构成", "变成")
SPEECH = ("说", "表示", "写道", "提出", "宣布", "指出", "认为")


def judge_colon(c: dict) -> tuple[str, str, str]:
    before = (c.get("colon_before") or "").strip()
    after = (c.get("colon_after") or "").strip()
    sent = (c.get("sentence") or "").strip()
    if re.search(r"(说|表示|写道|提出|宣布|指出|认为)$", before):
        return "引语或人物发言", "高", "冒号前为发言引出语"
    if not before:
        return "版式元数据", "中", "冒号前为空（列表/表格行）"
    if re.search(r"^\d{1,2}:\d{2}", sent) or re.match(r"^[A-Za-z0-9\-]{2,}：$", before):
        return "版式元数据", "中", "时间戳/编号"
    # 结论提示：冒号前是完整判断句（有论断谓语），冒号后展开
    if re.search(r"第[一二三四五]种|第[一二三四五]类", before):
        return "定义或解释", "中", "列举式分类标记，冒号后为事例说明"
    if re.search(r"[A-Z][（(]|（[^）]{2,12}）$", before) or before.endswith(("两个量", "如下三项")):
        return "定义或解释", "中", "术语后给出定义/操作化说明"
    if any(v in before for v in ASSERT) and len(before) >= 12 and not before.endswith(("下", "如下", "三点", "几点")):
        return "结论提示", "中", "冒号前含论断谓语，冒号后展开论证"
    if before.endswith(("如下", "下", "三点", "几点", "三个方面")) or len(before) <= 6:
        return "空转提示", "中", "冒号前为空洞宣布（已否决项，不改）"
    if len(before) <= 14 and ("指" in after[:6] or "即" in after[:6] or "指的是" in after[:8]):
        return "定义或解释", "中", "术语后给定义"
    return "其他正文冒号", "低", "不属于上述各类的默认落点"


for c in d["colon"]:
    lab, conf, why = judge_colon(c)
    c.update(label=lab, confidence=conf, reason=why)

colon_total = len(d["colon"])
colon_conc = sum(1 for c in d["colon"] if c["label"] == "结论提示")

# ---------- 4. 高度同构三连 ----------
def iso_label(c: dict) -> tuple[str, str, str]:
    sents = c.get("sents") or []
    if len(sents) < 3:
        return "无法判断", "低", "句数不足"
    heads = [s[:8] for s in sents]
    # 骨架复刻粗判：句首 6 字结构相同或三句长度接近且都以同一连接/数量词起
    same_start = len({h[:4] for h in heads}) == 1
    close_len = max(len(s) for s in sents) - min(len(s) for s in sents) <= 6
    if same_start and close_len:
        return "高度同构", "中", "三句句首 4 字相同且长度接近"
    if close_len:
        return "部分同构", "低", "三句长度接近但句首不同"
    return "不同构", "中", "句首与长度均不相似"


for c in d["iso3"]:
    lab, conf, why = iso_label(c)
    c.update(label=lab, confidence=conf, reason=why)

iso_high = sum(1 for c in d["iso3"] if c["label"] == "高度同构")

# ---------- 汇总 ----------
paras = len(d["rename"]) or 1
n_ren2 = sum(1 for c in d["rename"] if c["label"] in ("2组", "3组及以上"))
summary = {
    "paragraphs": paras,
    "rename_groups_per_para": round(sum({"0组": 0, "1组": 1, "2组": 2, "3组及以上": 3, "无法判断": 0}.get(c["label"], 0) for c in d["rename"]) / paras, 3),
    "rename_ge2_paras": n_ren2,
    "cohesion_interfaces": len(d["cohesion"]),
    "cohesion_max_run": max_run,
    "cohesion_connective_suspect": sum(1 for c in d["cohesion"] if c["label"] == "表面有连接词实际关系不清"),
    "colon_total": colon_total,
    "colon_conclusion": colon_conc,
    "colon_conclusion_share": round(colon_conc / colon_total, 4) if colon_total else 0,
    "iso3_total": len(d["iso3"]),
    "iso3_high": iso_high,
}
json.dump(d, OUT.open("w", encoding="utf-8"), ensure_ascii=False, indent=1)
json.dump(summary, (OUT.with_name("semantic_summary.json")).open("w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(json.dumps(summary, ensure_ascii=False, indent=1))
print("\n== 重命名 ≥2 组段落 ==")
for c in d["rename"]:
    if c["label"] in ("2组", "3组及以上"):
        print(c["line"], c["label"], c["reason"])
print("\n== 结论提示冒号 ==")
for c in d["colon"]:
    if c["label"] == "结论提示":
        print(c["line"], "|", (c.get("colon_before") or "")[:40])
print("\n== 同构三连候选 ==")
for c in d["iso3"]:
    print(c["line"], c["label"], "|", " ／ ".join(s[:22] for s in c.get("sents", []))[:110])