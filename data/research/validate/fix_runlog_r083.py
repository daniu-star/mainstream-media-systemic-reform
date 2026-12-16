# -*- coding: utf-8 -*-
"""修复收尾日志：上一脚本漏了 % rid 代入，写入的是字面 '%s'；本脚本把它替换为 R-083。"""
import re
from pathlib import Path

LOG = Path(__file__).resolve().parents[2] / "04_运行日志" / "run_log.md"
t = LOG.read_text(encoding="utf-8")
ids = [int(m) for m in re.findall(r"^R-(\d{3})\s*\|", t, flags=re.M)]
print("existing ids:", len(ids), "max:", max(ids))
bad = "%s | 2026-11-25 | validation | task-37 收尾（v4 终判）"
rid = "R-%03d" % (max(ids) + 1)
good = rid + " | 2026-11-25 | validation | task-37 收尾（v4 终判）"
if rid in t:
    print("already ok:", rid)
elif bad in t:
    t = t.replace(bad, good, 1)
    LOG.write_text(t, encoding="utf-8")
    print("fixed ->", rid)
else:
    print("pattern not found")

t = LOG.read_text(encoding="utf-8")
print("at line start:", len(re.findall(r"^R-\d{3}\s*\|", t, flags=re.M)),
      "| closing entry:", t.count("task-37 收尾（v4 终判）"),
      "| literal %s left:", t.count("%s | 2026-11-25"))
ids = [int(m) for m in re.findall(r"^R-(\d{3})\s*\|", t, flags=re.M)]
print("max id now:", max(ids), "| dup ids:", [i for i in set(ids) if ids.count(i) > 1])