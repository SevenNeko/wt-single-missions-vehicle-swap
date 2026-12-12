"""启动器入口（约定路径，不能改名）：`app/swap_app.py`。

真正的界面在 `app/wtswap/gui/`；这里只负责把包目录放进 sys.path。
"""

from __future__ import annotations

import sys
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

from wtswap.gui.app import main  # noqa: E402

raise SystemExit(main())
