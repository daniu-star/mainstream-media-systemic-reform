"""panel_manifest.json：时间模块产出清单（行数 / 生成时间 / 口径版本 / sha256）。

幂等：每次重跑只按当前 parquet 文件重新计算清单，不修改任何数据表。
用法（cwd=正式研究/code）：
    PYTHONUTF8=1 ../../.venv/Scripts/python.exe -m longitudinal.manifest
"""
from __future__ import annotations

import datetime as _dt
import hashlib
import json
from pathlib import Path

import pandas as pd

from .calendar import CALENDAR_VERSION, PANEL_DIR

# 每张表的角色与下游用途（写进清单，防止下游误用）
ROLES: dict[str, dict[str, str]] = {
    "calendar": {"role": "时间唯一事实源", "downstream": "F1—F5 全部;所有季度/月度口径"},
    "publisher_month": {"role": "刊发机构×月稠密面板", "downstream": "F1/F2;覆盖权重与固定面板"},
    "coverage_curve": {"role": "逐月覆盖曲线(全库 vs 筛选层)", "downstream": "D5 稳健性;禁止直接当趋势"},
    "event_time": {"role": "事件时间区间定义(0-30/31-90/91-180/181-365)", "downstream": "F2/F4 引用偏移"},
    "project_clock": {"role": "项目时钟(认可日 D0;部署日缺失)", "downstream": "F2/F3/F4 随访窗口"},
    "network_period": {"role": "网络期定义(11 完整季快照+等长半年窗)", "downstream": "F4 网络演化"},
    "media_map": {"role": "刊发机构 media_id 映射(199 家)", "downstream": "F1—F4 主体键"},
    "reform_subject_map": {"role": "改革主体 reform_subject_id 映射(93 家)", "downstream": "F5 主体键(与 media_id 分开)"},
    "org_function_period": {"role": "主体×功能×季度面板(5 功能)", "downstream": "F5 U_it 分母;证据层待 T0.9"},
    "eligible_org_panel": {"role": "2024H1 有稿固定面板(F5 主面板)", "downstream": "F5 主分析;敏感性用 time-varying"},
}


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def build_manifest(panel_dir: Path | None = None) -> dict:
    pdir = Path(panel_dir or PANEL_DIR)
    tables: dict[str, dict] = {}
    for f in sorted(pdir.glob("*.parquet")):
        df = pd.read_parquet(f)
        gen = df["generated_at"].dropna().unique() if "generated_at" in df.columns else []
        cv = df["calendar_version"].dropna().unique() if "calendar_version" in df.columns else []
        nr = df["n_rows"].dropna().unique() if "n_rows" in df.columns else []
        key = f.stem
        tables[key] = {
            "file": f.name,
            "rows": int(len(df)),
            "columns": int(df.shape[1]),
            "n_rows_column": [int(x) for x in nr],
            "generated_at": [str(x) for x in gen],
            "calendar_version": [str(x) for x in cv],
            "bytes": f.stat().st_size,
            "sha256": sha256_of(f),
            **ROLES.get(key, {}),
        }
    return {
        "manifest_version": "longitudinal-panel-v1",
        "calendar_version": CALENDAR_VERSION,
        "generated_at": _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "n_tables": len(tables),
        "total_rows": int(sum(t["rows"] for t in tables.values())),
        "tables": tables,
        "notes": [
            "所有列出的表均含 generated_at / calendar_version / n_rows 元数据列。",
            "缺失一律 null，绝不填 0；库内无稿与库外不可观测在 publisher_month/media_map 中分列。",
            "media_id 与 reform_subject_id 分属两张映射表，禁止混用主键。",
            "org_function_period 的 has_evidence/evidence_count/deployment_status/U_component 现为 null（证据层 T0.9 待抽取）。",
            "project_clock 的部署日在 projects registry 中不存在 → deployed_* 一律 null。",
        ],
    }


def write_manifest(panel_dir: Path | None = None) -> Path:
    pdir = Path(panel_dir or PANEL_DIR)
    pdir.mkdir(parents=True, exist_ok=True)
    out = pdir / "panel_manifest.json"
    out.write_text(json.dumps(build_manifest(pdir), ensure_ascii=False, indent=2),
                   encoding="utf-8")
    return out


def main() -> None:
    p = write_manifest()
    m = json.loads(p.read_text(encoding="utf-8"))
    print(f"[manifest] {p} tables={m['n_tables']} total_rows={m['total_rows']}")


if __name__ == "__main__":
    main()
