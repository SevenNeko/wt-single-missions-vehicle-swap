"""把游戏归档烤成数据包（format 2）。

只烤空战：任务正文、机型表、每机型的全部挂载组合、四张中文表。
任务正文用「未压缩 fat BLK + zlib」——自带内联名字表，解开只要标准库。
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import zlib
from datetime import datetime
from pathlib import Path

from . import __version__
from .blkio import codec
from .errors import ExportFailed
from .gamever import read_game_version, version_name as lookup_version_name
from .models import KIND_AIR
from .sources.archive import ArchiveSource
from .sources.snapshot import PACK_FORMAT, pack_stamp


def export_pack(root: Path | None, out_dir: Path, *, log=None,
                version_name: str = "") -> dict:
    say = log or (lambda _message: None)
    try:
        source = ArchiveSource(Path(root) if root else Path())
    except Exception as error:
        raise ExportFailed(f"打开游戏归档失败：{error}") from error

    out = Path(out_dir).resolve()
    staging = out.parent / f".{out.name}.new"
    if staging.exists():
        shutil.rmtree(staging)
    (staging / "missions").mkdir(parents=True, exist_ok=True)

    rows = source.missions()
    if not rows:
        raise ExportFailed("没有找到任何带玩家槽位的空战任务")
    say(f"任务 {len(rows)} 个，正在序列化正文…")
    packed: list[dict] = []
    for index, row in enumerate(rows, start=1):
        section = source.raw(row.path)
        key = hashlib.sha1(row.path.encode("utf-8")).hexdigest()[:16]
        (staging / "missions" / f"{key}.blk.z").write_bytes(
            zlib.compress(codec.to_fat_bytes(section), 9))
        packed.append({**row.to_dict(), "key": key})
        if index % 20 == 0 or index == len(rows):
            say(f"  任务 {index}/{len(rows)}")

    candidates = source.vehicles(KIND_AIR)
    if not candidates:
        raise ExportFailed("没有解析到任何可用机型")
    say(f"空战机型 {len(candidates)} 个，正在解析挂载…")
    loadouts: dict[str, list[dict]] = {}
    for index, vehicle in enumerate(candidates, start=1):
        key = f"{KIND_AIR}:{vehicle.model.casefold()}"
        loadouts[key] = [row.to_dict() for row in source.loadouts(vehicle.model, KIND_AIR)]
        if index % 200 == 0 or index == len(candidates):
            say(f"  挂载 {index}/{len(candidates)}")

    (staging / "missions.json").write_text(
        json.dumps(packed, ensure_ascii=False), encoding="utf-8")
    (staging / "vehicles.json").write_text(
        json.dumps({KIND_AIR: [row.to_dict() for row in candidates]}, ensure_ascii=False),
        encoding="utf-8")
    (staging / "loadouts.json").write_text(
        json.dumps(loadouts, ensure_ascii=False), encoding="utf-8")
    (staging / "lang.json").write_text(
        json.dumps(source.lang.dump(), ensure_ascii=False), encoding="utf-8")

    total = sum(item.stat().st_size for item in staging.rglob("*") if item.is_file())
    pack_version, game_version = pack_stamp(source.root)
    number = read_game_version(source.root)
    name = version_name.strip() or lookup_version_name(number)
    meta = {
        "format": PACK_FORMAT,
        "pack_version": pack_version,
        "game_version": game_version,
        "version_name": name,
        "version_number": number,
        "source": "",
        "exported_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "tool_version": __version__,
        "missions": len(packed),
        "vehicles": {KIND_AIR: len(candidates)},
        "loadouts": len(loadouts),
        "preset_source": "unit",
        "bytes": total,
    }
    (staging / "meta.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")

    _swap_into_place(staging, out)
    say(f"完成：{total / 1024 / 1024:.1f}MB → {out}")
    return meta


def _swap_into_place(staging: Path, target: Path) -> None:
    """整包替换：旧目录先改名，新目录到位后再删旧，避免半套数据。"""
    backup = target.parent / f".{target.name}.old"
    if backup.exists():
        shutil.rmtree(backup)
    if target.exists():
        os.replace(target, backup)
    try:
        os.replace(staging, target)
    except Exception:
        if backup.exists() and not target.exists():
            os.replace(backup, target)
        raise
    if backup.exists():
        shutil.rmtree(backup, ignore_errors=True)
