"""统一研究入口 CLI（占位骨架，按阶段填充实现）。

约定（见 03_阶段计划/P0任务书.md）：
- 所有 stage 都必须支持 --dry-run：只打印计划输入/输出与前置检查，不写文件。
- 每个 stage 成功时向 04_运行日志/run_log.md 追加一条记录，并在 state/tasks.jsonl 更新 status。
- 重计算一律用 DuckDB，禁止逐篇 Python 循环查库。

用法：
    python 正式研究/code/run.py ingest --dry-run
    python 正式研究/code/run.py ingest
    python 正式研究/code/run.py registry
    python 正式研究/code/run.py retrieve --batch b001
    python 正式研究/code/run.py pilot
    python 正式研究/code/run.py freeze
    python 正式研究/code/run.py extract --finding F1 --agent a
    python 正式研究/code/run.py longitudinal
    python 正式研究/code/run.py analyze --finding F1
    python 正式研究/code/run.py validate
    python 正式研究/code/run.py assemble
"""

from __future__ import annotations

import argparse
import datetime as _dt
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]          # 正式研究/
PROJECT = ROOT.parent                                # 主流媒体系统性变革/
RUN_LOG = ROOT / "04_运行日志" / "run_log.md"

# stage -> (必需输入, 产出, 负责人)
STAGES: dict[str, dict] = {
    "ingest": {
        "inputs": ["data/delivery/20261123_0345/articles_full.parquet",
                   "data/handoff/主流媒体系统性变革_筛选数据_20261123_v6/筛选数据.csv",
                   "data/handoff/主流媒体系统性变革_筛选数据_20261123_v6/全库索引.csv.xz"],
        "outputs": ["outputs/staged/documents.parquet", "outputs/staged/filtered.parquet",
                    "outputs/audit/ingest_report.json"],
        "owner": "data-retrieval", "task": "T0.1",
    },
    "registry": {
        "inputs": ["01_数据勘察/anchor_1951603_body.txt"],
        "outputs": ["outputs/staged/projects.parquet", "outputs/audit/alias_conflicts.md"],
        "owner": "data-retrieval", "task": "T0.2",
    },
    "retrieve": {
        "inputs": ["outputs/staged/documents.parquet", "outputs/staged/projects.parquet"],
        "outputs": ["outputs/staged/retrieval_log.parquet"],
        "owner": "data-retrieval", "task": "T0.3",
    },
    "longitudinal": {
        "inputs": ["outputs/staged/documents.parquet", "outputs/staged/filtered.parquet"],
        "outputs": ["outputs/staged/panel/"],
        "owner": "longitudinal", "task": "T0.4",
    },
    "pilot": {
        "inputs": ["outputs/staged/", "config/analysis_plan.yaml"],
        "outputs": ["outputs/pilot/"],
        "owner": "research-design", "task": "T1.2",
    },
    "freeze": {
        "inputs": ["config/analysis_plan.yaml", "outputs/pilot/pilot_feasibility.md"],
        "outputs": ["config/frozen/"],
        "owner": "research-design", "task": "T1.4",
    },
    "extract": {
        "inputs": ["outputs/staged/retrieval_log.parquet", "config/frozen/"],
        "outputs": ["outputs/extract/{a,b,c}/"],
        "owner": "extraction-a/b/c", "task": "T2.1—T2.4",
    },
    "analyze": {
        "inputs": ["outputs/staged/", "outputs/extract/"],
        "outputs": ["outputs/F1..F5/"],
        "owner": "f1..f5", "task": "T3.1—T3.4",
    },
    "validate": {
        "inputs": ["outputs/F1..F5/"],
        "outputs": ["outputs/validate/claim_ledger.csv"],
        "owner": "validation", "task": "T4.1",
    },
    "assemble": {
        "inputs": ["outputs/validate/", "literature/"],
        "outputs": ["outputs/paper/", "99_交付/"],
        "owner": "writing", "task": "T4.3",
    },
}


def _rel(p: str) -> Path:
    return ROOT / p


def check_stage(name: str) -> tuple[list[str], list[str]]:
    spec = STAGES[name]
    missing = [p for p in spec["inputs"]
               if not str(_rel(p)).endswith("/") and not _rel(p).exists()
               and not (PROJECT / p).exists()]
    return spec["inputs"], missing


def cmd_status(_: argparse.Namespace) -> int:
    print(f"{'stage':<14}{'owner':<18}{'task':<12}inputs_ready")
    for name, spec in STAGES.items():
        _, missing = check_stage(name)
        print(f"{name:<14}{spec['owner']:<18}{spec['task']:<12}"
              f"{'OK' if not missing else 'MISSING:' + str(len(missing))}")
    return 0


def cmd_stage(name: str, ns: argparse.Namespace) -> int:
    spec = STAGES[name]
    print(f"[stage] {name}  owner={spec['owner']}  task={spec['task']}")
    print("[inputs]")
    for p in spec["inputs"]:
        exists = _rel(p).exists() or (PROJECT / p).exists()
        print(f"  {'OK ' if exists else 'MISS'} {p}")
    print("[outputs]")
    for p in spec["outputs"]:
        print(f"  -> {p}")
    if ns.dry_run:
        print("[dry-run] 未执行任何写入。")
        return 0
    print(f"[TODO] {name} 实现尚未填充；按 03_阶段计划/P0任务书.md 对应节实现后移除本提示。")
    _log(name, spec)
    return 0


def _log(stage: str, spec: dict) -> None:
    if not RUN_LOG.exists():
        return
    stamp = _dt.datetime.now().strftime("%Y-%m-%d %H:%M")
    with RUN_LOG.open("a", encoding="utf-8") as f:
        f.write(f"\nR-auto | {stamp} | {spec['owner']} | {spec['task']} | "
                f"运行 run.py {stage} | 见 outputs | 自动记录\n")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="正式研究统一入口")
    p.add_argument("--dry-run", action="store_true", help="只打印计划，不写文件")
    sub = p.add_subparsers(dest="stage")
    sub.add_parser("status", help="查看各 stage 输入就绪情况").set_defaults(func=cmd_status)
    for name in STAGES:
        sp = sub.add_parser(name)
        sp.add_argument("--finding", default=None, help="F1..F5（analyze/extract 用）")
        sp.add_argument("--agent", default=None, help="a/b/c（extract 用）")
        sp.add_argument("--batch", default=None, help="召回批次 ID")
        sp.set_defaults(func=lambda ns, _n=name: cmd_stage(_n, ns))
    return p


def main(argv: list[str] | None = None) -> int:
    if os.name == "nt":
        os.environ.setdefault("PYTHONUTF8", "1")
    parser = build_parser()
    ns = parser.parse_args(argv)
    if not getattr(ns, "func", None):
        parser.print_help()
        return 1
    return ns.func(ns)


if __name__ == "__main__":
    sys.exit(main())
