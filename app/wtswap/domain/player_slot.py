"""在任务 section 里定位玩家单位。

玩家组由 `mission_settings.player.wing` 指名，单位名不一定叫 "player"。
只认 name=="player" 会漏掉一半任务（实测 69/136）；按 wing 精确匹配命中 156/158，
剩下 2 个是没有玩家机的相机基准图。
"""

from __future__ import annotations

from dataclasses import dataclass

from ..blkio.codec import as_int, first
from ..models import KIND_AIR

UNIT_KINDS = (KIND_AIR, "tankModels", "ships")


@dataclass(frozen=True)
class PlayerSlot:
    kind: str
    index: int
    model: str
    weapons: str
    count: int
    name: str
    army: int

    def to_dict(self) -> dict:
        return {"kind": self.kind, "index": self.index, "model": self.model,
                "weapons": self.weapons, "count": self.count,
                "name": self.name, "army": self.army}


def find_player_slot(section) -> PlayerSlot | None:
    try:
        units = section["units"][0]
    except (KeyError, IndexError, TypeError):
        return None

    settings = section["mission_settings"][0] if "mission_settings" in section else {}
    player = first(settings, "player") or {}
    wing = str(first(player, "wing") or "")
    army = as_int(first(player, "army"))

    groups = [(kind, index, unit) for kind in UNIT_KINDS if kind in units
              for index, unit in enumerate(units[kind])]

    def build(kind, index, unit) -> PlayerSlot:
        props = unit["props"][0] if "props" in unit else {}
        return PlayerSlot(
            kind=kind, index=index,
            model=str(first(unit, "unit_class") or ""),
            weapons=str(first(unit, "weapons") or ""),
            count=as_int(first(props, "count")) or 1,
            name=str(first(unit, "name") or ""),
            army=as_int(first(props, "army")),
        )

    if wing:
        for kind, index, unit in groups:
            if str(first(unit, "name") or "") == wing:
                return build(kind, index, unit)
        folded = wing.casefold()
        for kind, index, unit in groups:
            if str(first(unit, "name") or "").casefold() == folded:
                return build(kind, index, unit)

    candidates = [(kind, index, unit) for kind, index, unit in groups
                  if "player" in str(first(unit, "name") or "").casefold()]
    if candidates:
        for kind, index, unit in candidates:
            props = unit["props"][0] if "props" in unit else {}
            if army and as_int(first(props, "army")) == army:
                return build(kind, index, unit)
        return build(*candidates[0])
    return None


def unit_group(section, slot: PlayerSlot):
    """玩家单位节点。"""
    return section["units"][0][slot.kind][slot.index]
