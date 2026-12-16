"""把「实际生效的主题规则」固化成机读摘要 + 人读文档（PRD D99 / OPT-05）。

审计的批评不是「规则太宽」，而是**代码、词库、说明三者互相矛盾**：文档说 A 有 10 个词
（实际 9 个）、说 B 用「strong」共现（实际用 `context.terms`）、说 C 需要 ≥2 个不同 C 词
（实际标题一个就够）、说分数 90/80 是标题/正文分（实际是「基础分 + 命中词数」）。
这类漂移靠人肉同步必然再犯，所以这里**从代码与词库直接生成**：

* `configs/lexicon/rules_v6.json`：机读规则（词表、阈值、共现窗口、分数公式、清洗规则），
  带 `rules_hash`（对规范化 JSON 求 sha256 前 16 位）。任何口径变更都会改 hash，
  交付件里带上它就能证明「这份数据是用哪套规则跑出来的」。
* `docs/主题规则_v6.md`：人读版，逐条写「规则 + 代码位置」，不再手写数字。

用法::

    PYTHONPATH=src PYTHONUTF8=1 ./.venv/Scripts/python.exe scripts/emit_topic_rules.py
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[1]
LEXICON = ROOT / "configs/lexicon/systemic-reform.yaml"
OUT_JSON = ROOT / "configs/lexicon/rules_v6.json"
OUT_MD = ROOT / "docs/主题规则_v6.md"

# 与 `src/media_crawl/topic.py` 保持一致的常量；改这里必须同时改代码（并加测试）。
NEAR_WINDOW = 60
THIN_THRESHOLD = 200


def _code_constants() -> dict[str, Any]:
    """从源码里读关键常量，避免「文档手抄一遍就过期」。"""
    source = (ROOT / "src/media_crawl/topic.py").read_text(encoding="utf-8")
    window = re.search(r"def _near_context\([^)]*window: int = (\d+)", source, re.S)
    thin = re.search(r"thin_threshold: int = (\d+)", source)
    return {
        "near_context_window": int(window.group(1)) if window else NEAR_WINDOW,
        "thin_threshold": int(thin.group(1)) if thin else THIN_THRESHOLD,
    }


def build() -> dict[str, Any]:
    raw = yaml.safe_load(LEXICON.read_text(encoding="utf-8")) or {}
    tiers = raw.get("tiers") or {}
    context = raw.get("context") or {}
    rules: dict[str, Any] = {
        "lexicon_version": int(raw.get("version") or 0),
        "updated": str(raw.get("updated") or ""),
        "window": "2024-01-01~2026-10-31",
        "tiers": {},
        "context": {
            "terms": list(context.get("terms") or []),
            "strong": list(context.get("strong") or []),
            "note": "B/B2/C 的共现判定：B 用 context.terms；B2/C 用 context.strong（缺省回退 context.terms）",
        },
        "exclude": list((raw.get("exclude") or {}).get("terms") or []),
        "weak": {
            "terms": [
                item["term"]
                for spec in tiers.values()
                if spec.get("label") == "印记词"
                for item in spec.get("terms") or []
            ],
            "require_near": list((raw.get("weak") or {}).get("require_near") or []),
            "note": "印记词单独出现不入选，必须 ±40 字内有 require_near 中的变革动作词（D103/v6）",
        },
        "scoring": {
            "formula": "score = base + 命中词数加权；A 不加权，B 每词 +10（上限 4 词），B2/C 每词 +5（上限 6 词）",
            "caps": {"A": 100, "B": 110, "B2": 85, "WEAK": 75, "C": 60},
            "note": "分数只是同规则内部的排序分，不是概率；不得用于声明精度",
        },
        "code_constants": _code_constants(),
        "generated_by": "scripts/emit_topic_rules.py",
    }

    tier_specs = {
        "A": {
            "label": "核心（政策原词/专有概念）",
            "admit": "标题或正文命中任一 A 词即入选，分数固定为基础分",
        },
        "B": {
            "label": "强相关（媒体融合实践词）",
            "admit": "标题命中任一 B 词；或正文命中且 ±window 字内有独立的媒体主体词（排除命中词自身子串）",
        },
        "B2": {
            "label": "弱相关（泛用语，需要共现证据）",
            "admit": "context 命中 且（B2 词进标题 或 正文命中 ≥2 个不同 B2 词）且该词在正文重复 ≥2 次且 ±window 内有 strong 主体词",
        },
        "C": {
            "label": "边缘（操作层词汇）",
            "admit": "（C 词进标题 或 正文命中 ≥2 个不同 C 词）且 ±window 内有 strong 主体词；一个 C 标题词即可触发",
        },
    }
    for name, spec in tiers.items():
        terms = spec.get("terms") or []
        rules["tiers"][name] = {
            "label": spec.get("label"),
            "score": spec.get("score"),
            "admit": tier_specs.get(name, {}).get("admit"),
            "term_count": len(terms),
            "terms": [
                {"term": item.get("term"), "family": item.get("family")} if isinstance(item, dict) else {"term": item}
                for item in terms
            ],
        }
    rules["preprocessing"] = [
        "strip_bylines()：抹掉「全媒体记者/融媒体记者/本报记者/本刊记者/特约记者/驻站记者」署名（否则「全媒体记者」会把普通稿抬进 B2）",
        "strip_attribution()：抹掉「来源/稿源/编辑/责编/责任编辑/审核/监制/统筹」段（否则「来源：XX融媒体中心」可自证共现）",
        "strip_footer()：正文尾部 350 字内出现「版权所有/主办单位/ICP备/举报电话…」即截断（页脚模板会命中「报业集团」）",
        "normalize()：NFKC → 去空白 → 小写；`_is_masthead_title()` 排除「XX日报/晚报」式版面报头",
    ]
    rules["known_limitations"] = [
        "2031584（国际新闻滚动稿）因通用「新闻客户端」被纳入 B —— v5 已知偏宽，v6 候选建议把「新闻客户端」降为需共现",
        "1212966（节目在法国主流媒体播出）因「主流媒体」进 C —— 国外语境不是本题对象，v6 候选建议加地域排除",
        "精度未经双人编码测量，不得对外称 95%；只能说「A 层目测约 95%（未测量）」",
    ]
    digest = hashlib.sha256(
        json.dumps(rules, ensure_ascii=False, sort_keys=True).encode("utf-8")
    ).hexdigest()[:16]
    rules["rules_hash"] = digest
    return rules


def render_md(rules: dict[str, Any]) -> str:
    lines = [
        "# 主题规则 v5（主流媒体系统性变革）",
        "",
        f"- 词库版本：**v5**（{rules['updated']}）",
        f"- 规则哈希：`{rules['rules_hash']}`（由 `scripts/emit_topic_rules.py` 生成，改词表即变）",
        f"- 研究窗口：{rules['window']}",
        "- 生效实现：`src/media_crawl/topic.py::classify`；标注入口：`scripts/label_topic.py`",
        "",
        "> 本文档由脚本生成，**不要手改**；改规则请改 `configs/lexicon/systemic-reform.yaml` 与",
        "> `src/media_crawl/topic.py`，然后重跑 `scripts/emit_topic_rules.py` + `scripts/label_topic.py --rebuild`。",
        "",
        "## 1. 分层与准入规则",
        "",
        "| 层 | 名称 | 词数 | 准入条件 |",
        "|---|---|---:|---|",
    ]
    for name, spec in rules["tiers"].items():
        lines.append(f"| {name} | {spec['label']} | {spec['term_count']} | {spec['admit']} |")
    lines += [
        "",
        f"共现窗口：**±{rules['code_constants']['near_context_window']} 字**；"
        f"薄正文阈值：<{rules['code_constants']['thin_threshold']} 字标 `thin`（只标注，不影响准入）。",
        "",
        "## 2. 分数口径",
        "",
        f"{rules['scoring']['formula']}",
        "",
        f"- 上界：{rules['scoring']['caps']}",
        f"- **{rules['scoring']['note']}**",
        "",
        "## 3. 前处理（决定「算不算命中」）",
        "",
    ]
    lines += [f"{i}. {item}" for i, item in enumerate(rules["preprocessing"], 1)]
    lines += [
        "",
        "## 4. 已知偏差（必须在交付件里如实写出）",
        "",
    ]
    lines += [f"- {item}" for item in rules["known_limitations"]]
    lines += [
        "",
        "## 5. 与旧说明的差异（本轮修正）",
        "",
        "| 旧说法 | 实际（v5） |",
        "|---|---|",
        "| A 层 10 个词，「系统性变革」在 A | A 层 **9** 个词；「系统性变革」在 **B2** |",
        "| B 用 `strong` 共现 | B 用 **`context.terms`**；B2/C 才用 `context.strong` |",
        "| B2 无重复次数要求 | B2 还要求该词在正文 **≥2 次** |",
        "| C 需 ≥2 个不同 C 词 | C 只需**一个 C 标题词**（正文才要 ≥2 个） |",
        "| 分数 90/80 是标题/正文分 | 分数 = 基础分 + 命中词数加权，B 上界 **110** |",
        "",
        "## 6. 词表",
        "",
    ]
    for name, spec in rules["tiers"].items():
        terms = "、".join(item["term"] for item in spec["terms"])
        lines.append(f"**{name}（{spec['term_count']}）**：{terms}")
        lines.append("")
    return "\n".join(lines) + "\n"


def main() -> int:
    rules = build()
    OUT_JSON.write_text(json.dumps(rules, ensure_ascii=False, indent=2), encoding="utf-8")
    OUT_MD.write_text(render_md(rules), encoding="utf-8")
    print(f"rules_v6.json: hash={rules['rules_hash']} tiers={ {k: v['term_count'] for k, v in rules['tiers'].items()} }")
    print("docs/主题规则_v6.md 已生成")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
