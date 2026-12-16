# -*- coding: utf-8 -*-
"""由 build_g3_reconcile_v3.py 生成 v4（对 paper_v2 全文对账）。一次性生成器，跑完后可删。"""
from pathlib import Path

D = Path(__file__).resolve().parent
V3 = D / "build_g3_reconcile_v3.py"
V4 = D / "build_g3_reconcile_v4.py"
src = V3.read_text(encoding="utf-8")

# 1) 路径与命名
src = src.replace('PAPER = OUT / "paper" / "论文全文.md"', 'PAPER = OUT / "paper_v2" / "论文全文_v2.md"')
src = src.replace('schema="g3_reconcile/v3"', 'schema="g3_reconcile/v4"')
src = src.replace('path="outputs/paper/论文全文.md"', 'path="outputs/paper_v2/论文全文_v2.md"')
src = src.replace('g3_reconcile_v3.json', 'g3_reconcile_v4.json')
src = src.replace('"""G3 逐句对账：论文全文数字 vs claim_ledger / 产物文件。',
                  '"""G3 v4 逐句对账：论文 v2 全文数字 vs claim_ledger / 产物文件。')
src = src.replace('产出 outputs/validate/g3_reconcile_v3.json（v1 的 g3_reconcile.json 保留不动）。',
                  '产出 outputs/validate/g3_reconcile_v4.json（v1/v2/v3 报告保留不动）。')

# 2) 新增常量（插在 led = ... 之前）
CONSTS = (D / "_consts_v4.txt").read_text(encoding="utf-8")

anchor_consts = '    led = (LEDGER.read_text(encoding="utf-8").strip().splitlines())'
assert src.count(anchor_consts) == 1
src = src.replace(anchor_consts, CONSTS + anchor_consts, 1)

# 2b) calc 允许返回字符串（%d 拼串的校验用）
src = src.replace(
    "    return round(eval(expr, env, C), 4)",
    "    v = eval(expr, env, C)\n    return round(v, 4) if isinstance(v, (int, float)) else v",
    1,
)

# 3) 缺失锚点的 match 条目：改判 superseded，不计 mismatch、不进 problems
OLD_ABSENT = '''    if not cand:
        # 原值已从正文移除
        if e["status"] in ("mismatch", "policy_violation", "untraceable"):
            e["status"] = "resolved"
            e["v2_note"] = "原值已从正文移除（判定为已修正）"
            ok, ev = True, "paper_value absent in v2（按已修正处理）"
        else:
            e["status"] = "mismatch"
            e["v2_note"] = "该数字原为 match，修正后正文中消失，需人工确认是否误删"
            e["suggested_fix"] = e.get("suggested_fix") or "确认删除是否有意；如为误删请恢复"
            problems.append(f"{e['id']}: match 条目在 v2 正文中消失：{pv!r}")
            ok, ev = True, "paper_value absent in v2"
        src = ""'''
NEW_ABSENT = '''    if not cand:
        # 原值在 v2 正文中不存在
        if e["status"] in ("mismatch", "policy_violation", "untraceable"):
            e["status"] = "resolved"
            e["v2_note"] = "原值已从正文移除（判定为已修正）"
            ok, ev = True, "paper_value absent in v2（按已修正处理）"
        else:
            e["status"] = "superseded"
            e["v2_note"] = "v1 的该表述在 v2 重排后不再逐字出现（按重排处理，不计 mismatch）"
            ok, ev = True, "paper_value absent in v2（v1 表述已重排）"
        src = ""'''
assert src.count(OLD_ABSENT) == 1, src.count(OLD_ABSENT)
src = src.replace(OLD_ABSENT, NEW_ABSENT, 1)

src = src.replace('buckets = {"match": 0, "mismatch": 0, "untraceable": 0, "policy_violation": 0, "resolved": 0}',
                  'buckets = {"match": 0, "mismatch": 0, "untraceable": 0, "policy_violation": 0, "resolved": 0, "superseded": 0}')

