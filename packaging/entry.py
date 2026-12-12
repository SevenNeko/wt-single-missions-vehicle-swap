"""exe 统一入口：按可执行文件名分派 GUI / CLI。

PyInstaller 会打两个 exe，共用同一份 `_internal`：
- `替换器.exe`（无控制台）→ 图形界面
- `wtswap-cli.exe`（带控制台）→ 命令行，便于脚本与排错
"""

from __future__ import annotations

import sys
from pathlib import Path


def main() -> int:
    name = Path(sys.executable).stem.casefold()
    if name.startswith("wtswap-cli"):
        from wtswap.cli import main as cli_main

        return cli_main()

    from wtswap.gui.app import main as gui_main

    return gui_main()


if __name__ == "__main__":
    raise SystemExit(main())
