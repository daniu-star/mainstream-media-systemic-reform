# -*- coding: utf-8 -*-
"""生成论文四张图（fig1—fig4）。

一次性生成：输出目录 outputs/paper/figures/ 下每图三件套
  fig<N>_<name>.pdf / .png(300dpi) / fig<N>_data.csv
全部数字从落盘产物读取，不手填：
  outputs/staged/events.parquet                        （162 事件）
  outputs/staged/panel/coverage_curve.parquet           （34 月活跃媒体数）
  outputs/F4/provider_edges_stats.json                  （R1 层行/篇/方向/去噪）
  outputs/F4/provider_edges_r2_stats.json               （候选文档、R2 行/对）
  outputs/F4/provider_edges_r3_stats.json               （R3 行/对）
  outputs/F4/edge_precision_stats.json                  （R1 精度）
  outputs/F4/edge_precision_r2_judge.csv                （R2 61 对逐条判读）
  outputs/F4/edge_precision_r3_judge.csv                （R3 7 对逐条判读）
  outputs/F4/edges_clean.parquet                        （可验证边）
  config/analysis_plan.yaml                             （五项发现定级与可报/禁报）

用法（在 正式研究/ 下）：
    python code/figures/make_figs.py
"""
from __future__ import annotations

import csv
import json
import re
import textwrap
from pathlib import Path

import duckdb
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib import rcParams
from matplotlib.patches import Rectangle

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "outputs" / "paper" / "figures"
OUT.mkdir(parents=True, exist_ok=True)

# ---------------------------------------------------------------- 版面样式
RC = {
    "font.family": ["Times New Roman", "SimSun"],   # 西文/数字 Times，中文回落宋体
    "font.size": 8,
    "axes.titlesize": 9,
    "axes.labelsize": 8,
    "xtick.labelsize": 8,
    "ytick.labelsize": 8,
    "legend.fontsize": 8,
    "axes.unicode_minus": False,
    "axes.linewidth": 0.6,
    "xtick.major.width": 0.6,
    "ytick.major.width": 0.6,
    "xtick.major.size": 2.5,
    "ytick.major.size": 2.5,
    "axes.edgecolor": "#333333",
    "axes.labelcolor": "#111111",
    "text.color": "#111111",
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
    "savefig.bbox": "tight",
}
rcParams.update(RC)

GREY_D = "#3f3f3f"     # 深灰
GREY_M = "#8c8c8c"     # 中灰
GREY_L = "#d9d9d9"     # 浅灰
ACCENT = "#a33a2e"     # 唯一强调色（暗砖红）
ACCENT_L = "#e8cfcb"   # 强调色浅底
GRID = "#e6e6e6"


def _load_json(rel: str) -> dict:
    return json.loads((ROOT / rel).read_text(encoding="utf-8"))


def _load_csv(rel: str) -> list[dict]:
    with (ROOT / rel).open(encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh))


def _con() -> duckdb.DuckDBPyConnection:
    con = duckdb.connect()
    con.execute("SET enable_progress_bar=false")
    # 让 SQL 中的相对路径稳定指向 正式研究/，不依赖调用时的 cwd
    con.execute("SET file_search_path='%s'" % str(ROOT).replace("'", "''"))
    return con


def _tick_edges(ax, color="#333333"):
    """三线表式刻度：只留左/下轴，去顶右框。"""
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(color)
        ax.spines[side].set_linewidth(0.6)


