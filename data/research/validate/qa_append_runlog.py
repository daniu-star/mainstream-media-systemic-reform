# -*- coding: utf-8 -*-
"""写入 R-031 审计日志（幂等修复版）。

背景：首次尝试用 `python -c "..."` 传入正文，反引号被 bash 当作命令替换吃掉，
日志里留下了空占位（形如"、（5 条）"）。上一版脚本只截断内存中的 text 却忘了
写回文件，导致失败条目仍在文件中。本版直接以"文件前段 + 唯一正确条目"重写，
保证全文只有一个 R-031，且内容完整。

安全前提：运行前 run_log.md 的最大编号为 R-030，因此任何 "R-031 | ... | validation"
的出现都只可能来自本 Agent 的写入，可安全整体截断重写。
"""
import io
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
RUNLOG = os.path.normpath(os.path.join(HERE, "..", "..", "04_运行日志", "run_log.md"))

PREFIX = "R-031 | 2026-11-24 18:14 | validation"

ENTRY = """R-031 | 2026-11-24 18:14 | validation | P1-F (task-10) | P1 事件账本语义适当性独立审计（先自行判定、后看 Agent notes；非一致率核算） | `outputs/extract/events_shard1..3.jsonl`（51 条全量）、`summary_shard1..3.json`、`review_shard*_by_shard*.jsonl`（5 条）、`outputs/extract/pilot_shards.parquet`（只读，body_text 供 ±1500 字上下文）、`EXTRACTION_SPEC_v1.md`、`config/analysis_plan.yaml`（F1/F2/F3/F5 七要素）、`outputs/validate/pilot_agreement.json` | `outputs/validate/qa_sample_select.{py,json}`、`qa_build_context.py`、`qa_ctx/E01..E20.md`、`qa_ctx_index.json`、`qa_verdicts_independent.json`、`qa_make_deliverables.py`、`qa_sample.csv`（20 行，UTF-8 无 BOM）、`qa_stats.json`、`qa_report.md`（约 12 节 + 附录 A/B）、`qa_append_runlog.py` | 结论：**语义适当性不达标，账本不得直接进 P2 全量**。①判定（n=20，分层等距抽样；"其余"层实为 0 条，该 1 名额回填 publicity）：accept 11、false_positive **2（10.0%）**、type_wrong **4（20.0%，门槛 ≤10% 不通过）**、subject_wrong 2（10.0%）、date_wrong 1（5.0%）、unsure 0；任一缺陷 45%；Wilson95 FP [0.028,0.301]、type [0.081,0.416]，按层容量外推 51 条 ≈ FP 5.4 / type 6.4。②机械质量无瑕：20/20 满足 body_text[start:end]==evidence_quote，无 quote_wrong（与 pilot_agreement 引证 1.0 一致）→ **缺陷全部在语义层，不在机械层**。③分层：publicity 0/6 零缺陷（可原样保留供 F1 源端）；learning 2/2、original_innovation 1/1 全错；deployed 40%、operating 100%、onward_supply 50%、signed 50% 有缺陷——后两者正是 F2/F3 的分子来源。④**最关键结构发现（全量盘点，非抽样）**：51 条 receiver 为 self 32 / collective 13 / 具名外部仅 5（全停在 signed）/ 留空 1 → deployed+operating 共 16 条**无一指向具名外部接收机构**，按 F2 `main_outcome=首次 deployed|operating` 口径，**P1 池内 main_outcome 事件 = 0 条**，F2 主分析本轮不可估（只能报"至 signed 阶梯"的描述性转化，5 个 pair）；F5 的 I_it 有效事件亦为 0。⑤五疑难处置：传播大模型"国内首个"**降级为 deployed**（无"自主研发"逐字证据，§3.4；新增 evidence_tier，claim_only 不入 I_it）；中国新闻奖目录 5 条 / 2 个 content_sha256 组**保留不删**（F1 需逐篇源端）但新增 `fact_key` + `dup_group_id`，F2/F5 按 fact_key 去重、F1 按 sha256 加权；四起战略合作 3 起双 null 合规、1 起（2002136-E4 阿里/华为/百度）方向可定却留空 = subject_wrong，建议新增 `direction=joint`；天目蓝云 4 条**保留但降为 project-level**，新增 `receiver_granularity=collective` 且 F2 排除，并指出 2002136-E2 与另 3 条同类不同型；广西入选 9-06 可接受但应改取区间首日 9-02 + `date_range`。⑥另发现 10 个重复事实簇（A–J；E/I 两簇类型不一致——同一"揭牌成立"/"天目蓝云覆盖全省"事实被同时记成 deployed 与 publicity/onward_supply）、一行 5 接收方（1981492-E3）、receiver 填产品名（1461514-E1）、"截至 2024-02"快照月当事件日致 operating 早于 deployed（359631-E2 时序倒置）。⑦15 条条款级修订建议（§2：deployed 主体限定 adopter、operating 需 ≥2 时点且 date ≥ deployed、learning 主体须为接收机构、original_innovation 逐字白名单、新增 institutional_establishment / product_launch、publicity 日期默认 publish_date_fallback；§3：§3.3 方向判定表 + joint、§3.5 collective 操作化、§3.6 fact_key/type_conflict、新增 §3.8 时间规则与 §3.9 一行一接收方、§3.7 self 处置；§4 增"语义适当性抽检"指标）。⑧G1 判定 **FAIL_TYPE_ERROR**：FP 点估计 10% 过门但 CI 上界 30.1%（n=20 不足以证明达标），类型错 20% 明确不通过 → 建议出 v1.1 后**重抽 deployed 12 / learning 3 / original_innovation 1 共 16 条（31%）**，publicity 21 条可保留，重抽后重算门槛再放 P2；F2 main_outcome=0 与 F5 不可估须写入 G1 决议，不得留到 P2 模型阶段。⑨口径提醒：12 篇双编码一致率 1.0 掩盖系统性类型偏差（learning 类错误在复核中同样被记 learning），**一致率不能替代语义准确率**。限制：n=20、单判读者非双盲、fact_key 归并人工。runtime ≈ 11 min。"""


def main():
    with io.open(RUNLOG, encoding="utf-8") as f:
        text = f.read()

    occ = [m.start() for m in re.finditer(re.escape(PREFIX), text)]
    print("[info] 现有 R-031 占位 %d 处" % len(occ))

    head = text
    if occ:
        head = text[: occ[0]]

    head = head.rstrip("\n")
    new_text = head + "\n\n" + ENTRY + "\n"

    with io.open(RUNLOG, "w", encoding="utf-8") as f:
        f.write(new_text)

    # 校验
    with io.open(RUNLOG, encoding="utf-8") as f:
        check = f.read()
    n31 = len(re.findall(re.escape(PREFIX), check))
    bad = "、、、" in check or "（51 条全量）、、（" in check
    print("[ok] R-031 出现 %d 次；空占位残留=%s；总字符 %d" % (n31, bad, len(check)))
    sys.exit(0 if (n31 == 1 and not bad) else 1)


if __name__ == "__main__":
    main()
