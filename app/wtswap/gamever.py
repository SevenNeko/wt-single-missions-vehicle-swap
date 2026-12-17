"""游戏版本标识：从归档头读取版本号 + 大版本中文名对照。

版本号格式如 `2.61.0.71`，来自 `VRFx` 归档前 24 字节头里偏移 20 的 4 字节版本包；
大版本中文名（如 2.61「鹰之暗影」）不在游戏文件里，靠 `VERSION_NAMES` 对照，
大更时加一行，或导出时用 `version_name=` 显式指定。
"""

from __future__ import annotations

import struct
from pathlib import Path

# 大版本号（主.次）→ 官方中文名（官网更新公告用名）
VERSION_NAMES: dict[str, str] = {
    "2.61": "鹰之暗影",
    "2.63": "幽灵 35",
}

# 读取顺序与 WTX 一致：gui → aces → mis
_VERSION_ARCHIVES = ("gui.vromfs.bin", "aces.vromfs.bin", "mis.vromfs.bin")


def read_game_version(root: Path) -> str:
    """从游戏根目录的 VRFx 归档头读取客户端版本号；读不到返回空串。"""
    root = Path(root)
    for name in _VERSION_ARCHIVES:
        try:
            with (root / name).open("rb") as stream:
                header = stream.read(24)
        except OSError:
            continue
        if len(header) == 24 and header[:4] == b"VRFx":
            packed = struct.unpack_from("<I", header, 20)[0]
            if packed:
                return ".".join(str(part) for part in packed.to_bytes(4, "big"))
    return ""


def version_name(number: str) -> str:
    """按版本号查出大版本中文名（只看 主.次 两段）；查不到返回空串。"""
    parts = (number or "").strip().split(".")
    return VERSION_NAMES.get(".".join(parts[:2]), "")


def version_text(name: str, number: str, fallback: str = "") -> str:
    """显示用版本文案：`名字 版本号`；都没有时退回 fallback。"""
    text = " ".join(part for part in ((name or "").strip(), (number or "").strip()) if part)
    return text or (fallback or "")