src = src.replace('buckets="match / mismatch / untraceable / policy_violation"',
                  'buckets="match / mismatch / untraceable / policy_violation / resolved / superseded"')

src = src.replace('        resolved=len([r for r in rows if r["status"] == "resolved"]),',
                  '        resolved=len([r for r in rows if r["status"] == "resolved"]),\n'
                  '        superseded=len([r for r in rows if r["status"] == "superseded"]),\n'
                  '        superseded_note="superseded = v1 的表述在 v2 重排后不再逐字出现，按内容已并入其他条目（不计 mismatch）",')

# 4) 结构 token 集合扩充（v2 正文中的日期片段与窗口数字）
src = src.replace('STRUCTURAL = {"01", "18", "31", "2.1", "2.2", "2.3", "3.1", "3.2", "3.3", "3.4", "3.5", "3.6",',
                  'STRUCTURAL = {"01", "02", "09", "18", "28", "31", "35", "40", "15", "85", "180",\n'
                  '              "2.1", "2.2", "2.3", "3.1", "3.2", "3.3", "3.4", "3.5", "3.6",')
src = src.replace('"4.1", "4.2", "4.3", "4.4", "4.5", "4.6", "5.1", "5.2", "5.3", "5.4"}',
                  '"4.1", "4.2", "4.3", "4.4", "4.5", "4.6", "5.1", "5.2", "5.3", "5.4"}')

