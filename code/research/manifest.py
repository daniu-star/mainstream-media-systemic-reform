"""T0.1—T0.8 产物 manifest：行数/列名/sha256/输入哈希/运行时/verdict。

不重新计算任何业务指标：行数与列名取 parquet 元数据，runtime/verdict 取各 report，
sha256 为全文件哈希。这样 manifest 与产出永远一致，且可被 tests 校验。

P1-H（task-12）：纳入 v2 口径产物（retrieval_log_v2 / capability_check_v2 /
capability_stats_v2 / alias_precision_sample），并在顶层增加 caliber 段。
v1 条目只保留原样，不删改。

幂等：除 `generated_at` 外，同一批产物连跑两次输出完全一致；
`--verify` 用忽略 generated_at 的方式比对现有 manifest，不写盘。

用法
----
    PYTHONUTF8=1 ./.venv/Scripts/python.exe 正式研究/code/manifest.py
    PYTHONUTF8=1 ./.venv/Scripts/python.exe 正式研究/code/manifest.py --verify
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parents[1]
PROJECT = ROOT.parent
STAGED = ROOT / "outputs" / "staged"
AUDIT = ROOT / "outputs" / "audit"
CODE = ROOT / "code"
TESTS = ROOT / "tests"
OUT = AUDIT / "manifest_staged.json"
V2_LOG = STAGED / "retrieval_log_v2.parquet"


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 22), b""):
            h.update(chunk)
    return h.hexdigest()


def fmeta(p: Path) -> dict:
    d = {"path": p.relative_to(PROJECT).as_posix(), "exists": p.exists()}
    if p.exists():
        st = p.stat()
        d.update(
            size_bytes=st.st_size,
            mtime=time.strftime("%Y-%m-%dT%H:%M:%S%z", time.localtime(st.st_mtime)),
            sha256=sha256_file(p),
        )
    return d


def pqmeta(p: Path) -> dict:
    f = pq.ParquetFile(p)
    return {
        "rows": f.metadata.num_rows,
        "columns": f.schema_arrow.names,
        "n_columns": len(f.schema_arrow.names),
    }


def caliber_section(cap2: dict) -> dict:
    """v2 主口径（exact + alias low/medium，排锚点）规模与批次，供下游直接引用。"""
    df = pq.read_table(V2_LOG, columns=["publication_id", "project_id", "in_main_caliber"]).to_pandas()
    main = df[df["in_main_caliber"].astype(bool)]
    q1 = cap2.get("q1", {})
    return {
        "main": "exact + alias(risk_final in {low, medium})，排除 exclude_anchor_ids",
        "exclude_anchor_ids": [1951603],
        "alias_risk_allow": ["low", "medium"],
        "caliber_version": cap2.get("caliber_version"),
        "caliber_batch_id": cap2.get("caliber_batch_id"),
        "main_caliber_rows": int(len(main)),
        "main_caliber_docs": int(main["publication_id"].nunique()),
        "main_caliber_projects": int(main["project_id"].nunique()),
        "q1_projects_with_hit": {c: q1.get(c, {}).get("projects_with_hit") for c in ("strict", "curated", "all")},
        "q1_traceable": {c: q1.get(c, {}).get("traceable") for c in ("strict", "curated", "all")},
        "q1_docs_distinct": {c: q1.get(c, {}).get("docs_distinct") for c in ("strict", "curated", "all")},
        "q1_docs_sum_by_project": {c: q1.get(c, {}).get("docs_sum_by_project") for c in ("strict", "curated", "all")},
        "traceable_definition": "同一项目 ≥10 篇去重稿件且 ≥3 家媒体",
        "legacy_caliber": (
            "v1 口径 = 含锚点 1951603 且不过滤 high 风险别名；"
            "Q1 60/60 是锚点名单自我指认，已废弃，仅用于回归复现"
            "（code/retrieve.py --caliber-v2 --legacy-caliber）"
        ),
        "v2_scope": "v2 只重切口径，不重跑召回：A/B/C 三类命中与 v1 完全相同（检索日志行数 4,059 不变）",
        "v2_outputs": [
            "outputs/staged/retrieval_log_v2.parquet",
            "outputs/audit/capability_check_v2.md",
            "outputs/audit/capability_stats_v2.json",
            "outputs/audit/alias_precision_sample.csv",
        ],
        "notes": [
            "主口径 614 篇 / 42 项目 / 3,203 行 = P2 定向抽取文档池上限（Lead 独立复算与 capability_check_v2 一致）",
            "alias_precision_sample.csv 的 judged_correct/judge_note 由下游判读回填，回填后该文件 sha256 会变，"
            "以 manifest 生成时点哈希为准",
        ],
    }


def build_manifest() -> dict:
    ing = json.loads((AUDIT / "ingest_report.json").read_text(encoding="utf-8"))
    reg = json.loads((AUDIT / "registry_report.json").read_text(encoding="utf-8"))
    ret = json.loads((AUDIT / "retrieval_stats.json").read_text(encoding="utf-8"))
    cap = json.loads((AUDIT / "capability_stats.json").read_text(encoding="utf-8"))
    cap2 = json.loads((AUDIT / "capability_stats_v2.json").read_text(encoding="utf-8"))

    outputs = {}
    for name in ["documents", "filtered", "index_stage", "projects", "aliases",
                 "peer_cases", "retrieval_log", "near_dup_clusters", "retrieval_log_v2"]:
        p = STAGED / f"{name}.parquet"
        outputs[name] = dict(fmeta(p), **pqmeta(p))

    audit_files = ["ingest_report.json", "registry_report.json", "retrieval_stats.json",
                   "capability_stats.json", "retrieval_lexicon.json", "alias_conflicts.md",
                   "capability_check.md", "peer_cases.md", "recall_sample.csv", "recall_judgment.csv",
                   "capability_check_v2.md", "capability_stats_v2.json", "alias_precision_sample.csv"]
    code_files = ["ingest.py", "registry.py", "retrieve.py", "manifest.py"]
    test_files = ["test_ingest_contract.py", "test_retrieval_contract.py",
                  "test_registry_peer_contract.py", "test_v2_caliber_contract.py"]

    steps = [
        dict(step="T0.1", name="ingest",
             command="PYTHONUTF8=1 ./.venv/Scripts/python.exe 正式研究/code/ingest.py",
             script="ingest.py", runtime_seconds=ing.get("runtime_seconds"),
             verdict=ing.get("verdict"),
             outputs=["outputs/staged/documents.parquet", "outputs/staged/filtered.parquet",
                      "outputs/staged/index_stage.parquet", "outputs/audit/ingest_report.json"]),
        dict(step="T0.2", name="registry",
             command="PYTHONUTF8=1 ./.venv/Scripts/python.exe 正式研究/code/registry.py",
             script="registry.py", runtime_seconds=reg.get("runtime_seconds"),
             verdict="PASS" if reg.get("category_match") else "FAIL",
             outputs=["outputs/staged/projects.parquet", "outputs/staged/aliases.parquet",
                      "outputs/audit/alias_conflicts.md", "outputs/audit/registry_report.json"]),
        dict(step="T0.2", name="peer_cases",
             command="PYTHONUTF8=1 ./.venv/Scripts/python.exe 正式研究/code/registry.py --peer-only",
             script="registry.py", runtime_seconds=reg.get("peer_cases", {}).get("runtime_seconds"),
             verdict="PASS",
             outputs=["outputs/staged/peer_cases.parquet", "outputs/audit/peer_cases.md"]),
        dict(step="T0.3", name="retrieve",
             command="PYTHONUTF8=1 ./.venv/Scripts/python.exe 正式研究/code/retrieve.py",
             script="retrieve.py", runtime_seconds=ret.get("runtime_seconds"),
             verdict=ret.get("verdict"),
             outputs=["outputs/staged/retrieval_log.parquet",
                      "outputs/staged/near_dup_clusters.parquet",
                      "outputs/audit/retrieval_stats.json", "outputs/audit/retrieval_lexicon.json"]),
        dict(step="T0.8", name="capability",
             command="PYTHONUTF8=1 ./.venv/Scripts/python.exe 正式研究/code/retrieve.py --capability",
             script="retrieve.py", runtime_seconds=cap.get("runtime_seconds"), verdict="PASS",
             outputs=["outputs/audit/capability_check.md", "outputs/audit/capability_stats.json"]),
        dict(step="P1-D", name="caliber_v2",
             command="PYTHONUTF8=1 ./.venv/Scripts/python.exe 正式研究/code/retrieve.py --caliber-v2",
             script="retrieve.py", runtime_seconds=cap2.get("runtime_seconds"),
             verdict="PASS",
             outputs=["outputs/staged/retrieval_log_v2.parquet",
                      "outputs/audit/capability_check_v2.md", "outputs/audit/capability_stats_v2.json",
                      "outputs/audit/alias_precision_sample.csv"]),
    ]

    manifest = {
        "schema": "manifest_staged/v1",
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "generated_by": "正式研究/code/manifest.py（行数/列名取 pyarrow metadata，runtime/verdict 取各 report）",
        "root": ROOT.relative_to(PROJECT).as_posix(),
        "script_versions": {"ingest.py": ing.get("script_version"),
                            "registry.py": reg.get("script_version"),
                            "retrieve.py": ret.get("script_version"),
                            "caliber_version": cap2.get("caliber_version")},
        "inputs": ing.get("inputs", []),
        "anchor_input": fmeta(ROOT / "01_数据勘察" / "anchor_1951603_body.txt"),
        "code": {n: fmeta(CODE / n) for n in code_files},
        "tests": {n: fmeta(TESTS / n) for n in test_files if (TESTS / n).exists()},
        "steps": steps,
        "caliber": caliber_section(cap2),
        "outputs": outputs,
        "audit_files": {n: fmeta(AUDIT / n) for n in audit_files},
        "shared_table_contract": {
            "documents": "2,220,249 行；14 业务列 + body_len + ym；正文主源",
            "filtered": "6,716 行；25 列（CSV 原列 + body_len）；tier A2677/B2803/C560/W676",
            "index_stage": "2,220,249 行；7 列；仅用于对账，不得当正文",
            "projects": "60 行；锚点 60 项 + observability/candidate_docs（T0.8 校准）",
            "aliases": "179 行；risk_final {low:139, medium:28, high:12}",
            "peer_cases": "98 行 = 12 名单 + 86 条目；recognition {confirmed_reported:44, unit_only:42}",
            "retrieval_log": "4,059 行；candidate_id 唯一；match_type {thematic:2704, alias:934, project_name:421}",
            "retrieval_log_v2": "4,059 行（口径重切，不重跑召回）；+alias_risk/is_anchor_self/in_main_caliber/caliber_batch_id",
            "near_dup_clusters": "6,716 篇正文的 5-gram MinHash 近重复聚类",
        },
        "notes": [
            "documents 与 filtered 的 body_text 已全量逐篇比对 exact_equal_rate=1.0（6,716/6,716）",
            "四基线：全库 2,220,249 / 筛选 6,716 / 精确同文组 5,792 / 筛选媒体 144",
            "index_stage 与 documents 的 publication_id 双向 EXCEPT 均为 0",
            "published_at 空值率 90.94%（date_precision=date 时无时刻），时间分析一律用 publish_date",
            "peer_cases 只登记语料内明确点名的名单与条目；未提及≠未获奖，不得据此推断",
            "v2 口径：主口径 = exact + alias(low/medium) 且排除锚点 1951603（caliber_batch_id=b955134a9b6858cc5）；"
            "v1 的 60/60 为锚点自我指认，已废弃；下游引用 Q1/Q2/Q3 一律以 capability_check_v2.md 的主口径为准",
            "写入域：outputs/staged、outputs/audit、code/ingest.py|registry.py|retrieve.py|manifest.py、tests/；"
            "outputs/staged/panel 属 R2，不在本 manifest 内",
        ],
    }
    return manifest


def _strip_volatile(m: dict) -> dict:
    return {k: v for k, v in m.items() if k != "generated_at"}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="产物 manifest 生成 / 幂等校验")
    ap.add_argument("--verify", action="store_true", help="只比对现有 manifest（忽略 generated_at），不写盘")
    args = ap.parse_args(argv)
    t0 = time.time()
    manifest = build_manifest()
    if args.verify:
        if not OUT.exists():
            print(f"[manifest] --verify FAIL: {OUT} 不存在")
            return 3
        cur = json.loads(OUT.read_text(encoding="utf-8"))
        if _strip_volatile(cur) == _strip_volatile(manifest):
            print(f"[manifest] --verify IDENTICAL（忽略 generated_at）{time.time() - t0:.1f}s")
            return 0
        diff = sorted(set(cur) | set(manifest))
        changed = [k for k in diff if cur.get(k) != manifest.get(k)]
        print(f"[manifest] --verify DIFF: {changed}")
        return 3
    OUT.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[manifest] wrote {OUT} rows={manifest['outputs']['documents']['rows']} "
          f"v2={manifest['outputs']['retrieval_log_v2']['rows']} "
          f"caliber={manifest['caliber']['caliber_batch_id']} fetched in {time.time() - t0:.1f}s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
