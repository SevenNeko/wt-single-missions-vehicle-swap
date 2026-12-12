"""把游戏自带的图标复制为应用图标（可选，风险自担）。

    python tools/use_game_icon.py "D:\\WarThunder\\icon.ico"

即把游戏根目录下的 `icon.ico` 复制成 `assets/icon.ico` 并重新打包。

游戏图标是 Gaijin 的商标素材。作者当前按使用者要求默认使用它，但这**不属于 MIT
许可覆盖的范围**；如果收到下架/移除通知，执行：

    python tools/make_icon.py            # 重新生成原创图标
    copy assets\\icon-original.ico assets\\icon.ico
    python build_exe.py

即可回退到原创图标。
"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / "assets" / "icon.ico"


def main() -> int:
    if len(sys.argv) < 2:
        print("用法：python tools/use_game_icon.py <游戏目录里的 icon.ico>")
        print(f"目标：{TARGET}")
        return 1
    source = Path(sys.argv[1])
    if not source.is_file():
        print(f"找不到图标：{source}")
        return 1
    TARGET.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, TARGET)
    print(f"已替换应用图标：{source} → {TARGET}")
    print("提醒：该图标是游戏商标素材，不在 MIT 许可范围内；收到通知请回退。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
