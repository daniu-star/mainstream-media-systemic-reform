"""通过本地代理调用 DeepSeek v4 Pro（Anthropic 消息格式），用于中文论文的语体重写。

用法：
    from llm_write import rewrite
    out = rewrite(section_text, section_name="引言")

设计要点：
- 端点取 ANTHROPIC_BASE_URL，路径 /v1/messages，模型 deepseek/deepseek-v4-pro。
- 每次调用把原始文本、提示词、返回文本与参数落盘到 _tmp/llm_cache/，便于复算与审计。
- 温度 0.45，避免过度自由改写；max_tokens 按原文长度放大。
"""
from __future__ import annotations

import hashlib
import json
import os
import time
import urllib.request
from pathlib import Path

BASE = os.environ.get("ANTHROPIC_BASE_URL", "").rstrip("/")
MODEL = "deepseek/deepseek-v4-pro"
CACHE = Path(__file__).resolve().parents[1] / "_tmp" / "llm_cache"

SYSTEM = """你是一位中文社科学术期刊的资深编辑，长期处理新闻传播学与组织研究稿件。你的任务是按给定规则重写论文段落，使其读起来像一位成熟学者用汉语自然写出的文字，而不是机器拼接的句子。你只输出改写后的正文，不写任何说明、注释、标题或代码块。"""

RULES = """重写规则，逐条遵守：
1 保留原文的全部事实、数字、年份、机构名、专名与引文，一个字都不许改，也不许新增任何事实或数字。
2 句子要连贯，后一句从上文留下的成分接着说，段与段之间靠材料推进，不用「此外」「然而」「值得注意的是」这类路标词。
3 不要出现「第一、第二、第三」「首先、其次、再者」「其一、其二」这类断裂式序数。
4 不要使用冒号、破折号；括号只允许用于文献引用，形式为（作者，年份）。
5 不要写「不是……而是……」「不是……不是……是……」这类先否定再肯定的防御性句式。
6 不要写「还有待研究」「有待进一步检验」「不能直接概括」「难以一概而论」这类自我限定的话。
7 尽量不用被动句与倒装句，按中文正向的主谓宾顺序写。
8 不用「深刻」「前所未有」「极大」「赋能」「抓手」「闭环」这类没有事实支撑的词。
9 句长要有变化，允许长句，但不要堆砌定语；一句只表达一层意思。
10 不得改动段落数量，不得合并或拆分段落，不得新增小标题。"""


def _post(payload: dict, timeout: int = 900) -> dict:
    req = urllib.request.Request(
        BASE + "/v1/messages",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "anthropic-version": "2023-06-01",
            "x-api-key": os.environ.get("ANTHROPIC_API_KEY", ""),
            "Authorization": "Bearer local",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def rewrite(text: str, section_name: str, extra: str = "", temperature: float = 0.45, timeout: int = 900) -> str:
    prompt = f"{RULES}\n11 本节标题为「{section_name}」，只重写正文，不要输出标题。\n{extra}\n\n原文如下：\n\n{text}\n\n请输出重写后的正文。"
    payload = {
        "model": MODEL,
        "max_tokens": 16000 if len(text) > 2000 else 8000,
        "temperature": temperature,
        "system": SYSTEM,
        "messages": [{"role": "user", "content": prompt}],
    }
    CACHE.mkdir(parents=True, exist_ok=True)
    key = hashlib.sha256((section_name + text + extra + str(temperature)).encode("utf-8")).hexdigest()[:16]
    t0 = time.time()
    data = _post(payload, timeout=timeout)
    out = "".join(block.get("text", "") for block in data.get("content", []))
    rec = {
        "section": section_name,
        "key": key,
        "model": data.get("model"),
        "usage": data.get("usage"),
        "seconds": round(time.time() - t0, 1),
        "temperature": temperature,
        "extra": extra,
        "input": text,
        "output": out,
    }
    (CACHE / f"{section_name}_{key}.json").write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")
    return out.strip()


if __name__ == "__main__":
    import sys

    src = Path(sys.argv[1])
    name = src.stem
    print(rewrite(src.read_text(encoding="utf-8"), name))
