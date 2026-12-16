"""longitudinal 测试的公共准备：把 正式研究/code 加入 import 路径。

运行：
    PYTHONUTF8=1 ./.venv/Scripts/python.exe -m pytest 正式研究/tests -q
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "code"))
