# -*- coding: utf-8 -*-
"""修复 run_log：上一行（R-081）末尾遗留 '%s' 且无换行，导致 R-082 粘在同一行。
本脚本把 '论文 md。%s | 2026-11-25 | validation | task-37' 改为 '论文 md。\nR-082 | 2026-11-25 | validation | task-37'。
幂等：已修则跳过。"""
import re
from pathlib import Path

LOG = Path(__file__).resolve().parents[2] / "04_运行日志" / "run_log.md"
t = LOG.read_text(encoding="utf-8")
BAD = "论文 md。%s | 2026-11-25 | validation | task-37"
GOOD = "论文 md。\nR-082 | 2026-11-25 | validation | task-37"
if BAD in t:
    t = t.replace(BAD, GOOD)
    LOG.write_text(t, encoding="utf-8")
    print("fixed")
else:
    print("no change needed")

t = LOG.read_text(encoding="utf-8")
print("R-082 at line start:", len(re.findall(r"^R-082\s*\|", t, flags=re.M)),
      "| any R-082:", t.count("R-082"),
      "| entries:", len(re.findall(r"^R-\d{3}\s*\|", t, flags=re.M)))