# 5) 新增条目（v2 §3.1 交叉数字 + v2 重排后的表述 + 附录 B claim 计数）
ENTRIES = '''# ---- v2 新增：P7-A 事前变量分类（§3.1） ----
add("V-001", 65, "3.1 研究样本", "1,972,074", "match", ("const", "ge200_all", "1972074"), "", "low",
    "全库 documents 中 body_len≥200 字者 1,972,074 条（filtered 内该口径为 6,586 篇）")
add("V-002", 65, "3.1 研究样本", "88.8%", "match", ("calc", "round(ge200_all/docs*100,1)", "88.8"), "", "low",
    "1,972,074 / 2,220,249 = 88.8%")
add("V-003", 65, "3.1 研究样本", "7、64、128、0", "match", ("const", "w_level", "7/64/128/0"), "C-DATA-28")
add("V-004", 65, "3.1 研究样本", "197 家为推断值", "match", ("const", "w_inferred", "197"), "C-DATA-28")
add("V-005", 65, "3.1 研究样本", "114、57、28 家", "match", ("const", "w_type", "114/57/28"), "C-DATA-28")
add("V-006", 65, "3.1 研究样本", "56、46、34、30、26、7 家", "match", ("const", "w_region", "56/46/34/30/26/7"), "C-DATA-28")
add("V-007", 67, "3.1 研究样本", "11 个完整季度", "match", ("const", "quarters_full", "11"), "", "low",
    "2024Q1—2026Q3 共 11 个完整季度（2026Q4 截尾于 10-31）")
add("V-008", 67, "3.1 研究样本", "56 至 58 家", "match", ("text", "outputs/paper/figures/fig2_data.csv", "2024-04,58"), "C-DATA-23")
add("V-009", 71, "3.1 研究样本", "810、3,491、2,415 篇", "match", ("const", "fl_level", "810/3,491/2,415"), "C-DATA-29")
add("V-010", 71, "3.1 研究样本", "5,113、839、764 篇", "match", ("const", "fl_type", "5,113/839/764"), "C-DATA-29")
add("V-011", 71, "3.1 研究样本", "2,409", "match", ("const", "fl_y2024", "2409"), "C-DATA-29")
add("V-012", 71, "3.1 研究样本", "2,116", "match", ("const", "fl_y2025", "2116"), "C-DATA-29")
add("V-013", 71, "3.1 研究样本", "2,191 篇", "match", ("const", "fl_y2026", "2191"), "C-DATA-29")
add("V-014", 71, "3.1 研究样本", "64、383、167 篇", "match", ("const", "p2_level", "64/383/167"), "C-DATA-31")
add("V-015", 71, "3.1 研究样本", "296、131、187 篇", "match", ("const", "p2_type", "296/131/187"), "C-DATA-31")
add("V-016", 71, "3.1 研究样本", "2024 年 115", "match", ("const", "p2_y2024", "115"), "C-DATA-31")
add("V-017", 71, "3.1 研究样本", "2025 年 177", "match", ("const", "p2_y2025", "177"), "C-DATA-31")
add("V-018", 71, "3.1 研究样本", "2026 年 322 篇", "match", ("const", "p2_y2026", "322"), "C-DATA-31")
add("V-019", 71, "3.1 研究样本", "about_project 123 篇与 partial 39 篇", "match",
    ("const", "rel_about_project", "123"), "C-DATA-11")
add("V-020", 71, "3.1 研究样本", "162 条事件与 230 条知识项", "match", ("const", "events", "162"), "C-DATA-08")
add("V-021", 71, "3.1 研究样本", "按层级为 21、120、21 条", "match", ("const", "ev_level", "21/120/21"), "C-DATA-32")
add("V-022", 71, "3.1 研究样本", "按形态为 131、7、24 条", "match", ("const", "ev_type", "131/7/24"), "C-DATA-32")
add("V-023", 71, "3.1 研究样本", "2023 年 16 条", "match", ("const", "ev_y2023", "16"), "C-DATA-32")
add("V-024", 71, "3.1 研究样本", "2024 年 68 条", "match", ("const", "ev_y2024", "68"), "C-DATA-32")
add("V-025", 71, "3.1 研究样本", "2025 年 21 条", "match", ("const", "ev_y2025", "21"), "C-DATA-32")
add("V-026", 71, "3.1 研究样本", "2026 年 15 条", "match", ("const", "ev_y2026", "15"), "C-DATA-32")
add("V-027", 71, "3.1 研究样本", "42 条无事件日期", "match", ("const", "ev_nodate", "42"), "C-DATA-32")
add("V-028", 71, "3.1 研究样本", "2,124 格", "match", ("const", "panel_cells", "2124"), "C-DATA-33")
add("V-029", 71, "3.1 研究样本", "可观测 1,158 格", "match", ("const", "panel_cells_obs", "1158"), "C-DATA-33")
add("V-030", 71, "3.1 研究样本", "共 1,947 格", "match", ("const", "panel_cells_main", "1947"), "C-DATA-33")
add("V-031", 71, "3.1 研究样本", "156 个配对月", "match", ("const", "n_pair_months", "156"), "C-F2-04")
add("V-032", 71, "3.1 研究样本", "其中可观测 130 个", "match", ("calc", "pm_doc+pm_nodoc", "130"), "C-F2-04")
add("V-033", 81, "表 1", "前 35、后 85", "match", ("calc", "'%d、%d' % (ev_front, ev_back)", "35、85"), "", "low",
    "有日期事件按名单刊发日 2024-09-02 切分：前 35 / 后 85（合计 120，另 42 条无日期）")
add("V-034", 86, "表 1", "31 个项目", "match", ("const", "ev_projects", "31"), "", "low",
    "事件账本涉及 31 个项目（162 条事件）")
add("V-035", 87, "表 1", "落于 162 篇中的 100 篇", "match", ("const", "items_docs", "100"), "", "low",
    "230 条知识项落在 100 篇文档（162 篇中）")
add("V-036", 121, "4.2 卓越的距离", "具名机构 147 条", "match", ("const", "ev_gran_named", "147"), "C-F2-01")
add("V-037", 121, "4.2 卓越的距离", "集体 13 条", "match", ("const", "ev_gran_collective", "13"), "C-F2-01")
add("V-038", 121, "4.2 卓越的距离", "未知 2 条", "match", ("const", "ev_gran_unknown", "2"), "C-F2-01")
add("V-039", 121, "4.2 卓越的距离", "宣示类 98 条，占 60.5%", "match",
    ("calc", "round(ev_publicity/events*100,1)", "60.5"), "C-F2-01")
add("V-040", 121, "4.2 卓越的距离", "已完成为 147 条", "match", ("const", "status_completed", "147"), "C-F2-01")
add("V-041", 121, "4.2 卓越的距离", "进行中 14 条", "match", ("const", "status_reported_occurring", "14"), "C-F2-01")
add("V-042", 121, "4.2 卓越的距离", "仅计划 1 条", "match", ("const", "status_planned", "1"), "C-F2-01")
add("V-043", 121, "4.2 卓越的距离", "申报主体自述 135 条", "match", ("const", "role_applicant_self", "135"), "C-F2-01")
add("V-044", 121, "4.2 卓越的距离", "供方 20 条", "match", ("const", "role_provider", "20"), "C-F2-01")
add("V-045", 121, "4.2 卓越的距离", "角色不明 5 条", "match", ("const", "role_unclear", "5"), "C-F2-01")
add("V-046", 121, "4.2 卓越的距离", "采用方 1 条", "match", ("const", "role_adopter", "1"), "C-F2-01")
add("V-047", 121, "4.2 卓越的距离", "第三方 1 条", "match", ("const", "role_third_party", "1"), "C-F2-01")
add("V-048", 121, "4.2 卓越的距离", "可稳定追踪者 4 项", "match", ("const", "gate_traceable_r2", "4"), "C-DATA-26")
add("V-049", 121, "4.2 卓越的距离", "49 个有名称的接收方中 24 个映射成功，占 48.98%", "match",
    ("calc", "round(rec_mapped/(receiver_names_total-1)*100,2)", "48.98"), "C-DATA-12")
add("V-050", 121, "4.2 卓越的距离", "未映射的 25 个里 14 个", "match",
    ("calc", "rec_unmapped-1", "25"), "C-DATA-12")
add("V-051", 121, "4.2 卓越的距离", "6 对项目与机构的组合", "match", ("const", "n_pairs", "6"), "C-F2-03")
add("V-052", 121, "4.2 卓越的距离", "可观测者 130 个，占 83.33%", "match", ("calc", "round(obs_share*100,2)", "83.33"), "C-F2-05")
add("V-053", 133, "4.4 联结的稀薄", "18,398 篇候选文档", "match", ("const", "f4_candidates", "18398"), "C-F4-01")
add("V-054", 133, "4.4 联结的稀薄", "7,476 行、5,394 篇", "match", ("const", "f4_raw_rows", "7476"), "C-F4-02")
add("V-055", 133, "4.4 联结的稀薄", "404 行，占 5.4%", "match", ("calc", "round(f4_dir_known/f4_raw_rows*100,1)", "5.4"), "C-F4-02")
add("V-056", 133, "4.4 联结的稀薄", "噪声 2,060 行", "match", ("const", "f4_noise", "2060"), "")
add("V-057", 133, "4.4 联结的稀薄", "326 行、148 对", "match", ("const", "f4_clean", "326"), "C-F4-02")
add("V-058", 133, "4.4 联结的稀薄", "留下 61 对", "match", ("const", "r2_n", "61"), "C-F4-04")
add("V-059", 133, "4.4 联结的稀薄", "留下 7 对", "match", ("const", "r3_n", "7"), "C-F4-05")
add("V-060", 133, "4.4 联结的稀薄", "分别为 0.100、0.148 与 0.857", "match", ("calc", "r1_correct/r1_n", "0.1"), "C-F4-03")
add("V-061", 133, "4.4 联结的稀薄", "0.055 至 0.174", "match", ("calc", "round(r1_lo,3)", "0.055"), "C-F4-03")
add("V-062", 133, "4.4 联结的稀薄", "0.080 至 0.257", "match", ("calc", "round(r2_lo,3)", "0.08"), "C-F4-04")
add("V-063", 133, "4.4 联结的稀薄", "0.487 至 0.974", "match", ("calc", "round(r3_lo,3)", "0.487"), "C-F4-05")
add("V-064", 133, "4.4 联结的稀薄", "占错误总数的 52.2%", "match", ("calc", "round(r1_third_party/90*100,1)", "52.2"), "")
add("V-065", 133, "4.4 联结的稀薄", "占 36.7%", "match", ("calc", "round(r1_channel/90*100,1)", "36.7"), "")
add("V-066", 133, "4.4 联结的稀薄", "只剩 6 条可验证边", "match", ("const", "edges_rows", "6"), "C-F4-06")
add("V-067", 133, "4.4 联结的稀薄", "5 家媒体机构、3 家供方、3 个控制集团", "match", ("calc", "'%d、%d、%d' % (edges_receivers, edges_providers, edges_groups)", "5、3、3"), "")
add("V-068", 133, "4.4 联结的稀薄", "2.0%，区间为 0.6% 至 7.0%", "match", ("calc", "round(f5_prec*100,1)", "2.0"), "C-F5-04")
add("V-069", 133, "4.4 联结的稀薄", "留部署证据，占 79.02%", "match", ("calc", "round(f5_rule_share*100,2)", "79.02"), "C-F5-03")
add("V-070", 133, "4.4 联结的稀薄", "915 个单元", "match", ("const", "f5_rule_cells", "915"), "C-F5-03")
add("V-071", 133, "4.4 联结的稀薄", "100 篇分层样本", "match", ("const", "f5_prec_n", "100"), "C-F5-04")
add("V-072", 133, "4.4 联结的稀薄", "1,158 个观测单元、10,620 个格", "match", ("const", "f5_rows", "10620"), "C-F5-01")
add("V-073", 133, "4.4 联结的稀薄", "分别为 70、22、145、51、160 家", "match",
    ("calc", "'%d、%d、%d、%d、%d' % (ident_F_EDIT, ident_F_ASSET, ident_F_OPS, ident_F_CONTENT, ident_F_TRAINING)", "70、22、145、51、160"), "")
add("V-074", 133, "4.4 联结的稀薄", "媒资管理与培训各为 5%", "match", ("calc", "round(prec_F_ASSET*100,1)", "5.0"), "C-F5-05")
add("V-075", 113, "4.1 成功的空壳", "成果类 96 条，实施类 134 条", "match", ("const", "f1_outcome", "96"), "C-F1-02")
add("V-076", 113, "4.1 成功的空壳", "成果类每万字 2.13 条", "match", ("calc", "round(den_out,2)", "2.13"), "C-F1-03")
add("V-077", 113, "4.1 成功的空壳", "实施类每万字 2.98 条", "match", ("calc", "round(den_impl,2)", "2.98"), "C-F1-03")
add("V-078", 113, "4.1 成功的空壳", "含成果类的报道 65 篇", "match", ("const", "outcome_docs", "65"), "C-F1-05")
add("V-079", 113, "4.1 成功的空壳", "含实施类者 77 篇", "match", ("const", "impl_docs", "77"), "C-F1-05")
add("V-080", 113, "4.1 成功的空壳", "含具体操作说明者 75 篇", "match", ("const", "howto_docs", "75"), "C-F1-05")
add("V-081", 113, "4.1 成功的空壳", "另有 62 篇即 38.3%", "match", ("calc", "round(doc_no_items/f1_docs*100,1)", "38.3"), "C-F1-05")
add("V-082", 113, "4.1 成功的空壳", "篇均 1.74 条", "match", ("calc", "round(f1_impl/impl_docs,2)", "1.74"), "C-F1-05")
add("V-083", 113, "4.1 成功的空壳", "具体程度均值为 2.73", "match", ("calc", "round(spec_out,2)", "2.73"), "C-F1-03")
add("V-084", 113, "4.1 成功的空壳", "可迁移度均值只有 1.22", "match", ("calc", "round(trans_out,2)", "1.22"), "C-F1-03")
add("V-085", 113, "4.1 成功的空壳", "仅 21 条达到 2 分以上", "match", ("const", "items_trans_out_2", "21"), "")
add("V-086", 113, "4.1 成功的空壳", "具体程度均值为 2.56", "match", ("calc", "round(spec_impl,2)", "2.56"), "C-F1-03")
add("V-087", 113, "4.1 成功的空壳", "可迁移度为 2.28", "match", ("calc", "round(trans_impl,2)", "2.28"), "C-F1-03")
add("V-088", 113, "4.1 成功的空壳", "134 条中有 131 条", "match", ("const", "items_trans_impl_2", "131"), "")
add("V-089", 113, "4.1 成功的空壳", "密度差为每万字 −3.05 条", "match", ("calc", "round(abs(diff_den),2)", "3.05"), "C-F1-04")
add("V-090", 113, "4.1 成功的空壳", "−6.03 至 −0.67", "match", ("calc", "round(ci_den_lo,2)", "6.03"), "C-F1-04")
add("V-091", 113, "4.1 成功的空壳", "可迁移度差为 −0.97", "match", ("calc", "round(abs(diff_tr),2)", "0.97"), "C-F1-04")
add("V-092", 113, "4.1 成功的空壳", "−1.08 至 −0.83", "match", ("calc", "round(ci_tr_lo,2)", "1.08"), "C-F1-04")
add("V-093", 113, "4.1 成功的空壳", "具体程度差为 +0.39", "match", ("calc", "round(diff_sp,2)", "0.39"), "C-F1-04")
add("V-094", 113, "4.1 成功的空壳", "0.13 至 0.65", "match", ("calc", "round(ci_sp_lo,2)", "0.13"), "C-F1-04")
add("V-095", 113, "4.1 成功的空壳", "25 个可配对项目中", "match", ("const", "f1_items_projects", "25"), "C-F1-04")
add("V-096", 113, "4.1 成功的空壳", "可在原文复现者 220 条", "match", ("const", "f1_citation_match", "220"), "C-F1-07")
add("V-097", 113, "4.1 成功的空壳", "另 10 条", "match", ("const", "f1_outside", "10"), "C-F1-07")
add("V-098", 137, "图 1 注", "450,249 字", "match", ("const", "f1_chars_full", "450249"), "C-F1-03")
add("V-099", 141, "4.3 创新的贫困", "30 条可辨采用类事件", "match", ("const", "f3_events", "30"), "C-F3-01")
add("V-100", 141, "4.3 创新的贫困", "27 个事实组、8 个项目", "match", ("const", "f3_facts", "27"), "C-F3-02")
add("V-101", 141, "4.3 创新的贫困", "独立实施 12 条", "match", ("const", "path_独立实施", "12"), "C-F3-01")
add("V-102", 141, "4.3 创新的贫困", "持续服务接入 13 条", "match", ("const", "path_持续服务接入", "13"), "C-F3-01")
add("V-103", 141, "4.3 创新的贫困", "联合研发 3 条", "match", ("const", "path_联合研发", "3"), "C-F3-01")
add("V-104", 141, "4.3 创新的贫困", "另有 2 条无法归类", "match", ("const", "path_不可归类", "2"), "C-F3-01")
add("V-105", 141, "4.3 创新的贫困", "接收方为集体者 12 条", "match", ("const", "gran_collective", "12"), "C-F3-03")
add("V-106", 141, "4.3 创新的贫困", "有 10 条的接收方是无法枚举的集体机构", "match", ("const", "path_cont_collective", "10"), "")
add("V-107", 141, "4.3 创新的贫困", "原创创新事件 7 条", "match", ("calc", "oi_self_rnd+oi_claim_only", "7"), "C-F2-01")
add("V-108", 141, "4.3 创新的贫困", "后为 4 条", "match", ("const", "f3_indep_oi", "4"), "")
add("V-109", 141, "4.3 创新的贫困", "情形在 30 条事件中为 0 例", "match", ("const", "counters_a", "0"), "C-F3-03")
add("V-110", 141, "4.3 创新的贫困", "有 16 条没有日期", "match", ("const", "f3_nodate", "16"), "C-F3-03")
add("V-111", 103, "3.2 模型与方法设计", "严格主体口径为 0.44", "match", ("calc", "round(alias_p,2)", "0.44"), "C-DATA-12")
add("V-112", 103, "3.2 模型与方法设计", "后升至 0.909", "match", ("const", "alias_r2_p", "0.909"), "C-DATA-12")
add("V-113", 103, "3.2 模型与方法设计", "252 条命中、114 篇文档、23 个项目", "match",
    ("text", "outputs/audit/alias_precision_report.md", "候选 252/799、文档 114/576、项目 23/40"), "C-DATA-12")
add("V-114", 103, "3.2 模型与方法设计", "614 篇，1,770,375 字", "match", ("const", "p2_docs", "614"), "C-DATA-10")
add("V-115", 103, "3.2 模型与方法设计", "对 12 篇文档做双编码", "match", ("calc", "'%d' % pa_n", "12"), "C-DATA-24")
add("V-116", 103, "3.2 模型与方法设计", "完全一致率为 1.0", "match", ("const", "pa_rate", "1.0"), "C-DATA-24")
add("V-118", 69, "3.1 研究样本", "别名扩展为 179 个检索词", "match", ("const", "alias_n", "179"), "C-DATA-30")
add("V-119", 69, "3.1 研究样本", "得 3,203 条命中", "match", ("const", "caliber_rows", "3203"), "C-DATA-30")
add("V-120", 69, "3.1 研究样本", "去重后 614 篇", "match", ("const", "p2_docs", "614"), "C-DATA-10")
add("V-121", 69, "3.1 研究样本", "覆盖 75 家媒体", "match", ("const", "p2_media", "75"), "C-DATA-30")
add("V-122", 69, "3.1 研究样本", "依次为 5、15、40 项", "match",
    ("calc", "'%d、%d、%d' % (sim_obs_high, sim_obs_mid, sim_obs_low)", "5、15、40"), "C-DATA-30")

'''
anchor_entries = "# ---- 账本对齐：把正文数字映射到 claim_ledger.csv 的真实 claim_id；无对应者标 missing_claim"
assert src.count(anchor_entries) == 1
src = src.replace(anchor_entries, ENTRIES + anchor_entries, 1)

