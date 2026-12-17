"""内置数据包：JSON 清单 + 未压缩 fat BLK（zlib 压缩）。

不需要游戏本体、不需要 zstandard、不需要第三方依赖——纯 Python 即可生成任务。
"""

from __future__ import annotations

import json
import zlib
from datetime import datetime
from pathlib import Path

from ..blkio import codec
from ..errors import NoPlayerSlot, PackFormatMismatch
from ..l10n import DictL10n
from ..models import KIND_AIR, Loadout, MissionRow, SourceInfo, Vehicle

PACK_FORMAT = 3


class SnapshotSource:
    kind = "snapshot"

    def __init__(self, data_dir: Path):
        self.data_dir = Path(data_dir).resolve()
        meta_path = self.data_dir / "meta.json"
        if not meta_path.is_file():
            raise PackFormatMismatch(f"数据包缺少 meta.json：{self.data_dir}")
        self._meta = json.loads(meta_path.read_text(encoding="utf-8"))
        fmt = int(self._meta.get("format") or 0)
        if fmt != PACK_FORMAT:
            raise PackFormatMismatch(
                f"内置数据包格式为 {fmt}，本工具需要 {PACK_FORMAT}。"
                "请点「同步数据包」选择游戏目录重新生成一份。",
                detail=str(self.data_dir),
            )
        self.pack_version = str(self._meta.get("pack_version") or "未标注")
        self.game_version = str(self._meta.get("game_version") or "")
        self.version_name = str(self._meta.get("version_name") or "")
        self.version_number = str(self._meta.get("version_number") or "")
        version = " ".join(part for part in (self.version_name, self.version_number) if part)
        self.label = f"内置数据 {version or self.pack_version}"
        self._missions = [MissionRow.from_dict(row) for row in json.loads(
            (self.data_dir / "missions.json").read_text(encoding="utf-8"))]
        vehicles = json.loads((self.data_dir / "vehicles.json").read_text(encoding="utf-8"))
        self._vehicles = {
            kind: [Vehicle(row["model"], row.get("cn", ""), row.get("weapons", ""))
                   for row in rows]
            for kind, rows in vehicles.items()
        }
        raw_loadouts = json.loads((self.data_dir / "loadouts.json").read_text(encoding="utf-8"))
        self._loadouts = {
            key: [Loadout(row["name"], row.get("label") or row["name"],
                          tuple(row.get("slots") or ()), bool(row.get("default")),
                          row.get("blk", ""), tuple(row.get("mods") or ()))
                  for row in rows]
            for key, rows in raw_loadouts.items()
        }
        self._key_by_path = {row.path: row.key for row in self._missions if row.key}
        self._loadout_cache: dict[str, list[Loadout]] = {}
        self.lang = DictL10n(json.loads(
            (self.data_dir / "lang.json").read_text(encoding="utf-8")))

    # ---------- 基础 ----------
    def info(self) -> SourceInfo:
        return SourceInfo(
            kind=self.kind, label=self.label, pack_version=self.pack_version,
            game_version=self.game_version, version_name=self.version_name,
            version_number=self.version_number,
            exported_at=str(self._meta.get("exported_at") or ""),
            missions=len([row for row in self._missions if row.kind == KIND_AIR]),
            vehicles={kind: len(rows) for kind, rows in self._vehicles.items()},
            loadouts=int(self._meta.get("loadouts") or 0),
            total_bytes=int(self._meta.get("bytes") or 0), mode="snapshot",
            pack_format=PACK_FORMAT,
        )

    def missions(self, *, include_ground: bool = False) -> list[MissionRow]:
        return [row for row in self._missions
                if include_ground or row.kind == KIND_AIR]

    def raw(self, path: str):
        key = self._key_by_path.get(path)
        if key is None:
            raise NoPlayerSlot(f"数据包里没有任务：{path}")
        blob = (self.data_dir / "missions" / f"{key}.blk.z").read_bytes()
        return codec.section_from_fat(zlib.decompress(blob))

    def text(self, path: str) -> str:
        return codec.to_text(self.raw(path))

    # ---------- 载具 ----------
    def vehicles(self, kind: str = KIND_AIR) -> list[Vehicle]:
        return list(self._vehicles.get(kind, []))

    def _key(self, kind: str, model: str) -> str:
        return f"{kind}:{model.casefold()}"

    def loadouts(self, model: str, kind: str = KIND_AIR) -> list[Loadout]:
        key = self._key(kind, model)
        if key not in self._loadout_cache:
            self._loadout_cache[key] = list(self._loadouts.get(key, []))
        return self._loadout_cache[key]

    def default_preset(self, model: str, kind: str = KIND_AIR) -> str:
        for row in self.loadouts(model, kind):
            if row.default:
                return row.name
        return f"{model}_default"

    def has_model(self, model: str, kind: str = KIND_AIR) -> bool:
        target = model.casefold()
        return any(row.model.casefold() == target for row in self._vehicles.get(kind, []))


def pack_stamp(root: Path, archive_name: str = "mis.vromfs.bin") -> tuple[str, str]:
    """数据包版本号与游戏版本指纹。

    版本号取任务库归档的日期（YYYY.MM.DD），跨机器可读、不依赖工具版本。
    """
    try:
        stat = (Path(root) / archive_name).stat()
    except OSError:
        return datetime.now().strftime("%Y.%m.%d"), ""
    day = datetime.fromtimestamp(stat.st_mtime)
    return day.strftime("%Y.%m.%d"), f"{day.strftime('%Y-%m-%d')} · {stat.st_size / 1024 / 1024:.0f}MB"
