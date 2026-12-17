"""游戏归档数据源：直接读 `mis / aces / lang.vromfs.bin`。

只在两种场景用：玩家点「同步数据包」，或命令行显式 `--root` 看实时数据。
生成任务本身不依赖它。
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from .. import paths
from ..blkio import codec, has_zstandard
from ..domain.loadouts import common_token_prefix, is_placeholder, short_label, tokens
from ..domain.player_slot import find_player_slot
from ..errors import ArchiveUnavailable, NoPlayerSlot
from ..gamever import read_game_version, version_name as lookup_version_name
from ..l10n import ArchiveL10n
from ..models import KIND_AIR, Loadout, MissionRow, SourceInfo, Vehicle
from .snapshot import pack_stamp

MIS_VROMFS = "mis.vromfs.bin"
ACES_VROMFS = "aces.vromfs.bin"
FLIGHTMODEL_ROOT = "gamedata/flightmodels/"
SINGLE_ROOT = "gamedata/missions/singlemissions/"
CAMPAIGN_ROOT = "gamedata/missions/historic_campaign/"


class ArchiveSource:
    kind = "archive"

    def __init__(self, root: Path):
        found = paths.find_game_dir(root)
        if found is None:
            raise ArchiveUnavailable(f"不是有效的游戏目录：{root}")
        if not has_zstandard():
            raise ArchiveUnavailable(
                "当前环境没有 zstandard，无法读取游戏归档。\n"
                "请使用发布版 exe（已内置），或在源码环境安装 zstandard。")
        self.root = found
        self.label = str(found)
        self._archive = self._open(MIS_VROMFS)
        self._entries = {entry.name: entry for entry in self._archive.entries}
        self._aces = None
        self._aces_index: dict[str, str] | None = None
        self._scan: dict[str, str] | None = None
        self._rows: list[MissionRow] | None = None
        self._preset_cache: dict[str, tuple[list[str], str]] = {}
        self._slot_cache: dict[str, dict[int, dict[str, str]]] = {}
        self.lang = ArchiveL10n(found)
        self.pack_version, self.game_version = pack_stamp(found, MIS_VROMFS)
        self.version_number = read_game_version(found)
        self.version_name = lookup_version_name(self.version_number)

    # ---------- 归档 ----------
    def _open(self, name: str):
        from archives import VromfsArchive

        path = self.root / name
        if not path.is_file():
            raise ArchiveUnavailable(f"游戏目录缺少 {name}：{self.root}")
        return VromfsArchive(path)

    def _aces_archive(self):
        if self._aces is None:
            self._aces = self._open(ACES_VROMFS)
            self._aces_index = {entry.name.casefold(): entry.name
                                for entry in self._aces.entries}
        return self._aces

    def _aces_blk(self, name: str):
        self._aces_archive()
        real = (self._aces_index or {}).get(name.casefold())
        if real is None:
            return None
        return codec.decode_archive(self._aces, real)

    # ---------- 基础 ----------
    def info(self) -> SourceInfo:
        vehicles = {}
        if self._scan is not None:
            vehicles = {KIND_AIR: len(self._scan)}
        return SourceInfo(
            kind=self.kind, label=self.label, pack_version=self.pack_version,
            game_version=self.game_version, version_name=self.version_name,
            version_number=self.version_number,
            exported_at=datetime.now().strftime("%Y-%m-%d %H:%M"),
            missions=len(self.missions()),
            vehicles=vehicles,
            loadouts=len(self._scan or {}),
            mode="archive",
        )

    def mission_paths(self) -> list[str]:
        return sorted(name for name in self._entries
                      if name.startswith((SINGLE_ROOT, CAMPAIGN_ROOT))
                      and name.endswith(".blk"))

    def raw(self, path: str):
        if path not in self._entries:
            raise NoPlayerSlot(f"归档里没有任务：{path}")
        return codec.decode_archive(self._archive, path)

    def text(self, path: str) -> str:
        return codec.to_text(self.raw(path))

    def missions(self, *, include_ground: bool = False) -> list[MissionRow]:
        if self._rows is None:
            rows: list[MissionRow] = []
            for path in self.mission_paths():
                try:
                    slot = find_player_slot(self.raw(path))
                except Exception:
                    continue
                if not slot:
                    continue
                name_cn, _ = self.lang.mission_name(path)
                chapter, chapter_cn = self._chapter_of(path)
                rows.append(MissionRow(
                    path=path, file=path.rsplit("/", 1)[-1], chapter=chapter,
                    chapter_cn=chapter_cn, name_cn=name_cn, model=slot.model,
                    model_cn=self.lang.unit_name(slot.model) or slot.model,
                    kind=slot.kind, count=slot.count,
                ))
            rows.sort(key=lambda row: (0 if row.chapter_cn else 1,
                                       row.chapter_cn or row.chapter, row.name_cn))
            self._rows = rows
        return [row for row in self._rows if include_ground or row.kind == KIND_AIR]

    def _chapter_of(self, path: str) -> tuple[str, str]:
        if path.startswith(CAMPAIGN_ROOT):
            parts = path[len(CAMPAIGN_ROOT):].split("/")
            campaign = parts[0] if parts else ""
            theater = parts[1] if len(parts) > 1 else campaign
            chapter = f"{campaign}/{theater}"
            cn = " · ".join(filter(None, (self.lang.campaign_name(campaign),
                                          self.lang.chapter_name(theater))))
            return chapter, cn or chapter
        chapter = path[len(SINGLE_ROOT):].split("/")[0]
        return chapter, self.lang.chapter_name(chapter)

    # ---------- 载具 ----------
    def _model_presets(self, model: str) -> tuple[list[str], str]:
        """某机型的预设名列表与默认项；结果按机型缓存。"""
        key = model.casefold()
        if key in self._preset_cache:
            return self._preset_cache[key]
        names: list[str] = []
        section = self._aces_blk(f"{FLIGHTMODEL_ROOT}{model}.blk")
        if section is not None and "weapon_presets" in section:
            for node in section["weapon_presets"]:
                for _key, block in codec.pairs(node):
                    name = codec.first(block, "name")
                    if name:
                        names.append(str(name))
        default = next((n for n in names if n.casefold().endswith("_default")), "")
        if not default and names:
            default = names[0]
        self._preset_cache[key] = (names, default)
        return names, default

    def _scan_models(self) -> dict[str, str]:
        """扫描全部空战单位定义，得到 机型 → 默认挂载。结果落盘缓存。"""
        if self._scan is not None:
            return self._scan
        stamp = ""
        try:
            stat = (self.root / ACES_VROMFS).stat()
            stamp = f"{int(stat.st_mtime)}-{stat.st_size}"
        except OSError:
            pass
        cache = paths.cache_dir() / f"armada-{stamp}.json"
        if stamp and cache.is_file():
            try:
                self._scan = json.loads(cache.read_text(encoding="utf-8"))
                return self._scan
            except (OSError, ValueError):
                pass

        self._aces_archive()
        prefix = FLIGHTMODEL_ROOT.casefold()
        models: list[str] = []
        for real in (self._aces_index or {}).values():
            low = real.casefold()
            if not low.startswith(prefix) or not low.endswith(".blk"):
                continue
            rest = real[len(FLIGHTMODEL_ROOT):]
            if "/" in rest:          # weaponpresets/ 子目录，不是机型
                continue
            models.append(Path(rest).stem)
        found: dict[str, str] = {}
        for model in sorted(models):
            names, default = self._model_presets(model)
            if names and not is_placeholder(model):
                found[model] = default
        self._scan = found
        if stamp:
            try:
                cache.write_text(json.dumps(found, ensure_ascii=False), encoding="utf-8")
            except OSError:
                pass
        return found

    def vehicles(self, kind: str = KIND_AIR) -> list[Vehicle]:
        if kind != KIND_AIR:
            return []
        scan = self._scan_models()
        rows = [Vehicle(model, self.lang.unit_name(model), default)
                for model, default in scan.items()]
        rows.sort(key=lambda row: (row.cn or row.model).casefold())
        return rows

    def loadouts(self, model: str, kind: str = KIND_AIR) -> list[Loadout]:
        if kind != KIND_AIR:
            return []
        names, default = self._model_presets(model)
        section = self._aces_blk(f"{FLIGHTMODEL_ROOT}{model}.blk")
        if section is None:
            return []
        rows: list[Loadout] = []
        if "weapon_presets" in section:
            for node in section["weapon_presets"]:
                for _key, block in codec.pairs(node):
                    name = codec.first(block, "name")
                    blk = codec.first(block, "blk")
                    if not name:
                        continue
                    rows.append(Loadout(str(name), short_label(str(name), model),
                                        (), False, str(blk or "")))
        if default and default.casefold() not in {row.name.casefold() for row in rows}:
            rows.insert(0, Loadout(default, short_label(default, model)))
        rows = [Loadout(row.name, row.label,
                        tuple(self._preset_slots(row.blk, model)),
                        row.name.casefold() == default.casefold(), row.blk,
                        tuple(self._preset_mods(model, row.blk)))
                for row in rows]
        rows.sort(key=lambda row: (not row.default, row.name.casefold()))
        prefix = common_token_prefix([row.name for row in rows])
        if prefix:
            fixed: list[Loadout] = []
            for row in rows:
                if row.label == row.name:
                    parts = tokens(row.name)
                    if len(parts) > prefix:
                        row = Loadout(row.name, "_".join(parts[prefix:]), row.slots,
                                      row.default, row.blk, row.mods)
                fixed.append(row)
            rows = fixed
        return rows

    def _preset_slots(self, blk: str, model: str = "") -> list[str]:
        if not blk:
            return []
        try:
            section = self._aces_blk(blk)
        except Exception:
            return []
        if section is None:
            return []
        return [str(preset) for preset, _slot in self._preset_weapons(section)]

    def _preset_weapons(self, section) -> list[tuple[str, int]]:
        """预设文件正文：一串 `Weapon{ slot:i=N preset:t="..." }`。"""
        result: list[tuple[str, int]] = []
        for _key, block in codec.pairs(section):
            preset = codec.first(block, "preset")
            if not preset:
                continue
            result.append((str(preset), codec.as_int(codec.first(block, "slot"))))
        return result

    def _slot_table(self, model: str) -> dict[int, dict[str, str]]:
        """机型挂点表：slot 序号 → {武器预设名: 需要的改装件}。

        挂点武器在 `WeaponSlots.WeaponSlot.WeaponPreset` 上带 `reqModification`；
        不装这个改装件，任务里就不会给玩家挂上这门武器。结果按机型缓存。
        """
        key = model.casefold()
        cached = self._slot_cache.get(key)
        if cached is not None:
            return cached
        table: dict[int, dict[str, str]] = {}
        section = self._aces_blk(f"{FLIGHTMODEL_ROOT}{model}.blk")
        slots_node = None
        if section is not None and "WeaponSlots" in section:
            slots_node = codec.first(section, "WeaponSlots")
        if slots_node is not None:
            for name, slot in codec.pairs(slots_node):
                if str(name) != "WeaponSlot":
                    continue
                index = codec.as_int(codec.first(slot, "index"))
                weapons = table.setdefault(index, {})
                for child_name, preset in codec.pairs(slot):
                    if str(child_name) != "WeaponPreset":
                        continue
                    preset_name = codec.first(preset, "name")
                    if not preset_name:
                        continue
                    weapons[str(preset_name)] = str(codec.first(preset, "reqModification") or "")
        self._slot_cache[key] = table
        return table

    def _preset_mods(self, model: str, blk: str) -> list[str]:
        """这套挂载需要的改装件：按 (挂点, 武器) 反查 reqModification。"""
        if not blk:
            return []
        try:
            section = self._aces_blk(blk)
        except Exception:
            return []
        if section is None:
            return []
        table = self._slot_table(model)
        found: list[str] = []
        for preset_name, slot in self._preset_weapons(section):
            mod = (table.get(slot) or {}).get(preset_name, "")
            if mod and mod not in found:
                found.append(mod)
        return found

    def default_preset(self, model: str, kind: str = KIND_AIR) -> str:
        if kind != KIND_AIR:
            return ""
        scan = self._scan_models()
        if model in scan:
            return scan[model]
        names, default = self._model_presets(model)
        return default or (names[0] if names else "")

    def has_model(self, model: str, kind: str = KIND_AIR) -> bool:
        if kind != KIND_AIR:
            return False
        names, _default = self._model_presets(model)
        return bool(names)
