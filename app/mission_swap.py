"""兼容壳：旧的命令行入口 `python app\\mission_swap.py ...` 继续可用。"""

from __future__ import annotations

import sys
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

from wtswap.cli import main  # noqa: E402

raise SystemExit(main())