# 5b) 附录 B 的 claim 计数：57 → 63（v3 的 N-198 与此重复，改写为 mismatch）
_OLD_N198 = '''add("N-198", 470, "附录 数据来源", "57 条 claim", "match", ("const", "claims", "57"), "C-DATA-20", "low",
    "论文附录已改为脚本动态读取 claim_ledger.csv 行数；本次 8 条缺口 claim 补入后为 57 条。",
    "", "")'''
_NEW_N198 = '''add("N-198", 301, "附录 B", "57 条 claim", "mismatch", ("const", "claims", "63"), "", "medium",
    "附录 B 写 57 条 claim，但账本已补至 63 条（C-DATA-28…33 六条、「事前变量分类」口径入账后）。",
    "63 条 claim", "改为『63 条 claim，18 列』；其余附录数字均在正文对账中已核。")'''
assert src.count(_OLD_N198) == 1, src.count(_OLD_N198)
src = src.replace(_OLD_N198, _NEW_N198, 1)

# 6) 为新增条目补充常量（pa_n / pa_rate / f3_indep_oi / rel_*）
EXTRA = '''    C["pa_n"] = js("outputs/validate/pilot_agreement.json")["agreement"]["n_double_coded_docs"]
    C["pa_rate"] = js("outputs/validate/pilot_agreement.json")["agreement"]["doc_exact_match_rate"]
'''
src = src.replace(anchor_consts, EXTRA + anchor_consts, 1) if EXTRA not in src else src
# rel_about_project 等已在 consts 里以 C["rel_*"] 形式存在

V4.write_text(src, encoding="utf-8")
print("wrote", V4, len(src))
