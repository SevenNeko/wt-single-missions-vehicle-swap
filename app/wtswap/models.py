"""数据模型：跨层传递只读结构，不传裸 dict。"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

WING_SPLIT = "split"
WING_KEEP = "keep"

KIND_AIR = "armada"
# 本期仍不提供坦克 / 舰船任务：只想改玩家座机，地面任务不在范围内。
SUPPORTED_KINDS = (KIND_AIR,)


@dataclass(frozen=True)
class SourceInfo:
    kind: str                      # snapshot / archive
    label: str
    pack_version: str = ""
    game_version: str = ""
    version_name: str = ""
    version_number: str = ""
    exported_at: str = ""
    missions: int = 0
    vehicles: dict[str, int] = field(default_factory=dict)
    loadouts: int = 0
    total_bytes: int = 0
    mode: str = "snapshot"
    pack_format: int = 0

    @property
    def version_text(self) -> str:
        """界面显示用：`版本名 版本号`；旧数据包没有版本字段时退回 pack_version。"""
        text = " ".join(part for part in (self.version_name.strip(),
                                          self.version_number.strip()) if part)
        return text or self.pack_version

    def to_dict(self) -> dict:
        return {
            "mode": self.mode,
            "source_label": self.label,
            "pack_version": self.pack_version,
            "game_version": self.game_version,
            "version_name": self.version_name,
            "version_number": self.version_number,
            "exported_at": self.exported_at,
            "missions": self.missions,
            "vehicles": dict(self.vehicles),
            "loadouts": self.loadouts,
            "bytes": self.total_bytes,
            "format": self.pack_format,
        }


@dataclass(frozen=True)
class MissionRow:
    path: str
    file: str
    chapter: str
    chapter_cn: str
    name_cn: str
    model: str
    model_cn: str
    kind: str
    count: int
    key: str = ""

    @classmethod
    def from_dict(cls, row: dict) -> "MissionRow":
        return cls(
            path=row["path"], file=row.get("file") or row["path"].rsplit("/", 1)[-1],
            chapter=row.get("chapter", ""), chapter_cn=row.get("chapter_cn", ""),
            name_cn=row.get("name_cn", ""), model=row.get("model", ""),
            model_cn=row.get("model_cn", ""), kind=row.get("kind", KIND_AIR),
            count=int(row.get("count") or 1), key=row.get("key", ""),
        )

    def to_dict(self) -> dict:
        return {
            "path": self.path, "file": self.file, "chapter": self.chapter,
            "chapter_cn": self.chapter_cn, "name_cn": self.name_cn,
            "model": self.model, "model_cn": self.model_cn,
            "kind": self.kind, "count": self.count, "key": self.key,
        }


@dataclass(frozen=True)
class Vehicle:
    model: str
    cn: str = ""
    weapons: str = ""

    def to_dict(self) -> dict:
        return {"model": self.model, "cn": self.cn, "weapons": self.weapons}


@dataclass(frozen=True)
class Loadout:
    name: str
    label: str
    slots: tuple[str, ...] = ()
    default: bool = False
    blk: str = ""
    # 这套挂载用到的挂点武器分别需要哪个改装件（reqModification）。
    # 任务里不写这些改装，模型就不会给玩家装上挂点武器（A-10 一类尤其明显）。
    mods: tuple[str, ...] = ()

    def to_dict(self) -> dict:
        return {"name": self.name, "label": self.label, "slots": list(self.slots),
                "default": self.default, "blk": self.blk, "mods": list(self.mods)}


@dataclass(frozen=True)
class BuildRequest:
    mission: str
    vehicle: str | None = None
    preset: str | None = None
    wing: str = WING_SPLIT
    locname: str | None = None
    out_dir: Path | None = None
    allow_unknown: bool = False
    overwrite: bool = False
    # 完全体：任务里的这架单位按「全部改装已安装」处理（applyAllMods）。
    # 关掉就是白板，性能与可挂载内容都按未改装算。
    fully_upgraded: bool = True


@dataclass(frozen=True)
class BuildResult:
    mission: str
    name: str
    display: str
    output: Path
    original_model: str
    model: str
    model_cn: str
    weapons: str
    default_weapons: str
    custom_loadout: bool
    kind: str
    wing: str
    wingmen: int
    copy: bool
    from_campaign: bool
    mission_type: str
    written: bool = True
    exists: bool = False
    fully_upgraded: bool = True

    def to_dict(self) -> dict:
        """字段名与 1.2.0 的 CLI JSON 完全一致，老脚本不需要改。"""
        return {
            "mission": self.mission,
            "name": self.name,
            "display": self.display,
            "output": str(self.output),
            "original_model": self.original_model,
            "model": self.model,
            "model_cn": self.model_cn,
            "weapons": self.weapons,
            "preset": self.weapons,
            "default_weapons": self.default_weapons,
            "custom_loadout": self.custom_loadout,
            "kind": self.kind,
            "wing": self.wing,
            "wingmen": self.wingmen,
            "copy": self.copy,
            "from_campaign": self.from_campaign,
            "mission_type": self.mission_type,
            "fully_upgraded": self.fully_upgraded,
        }
