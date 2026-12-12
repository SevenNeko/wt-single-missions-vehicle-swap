"""运行期路径：源码形态与 exe（PyInstaller）形态共用一套定位规则。

两种形态的区别只有两处：
- 只读资源（data/、vendor/）在 exe 里被解到 `sys._MEIPASS`；
- 可写目录（输出、配置、缓存）必须挨着 exe，不能落在临时解包目录。
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

APP_NAME = "WT 单机任务载具替换器"
DATA_DIR_NAME = "data"
SETTINGS_NAME = "settings.json"
CACHE_DIR_NAME = ".cache"


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def resource_root() -> Path:
    """只读资源根：源码下是工程根目录，exe 下是 PyInstaller 的解包目录。"""
    if is_frozen():
        bundled = getattr(sys, "_MEIPASS", None)
        if bundled:
            return Path(bundled)
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[2]


def user_root() -> Path:
    """可写根：源码下是工程根目录，exe 下是 exe 所在目录。"""
    if is_frozen():
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[2]


def vendor_paths() -> list[Path]:
    root = resource_root() / "vendor"
    return [root / "python", root / "blk" / "src", root / "asset-reader"]


def default_data_dir() -> Path:
    return resource_root() / DATA_DIR_NAME


def writable_data_dir() -> Path:
    """可写的数据包位置：exe 下不能写 _MEIPASS，所以同步结果落在这里。"""
    return user_root() / DATA_DIR_NAME


def find_data_dir(explicit: Path | None = None) -> Path | None:
    """定位数据包：显式参数 → 环境变量 → 用户目录副本 → 内置 data/。"""
    candidates: list[Path] = []
    if explicit is not None:
        candidates.append(Path(explicit))
    env = os.environ.get("SWAP_DATA", "").strip()
    if env:
        candidates.append(Path(env))
    candidates += [writable_data_dir(), default_data_dir()]
    for folder in candidates:
        try:
            if (folder / "meta.json").is_file():
                return folder.resolve()
        except OSError:
            continue
    return None


def cache_dir() -> Path:
    path = user_root() / CACHE_DIR_NAME
    path.mkdir(parents=True, exist_ok=True)
    return path


def settings_path() -> Path:
    return user_root() / SETTINGS_NAME


def load_settings() -> dict:
    path = settings_path()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save_settings(data: dict) -> None:
    path = settings_path()
    temp = path.with_suffix(".tmp")
    try:
        temp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(temp, path)
    except OSError:
        try:
            temp.unlink(missing_ok=True)
        except OSError:
            pass


def game_user_missions(game: Path) -> Path:
    """官方客户端与整合版的用户任务目录都在游戏根目录下。"""
    return Path(game) / "UserMissions"


def default_out_dir() -> Path:
    return user_root() / "UserMissions"


def looks_like_game(path: Path) -> bool:
    """游戏根目录：有任务归档，且是正式客户端或整合版。"""
    try:
        path = Path(path)
        if not (path / "mis.vromfs.bin").is_file():
            return False
        return ((path / "win64" / "aces.exe").is_file()
                or (path / "aces.vromfs.bin").is_file()
                or (path / ".wtx").is_dir())
    except OSError:
        return False


def find_game_dir(start: Path | None = None) -> Path | None:
    """显式目录（含向上一层）→ 设置 → 环境变量 → 常见安装位置。"""
    tried: list[Path] = []
    if start is not None:
        tried.append(Path(start))
    for key in ("WT_GAME_DIR", "WT_ROOT"):
        env = os.environ.get(key, "").strip()
        if env:
            tried.append(Path(env))
    saved = load_settings().get("game_dir")
    if saved:
        tried.append(Path(saved))
    tried.extend(Path(item) for item in (
        r"D:\Program Files\WarThunder", r"C:\Program Files\WarThunder",
        r"D:\SteamLibrary\steamapps\common\War Thunder",
        r"C:\Program Files (x86)\Steam\steamapps\common\War Thunder"))
    for base in tried:
        try:
            for parent in [base, *base.parents]:
                if looks_like_game(parent):
                    return parent.resolve()
        except OSError:
            continue
    return None
