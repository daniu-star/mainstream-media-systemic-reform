# -*- coding: utf-8 -*-
"""追加 task-37 收尾运行日志（幂等：动态取当前最大 R-### + 1；写前确保文件以换行结尾）。"""
import re
from pathlib import Path

LOG = Path(__file__).resolve().parents[2] / "04_运行日志" / "run_log.md"
text = LOG.read_text(encoding="utf-8")
ids = [int(m) for m in re.findall(r"^R-(\d{3})\s*\|", text, flags=re.M)]
rid = "R-%03d" % (max(ids) + 1)

entry = (
    "%s | 2026-11-25 | validation | task-37 收尾（v4 终判） | "
    "论文侧已把附录 B 的「57 条 claim」改为生成器动态读取并重拼为「63 条 claim，18 列」后，重跑 build_g3_reconcile_v4.py："
    "条目 336，match 204 / resolved 27 / superseded 105 / mismatch 0 / policy_violation 0 / untraceable 0，problems 0；"
    "数字 token 561（实质 452）未覆盖 0；账本 63 条中 58 条被正文引用、正文数字缺 claim 0 条；图表核对 5/5 通过。"
    "报告的 §7 复算指引补入两条口径固定：①事件账本层级/形态交叉须两跳 events→p2_pool→media_map（直连 filtered 因 11 个 publication_id 缺席漏 12 条，层级错得 114/18/18 而非 120/21/21）；"
    "②p2_pool 无 level/media_type 列必须 join media_map，事件年取 substr(event_date,1,4)。终判可放行。 | "
    "输入：outputs/paper_v2/论文全文_v2.md（重拼后，63 条 claim 表述）；outputs/staged 各 parquet；F1—F5 产物 | "
    "输出：g3_reconcile_v4.json、g3_reconcile_v4.md（7,399 字符）、render_g3_reconcile_v4.py 修订 | "
    "结论：v4 终判 mismatch 0 / policy 0 / untraceable 0 / problems []，可放行；账本 63 条；pytest tests 151 passed；未改论文、未改 config。\n"
)
if not text.endswith("\n"):
    with LOG.open("a", encoding="utf-8") as f:
        f.write("\n")
with LOG.open("a", encoding="utf-8") as f:
    f.write(entry)

back = LOG.read_text(encoding="utf-8")
print("appended", rid,
      "| at line start:", len(re.findall(r"^%s\s*\|" % rid, back, flags=re.M)),
      "| any:", back.count(rid),
      "| entries:", len(re.findall(r"^R-\d{3}\s*\|", back, flags=re.M)))