def _write_csv(path: Path, header: list[str], rows: list[list]) -> int:
    with path.open("w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(header)
        w.writerows(rows)
    return len(rows)


def _r1_span() -> int:
    """R1 规则层的段落跨度（字）：从 F4 规则描述产物解析，避免在图中手填。"""
    net = _load_json("outputs/F4/network_summary.json")
    rule = net["raw"]["rule"]
    m = re.search(r"±(\d+)", rule)
    if not m:
        raise SystemExit("无法从 F4 规则描述解析跨度：%s" % rule)
    return int(m.group(1))


def _save(fig, stem: str) -> None:
    """统一出图出口：PDF 去掉创建时间戳（字节级可复算），PNG 固定 300 dpi。"""
    fig.savefig(OUT / (stem + ".pdf"), metadata={"CreationDate": None})
    fig.savefig(OUT / (stem + ".png"), dpi=300)


# ============================================================ 图1 事件构成
def fig1() -> dict:
    con = _con()
    rows = con.execute(
        """
        select event_type, count(*) as n
        from 'outputs/staged/events.parquet'
        where coalesce(in_ledger, true)
        group by 1 order by n desc, event_type
        """
    ).fetchall()
    total = sum(r[1] for r in rows)
    label_cn = {
        "publicity": "宣传报道",
        "deployed": "部署上线",
        "signed": "签约",
        "onward_supply": "对外供给",
        "operating": "持续运行",
        "product_launch": "产品发布",
        "original_innovation": "原创创新",
        "institutional_establishment": "机构设立",
        "learning": "学习调研",
        "intent": "计划意向",
    }

    data_rows = []
    for et, n in rows:
        data_rows.append([et, label_cn.get(et, et), n, round(n / total, 4), int(et == "publicity")])
    n_csv = _write_csv(
        OUT / "fig1_data.csv",
        ["event_type", "label_cn", "n", "share", "highlighted"],
        data_rows,
    )

    fig, ax = plt.subplots(figsize=(6.6, 3.5))
    y = np.arange(len(rows))[::-1]
    vals = [r[1] for r in rows]
    names = [f"{label_cn.get(r[0], r[0])}（{r[0]}）" for r in rows]
    colors = [ACCENT if r[0] == "publicity" else GREY_M for r in rows]
    bars = ax.barh(y, vals, height=0.62, color=colors, edgecolor="none", zorder=3)
    for yy, v in zip(y, vals):
        ax.text(v + 1.2, yy, str(v), va="center", ha="left", fontsize=8, color="#111111")
    ax.set_yticks(y)
    ax.set_yticklabels(names)
    ax.set_xlim(0, max(vals) * 1.16)
    ax.set_xlabel("事件数（条）")
    ax.set_title("图1  事件类型构成（n=%d）" % total, loc="left", pad=20)
    ax.text(0.0, 1.045, "注：n 为进入账本的 %d 条事件行；同一事实的跨篇重复报道按事件行分别计数。" % total,
            transform=ax.transAxes, fontsize=8, color="#555555", va="bottom", ha="left")
    ax.xaxis.grid(True, color=GRID, linewidth=0.5, zorder=0)
    ax.set_axisbelow(True)
    _tick_edges(ax)
    pub = [v for et, v in rows if et == "publicity"][0]
    ax.annotate(
        "publicity %.1f%%（%d/%d）" % (100 * pub / total, pub, total),
        xy=(pub, y[0]),
        xytext=(pub * 0.52, y[0] - 0.95),
        fontsize=8,
        color=ACCENT,
        arrowprops=dict(arrowstyle="-", color=ACCENT, linewidth=0.6),
    )
    _save(fig, "fig1_event_composition")
    plt.close(fig)
    return {"csv_rows": n_csv, "total": total, "share_publicity": round(pub / total, 4)}


# ============================================================ 图2 覆盖漂移
def fig2() -> dict:
    con = _con()
    rows = con.execute(
        """
        select month_id, n_media_with_doc, n_media_in_library, is_coverage_trough
        from 'outputs/staged/panel/coverage_curve.parquet'
        order by month_id
        """
    ).fetchall()
    months = [r[0] for r in rows]
    media = [int(r[1]) for r in rows]
    lib = [int(r[2]) for r in rows]
    trough = [bool(r[3]) for r in rows]

    # 交叉核对：面板原始表（publisher_month）逐月有稿媒体数须与曲线表一致
    pm = con.execute(
        """
        select month_id, count(distinct media_id) as n_media
        from 'outputs/staged/panel/publisher_month.parquet'
        where has_doc
        group by 1 order by 1
        """
    ).fetchall()
    if [int(r[1]) for r in pm] != media:
        raise SystemExit("fig2：coverage_curve 与 publisher_month 的月度有稿媒体数不一致")

    n_csv = _write_csv(
        OUT / "fig2_data.csv",
        ["month_id", "n_media_with_doc", "n_media_in_library", "is_coverage_trough"],
        [[m, v, l, int(t)] for m, v, l, t in zip(months, media, lib, trough)],
    )

    fig, ax = plt.subplots(figsize=(6.9, 3.4))
    x = np.arange(len(months))
    ax.plot(x, media, color=GREY_D, linewidth=1.1, marker="o", markersize=2.6, zorder=3,
            label="当月有稿媒体数")
    ax.axhline(np.mean(lib), color=GREY_M, linewidth=0.7, linestyle=(0, (4, 3)), zorder=2,
               label="媒体库规模（%d 家）" % int(np.mean(lib)))
    idx = [i for i, t in enumerate(trough) if t]
    if idx:
        ax.axvspan(min(idx) - 0.5, max(idx) + 0.5, color=ACCENT_L, alpha=0.55, zorder=1, linewidth=0)
        ax.text((min(idx) + max(idx)) / 2, min(media) - 9,
                "覆盖谷 %s—%s（最低 %d 家）" % (months[min(idx)], months[max(idx)], min(media)),
                ha="center", va="top", fontsize=8, color=ACCENT)

    first, last = media[0], media[-1]
    for i, txt in ((0, str(first)), (len(media) - 1, str(last))):
        ax.annotate(txt, xy=(i, media[i]), xytext=(i, media[i] + 7), ha="center",
                    fontsize=8, color="#111111")
    ax.set_xticks(x[::3])
    ax.set_xticklabels([months[i] for i in range(0, len(months), 3)], rotation=45, ha="right")
    ax.set_ylim(min(media) - 18, max(media) + 18)
    ax.set_ylabel("当月有稿媒体数（家）")
    ax.set_xlabel("月份")
    ax.set_title("图2  月度活跃媒体数：采集覆盖漂移（非研究现象）", loc="left", pad=8)
    ax.yaxis.grid(True, color=GRID, linewidth=0.5, zorder=0)
    ax.set_axisbelow(True)
    _tick_edges(ax)
    ax.legend(frameon=False, loc="lower right", handlelength=2.2, borderaxespad=0.2)
    _save(fig, "fig2_coverage_drift")
    plt.close(fig)
    return {"csv_rows": n_csv, "min": min(media), "max": max(media), "trough_months": len(idx)}


# ============================================================ 图3 F4 损失漏斗
def fig3() -> dict:
    r1 = _load_json("outputs/F4/provider_edges_stats.json")
    r2 = _load_json("outputs/F4/provider_edges_r2_stats.json")
    r3 = _load_json("outputs/F4/provider_edges_r3_stats.json")
    prec1 = _load_json("outputs/F4/edge_precision_stats.json")
    r2_judge = _load_csv("outputs/F4/edge_precision_r2_judge.csv")
    r3_judge = _load_csv("outputs/F4/edge_precision_r3_judge.csv")
    con = _con()
    n_edges = con.execute("select count(*) from 'outputs/F4/edges_clean.parquet'").fetchone()[0]

    correct_r2 = sum(int(r["judged_correct"]) for r in r2_judge)
    correct_r3 = sum(int(r["judged_correct"]) for r in r3_judge)
    p1 = prec1["correct"] / prec1["sample_size"]
    p2 = correct_r2 / len(r2_judge)
    p3 = correct_r3 / len(r3_judge)

    span = _r1_span()
    # 噪声构成：取产物中行数最多的前 4 类（不含“等”），供与正文口径核对
    top_noise = sorted(r1["noise_by_reason"].items(), key=lambda kv: (-kv[1], kv[0]))[:4]
    noise_note = "排除噪声 %d 行（%s 等）" % (
        r1["noise_excluded"],
        "、".join("%s %d" % (k.split(":")[-1], v) for k, v in top_noise),
    )
    stages = [
        ("候选文档（供方别名∧部署/签约动词同篇）", r2["candidate_docs"], "篇", "同篇共现，无精度含义"),
        ("R1 规则层边（同段落±%d 字）" % span, r1["n_rows"], "行", "另涉 %d 篇文档" % r1["n_docs"]),
        ("R1 方向已知（句内可解析接收方）", r1["n_direction_known_rows"], "行",
         "占 R1 %.1f%%" % (100 * r1["n_direction_known_rows"] / r1["n_rows"])),
        ("R1 去噪后", r1["n_clean_rows"], "行", noise_note),
        ("按（供方×接收机构）去重", r1["n_distinct_pairs_clean"], "对",
         "接收机构 %d 家" % r1["n_receiver_orgs_clean"]),
        ("R2 收紧（排除渠道别名/署名过滤）", r2["r2_pairs"], "对", "具名媒体 %d 对" % r2["with_named_media_pairs"]),
        ("R3 结构主语（媒体名为并列结构首项）", r3["r3_pairs"], "对", "全部具名媒体主语"),
        ("可验证边（逐条人工判读）", n_edges, "条", "覆盖 5 家媒体、3 家供方"),
    ]
    data_rows = [[i + 1, s[0], s[1], s[2], s[3]] for i, s in enumerate(stages)]
    data_rows += [
        ["P1", "R1 精度（100 条抽样）", round(p1, 3), "比例", "%d/%d" % (prec1["correct"], prec1["sample_size"])],
        ["P2", "R2 精度（61 对全判）", round(p2, 3), "比例", "%d/%d" % (correct_r2, len(r2_judge))],
        ["P3", "R3 精度（7 对全判）", round(p3, 3), "比例", "%d/%d" % (correct_r3, len(r3_judge))],
    ]
    n_csv = _write_csv(OUT / "fig3_data.csv", ["stage_id", "stage", "value", "unit", "note"], data_rows)

    fig, ax = plt.subplots(figsize=(6.9, 4.3))
    y = np.arange(len(stages))[::-1]
    vals = [s[1] for s in stages]
    colors = [GREY_L, GREY_M, ACCENT, GREY_M, GREY_M, GREY_M, GREY_M, GREY_D]
    ax.barh(y, vals, height=0.6, color=colors, edgecolor="none", zorder=3)
    ax.set_xscale("log")
    for yy, (name, v, unit, note) in zip(y, stages):
        ax.text(v * 1.12, yy, "%s %s" % (f"{v:,}", unit), va="center", ha="left", fontsize=8)
    ax.set_yticks(y)
    ax.set_yticklabels([textwrap.fill(s[0], 22) for s in stages])
    ax.set_xlim(3, max(vals) * 22)
    ax.set_xlabel("剩余量（对数刻度）")
    ax.set_title("图3  机构—供方边的损失漏斗：从候选文档到可验证边", loc="left", pad=8)
    ax.xaxis.grid(True, color=GRID, linewidth=0.5, zorder=0)
    ax.set_axisbelow(True)
    _tick_edges(ax)

    # 三套规则精度标注
    ax.text(vals[1] * 1.9, y[1] - 0.5, "R1 精度 %.3f" % p1, fontsize=8, color=ACCENT)
    ax.text(vals[5] * 2.1, y[5] - 0.52, "R2 精度 %.3f" % p2, fontsize=8, color="#111111")
    ax.text(vals[6] * 2.1, y[6] - 0.52, "R3 精度 %.3f" % p3, fontsize=8, color="#111111")
    ax.text(1.35, y[-1] - 0.62,
            "损失主要发生在“句内无法解析采用方”一层：方向已知仅占规则层 %.1f%%。"
            % (100 * r1["n_direction_known_rows"] / r1["n_rows"]),
            fontsize=8, color="#444444", va="top", ha="left")
    _save(fig, "fig3_f4_funnel")
    plt.close(fig)
    return {"csv_rows": n_csv, "precision": [round(p1, 3), round(p2, 3), round(p3, 3)], "edges": n_edges}


# ============================================================ 图4 证据等级矩阵
TIER_CN = {
    "exploratory": "探索性",
    "descriptive": "描述性",
    "limited": "受限",
    "feasibility_only": "仅可行性",
}
TIER_FILL = {
    "exploratory": "#efefef",
    "descriptive": "#dcdcdc",
    "limited": "#c4c4c4",
    "feasibility_only": "#a8a8a8",
}


def fig4() -> dict:
    try:
        import yaml
    except ImportError:  # pragma: no cover
        raise SystemExit("需要 PyYAML 读取 config/analysis_plan.yaml")
    plan = yaml.safe_load((ROOT / "config" / "analysis_plan.yaml").read_text(encoding="utf-8"))
    status = plan["final_status_summary"]
    titles = {k: plan["findings"][k]["title"] for k in ("F1", "F2", "F3", "F4", "F5")}
    cannot = plan["final_status_summary"]["cannot_enter_main_text"]

    # F1 行按 P3 落地结果重生成：plan v3 冻结时写的是“知识项二分未做”，现已有 230 条编码。
    f1 = _load_json("outputs/F1/f1_effects.json")
    f1_sample = f1["sample"]
    f1_qc = f1["integrity"]["quote_checks"]
    if f1["status"] != status["F1"]:
        raise SystemExit("F1 定级不一致：f1_effects.json=%s，plan=%s" % (f1["status"], status["F1"]))
    f1_allowed = (
        "知识项构成 %d 条（成果 %d／实施 %d）；分母 %d 篇；"
        "已编码区引证 %d/%d 通过；定级 %s，仅作探索性描述"
        % (f1_sample["n_items"], f1_sample["by_class"]["outcome"],
           f1_sample["by_class"]["implementation"], f1_sample["n_docs"],
           f1_qc["n_match"], f1_qc["n_checked_in_excerpt"], f1["status"])
    )
    f1_banned = "任何 R_t／D_t／保留率／披露率数值与跨项目排序；不得把知识项多少读作“落地／不落地”"

    parsed = {}
    for item in cannot:
        m = re.match(r"^(F\d)：(.+?)；只可写(.+)$", item.strip())
        if not m:
            m = re.match(r"^(F\d)：(.+?)；只可写(.+)。?$", item.strip())
        if not m:
            raise ValueError("无法解析 cannot_enter_main_text 条目：%s" % item)
        fid, banned, allowed = m.group(1), m.group(2).strip(), m.group(3).strip()
        parsed[fid] = (banned, allowed)

    rows = []
    for fid in ("F1", "F2", "F3", "F4", "F5"):
        tier = status[fid]
        banned, allowed = parsed[fid]
        if fid == "F1":
            allowed, banned = f1_allowed, f1_banned
        rows.append([fid, titles[fid], tier, TIER_CN[tier], allowed, banned])
    n_csv = _write_csv(
        OUT / "fig4_data.csv",
        ["finding", "title", "tier", "tier_cn", "reportable", "forbidden"],
        rows,
    )

    fig, ax = plt.subplots(figsize=(7.2, 4.6))
    rowh = 1.0
    top = len(rows) * rowh + 0.62
    ax.set_xlim(0, 10)
    ax.set_ylim(0, top + 0.30)
    ax.axis("off")
    cx = [0.0, 3.25, 6.85, 10.0]          # 发现 / 可报告 / 禁报
    heads = ["发现（定级）", "可报告内容", "禁报内容"]

    # 表头
    for x, h in zip(cx[:-1], heads):
        ax.text(x + 0.06, top - 0.30, h, fontsize=8, color="#111111")
    ax.plot([0, 10], [top - 0.42, top - 0.42], color="#333333", linewidth=0.8)
    ax.plot([0, 10], [0.02, 0.02], color="#333333", linewidth=0.8)

    for i, (fid, title, tier, tier_cn, allowed, banned) in enumerate(rows):
        yy = top - 0.42 - (i + 1) * rowh
        # 左侧：定级色块 + 发现标题
        ax.add_patch(Rectangle((cx[0] + 0.02, yy + 0.06), 3.18, rowh - 0.10,
                               facecolor=TIER_FILL[tier], edgecolor="#8c8c8c",
                               linewidth=0.4, zorder=2))
        ax.text(cx[0] + 0.12, yy + rowh - 0.26, "%s｜%s（%s）" % (fid, tier_cn, tier),
                fontsize=8, va="center", zorder=3)
        ax.text(cx[0] + 0.12, yy + rowh - 0.48, textwrap.fill(title, 16),
                fontsize=8, va="top", zorder=3, linespacing=1.35)
        # 可报告
        ax.text(cx[1] + 0.06, yy + rowh - 0.24, textwrap.fill(allowed, 20),
                fontsize=8, va="top", linespacing=1.4)
        # 禁报
        ax.add_patch(Rectangle((cx[2] + 0.02, yy + 0.06), 3.14, rowh - 0.10,
                               facecolor=ACCENT_L, edgecolor="none", alpha=0.60, zorder=1))
        ax.text(cx[2] + 0.10, yy + rowh - 0.24, textwrap.fill(banned, 20),
                fontsize=8, va="top", linespacing=1.4, zorder=3)
        ax.plot([0, 10], [yy, yy], color="#dddddd", linewidth=0.4, zorder=0)

    ax.text(0, -0.10, "注：F1 行口径取自 outputs/F1/f1_effects.json 与 findings.md §3（plan v3 冻结时 F1 尚为旧口径）；"
                      "其余定级与可报/禁报口径取自冻结的 analysis plan v3。",
            fontsize=8, color="#555555", va="top")
    fig.subplots_adjust(left=0.01, right=0.99, top=0.99, bottom=0.06)
    _save(fig, "fig4_evidence_tiers")
    plt.close(fig)
    return {"csv_rows": n_csv, "tiers": {r[0]: r[2] for r in rows},
            "f1_items": f1_sample["n_items"],
            "f1_by_class": [f1_sample["by_class"]["outcome"], f1_sample["by_class"]["implementation"]],
            "f1_quote_ok": f1_qc["n_match"]}


def main() -> None:
    summary = {}
    summary["fig1"] = fig1()
    summary["fig2"] = fig2()
    summary["fig3"] = fig3()
    summary["fig4"] = fig4()
    for key, info in summary.items():
        stem = {"fig1": "fig1_event_composition", "fig2": "fig2_coverage_drift",
                "fig3": "fig3_f4_funnel", "fig4": "fig4_evidence_tiers"}[key]
        pdf = OUT / (stem + ".pdf")
        png = OUT / (stem + ".png")
        print("%-4s csv_rows=%-3d pdf=%7d B png=%8d B  %s"
              % (key, info["csv_rows"], pdf.stat().st_size, png.stat().st_size, stem))
    print("detail:", json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__":
    main()
