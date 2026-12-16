# -*- coding: utf-8 -*-
"""追加 task-37 运行日志（幂等：按当前最大 R-### + 1，已存在同内容则跳过）。"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LOG = ROOT / "04_运行日志" / "run_log.md"
text = LOG.read_text(encoding="utf-8")
ids = [int(m) for m in re.findall(r"^R-(\d{3})\s*\|", text, flags=re.M)]
nxt = max(ids) + 1
rid = "R-%03d" % nxt
if re.search(r"^%s\s*\|" % rid, text, flags=re.M):
    raise SystemExit("id exists: " + rid)

entry = (
    "%s | 2026-11-25 | validation | task-37（P7-A 事前变量分类：补账 + v4 对账） | "
    "①补 6 条「事前变量分类」DATA claim（C-DATA-28…33）：用 duckdb/pandas 从产物独立复算，6/6 与任务书建议值相符；"
    "关键口径两点，事件账本的层级/形态/发布年必须两跳 events→p2_pool→media_map（直连 filtered 有 11 个 publication_id 缺席、漏 12 条），"
    "p2_pool 本身无 level/media_type 列须 join media_map；②账本重跑 63 条（DATA 24/F1 7/F2 11/F3 5/F4 8/F5 8；confirmed 34/exploratory 11/limited 18/pending 0），"
    "自检 rows 63 / compared 62 / mismatches 0；③新建 build_g3_reconcile_v4.py 对论文 v2 全篇对账（312 行、正文 152 行、26,844 字符），"
    "按 paper_value 内容锚定、新增 superseded 桶（v1 表述在 v2 重排后不逐字出现，105 条）；"
    "④结果：条目 336，match 204 / resolved 26 / superseded 105 / mismatch 1 / policy_violation 0 / untraceable 0；"
    "数字 token 561（实质 452）未覆盖 0；账本 63 条中 58 条被正文引用、正文数字缺 claim 0 条；图表核对 5/5 通过；"
    "唯一 mismatch 为附录 B「57 条 claim」应为「63 条 claim」（只给改法、未改论文）。 | "
    "输入：outputs/paper_v2/论文全文_v2.md；staged/{panel/media_map,filtered,projects,aliases,events,panel/eligible_org_panel}.parquet；"
    "extract/p2_pool.parquet；audit/manifest_staged.json；F1/f1_items_agg.parquet、F1/f1_effects.json；F2/events_v2_summary.json；"
    "F3/paths.json；F4、F5 产物；outputs/paper/figures/*.csv；04_运行日志/gate_G1.md、gate_G2.md | "
    "输出：outputs/validate/claim_ledger.csv（63 行）、claim_ledger_check.md、build_g3_reconcile_v4.py、g3_reconcile_v4.json、"
    "render_g3_reconcile_v4.py、g3_reconcile_v4.md；build_claim_ledger.py 与 check_claim_ledger.py 扩展 | "
    "结论：v4 判定「需修 1 处后放行」——除附录 B claim 计数（57→63）外全部一致；pytest tests 151 passed；"
    "6 条新 claim 复算与任务书建议值 6/6 相符；未改论文、未改 config、未写他人写入域。\n"
)
with LOG.open("a", encoding="utf-8") as f:
    f.write(entry)

back = LOG.read_text(encoding="utf-8")
print("appended", rid, "| occurrences:", len(re.findall(r"^%s\s*\|" % rid, back, flags=re.M)),
      "| total entries:", len(re.findall(r"^R-\d{3}\s*\|", back, flags=re.M)))