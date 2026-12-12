"""用例层：查询 + 生成。

生成流程固定为：取 section → 定位玩家槽 → 改字段 → 命名 → 序列化 → 断言 →
原子写出。任何一步失败都不留下半截文件。
"""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
from copy import deepcopy
from datetime import datetime
from pathlib import Path

from . import paths
from .blkio import codec
from .domain.naming import plan_names
from .domain.loadouts import file_tag, short_label
from .domain.player_slot import find_player_slot, unit_group
from .errors import NoPlayerSlot, OutputExists, SwapError, UnknownPreset, UnknownVehicle
from .models import (KIND_AIR, WING_KEEP, WING_SPLIT, BuildRequest, BuildResult,
                     Loadout, MissionRow, Vehicle)

CAMPAIGN_ROOT = "gamedata/missions/historic_campaign/"


class BuildService:
    def __init__(self, source, *, default_out: Path | None = None):
        self.source = source
        self.default_out = Path(default_out) if default_out else paths.default_out_dir()
        self._manifest_path = paths.user_root() / "generated.json"

    # ---------- 查询 ----------
    def missions(self, *, include_ground: bool = False) -> list[MissionRow]:
        return self.source.missions(include_ground=include_ground)

    def vehicles(self, kind: str = KIND_AIR) -> list[Vehicle]:
        return self.source.vehicles(kind)

    def loadouts(self, model: str, kind: str = KIND_AIR) -> list[Loadout]:
        return self.source.loadouts(model, kind)

    # ---------- 生成 ----------
    def preview(self, request: BuildRequest) -> BuildResult:
        return self._build(request, write=False)

    def build(self, request: BuildRequest) -> BuildResult:
        return self._build(request, write=True)

    def _build(self, request: BuildRequest, *, write: bool) -> BuildResult:
        if request.wing not in (WING_SPLIT, WING_KEEP):
            raise SwapError("僚机模式只能是 split 或 keep")

        section = self.source.raw(request.mission)
        slot = find_player_slot(section)
        if slot is None:
            raise NoPlayerSlot("该任务没有玩家槽位")

        units_root = section["units"][0]
        units = unit_group(section, slot)
        props = units["props"][0] if "props" in units else None

        if "mission_settings" not in section or "mission" not in section["mission_settings"][0]:
            raise SwapError("任务缺少 mission_settings.mission 元数据")

        metadata = section["mission_settings"][0]["mission"][0]
        retyped = False
        if request.mission.startswith(CAMPAIGN_ROOT) and "type" in metadata:
            codec.put_str(metadata, "type", "singleMission")
            retyped = True

        original_model = slot.model
        original_weapons = slot.weapons
        if not original_weapons and original_model:
            original_weapons = self.source.default_preset(original_model, slot.kind)
        count = slot.count
        wing_count = max(0, count - 1)
        copy_mode = not request.vehicle
        split = False
        picked_label = ""

        kind = slot.kind
        if copy_mode:
            model = original_model
            weapons = original_weapons or self.source.default_preset(model, kind)
            default_weapons = weapons
        else:
            model = str(request.vehicle)
            if not self.source.has_model(model, kind) and not request.allow_unknown:
                raise UnknownVehicle(
                    f"载具 {model} 不在可用清单里（没有武器预设）。"
                    "请确认代号拼写，或加 --force 强制使用。")
            default_weapons = self.source.default_preset(model, kind)
            weapons = default_weapons
            if request.preset:
                available = {row.name.casefold(): row for row in self.loadouts(model, kind)}
                picked = available.get(request.preset.casefold())
                if picked is None:
                    names = "、".join(row.name for row in self.loadouts(model, kind)[:12])
                    raise UnknownPreset(f"{model} 没有挂载预设 {request.preset}。可用：{names}")
                weapons = picked.name
                picked_label = picked.label or short_label(picked.name, model)

            codec.put_str(units, "unit_class", model)
            codec.put_str(units, "weapons", weapons)
            # applyAllMods 决定这架单位算不算「完全体」：yes 按全部改装已安装处理，
            # no 就是白板（性能、可用挂载都按未改装算）。原单位（多为二战机）带着 no，
            # 换型时按玩家选的那档统一改写。
            codec.put_bool(units, "applyAllMods", request.fully_upgraded)
            if request.fully_upgraded:
                for mod in self._preset_mods(model, weapons, kind):
                    codec.append_str(units, "modification", mod)
            for index in range(4):
                if f"bulletsCount{index}" in units:
                    codec.put_int(units, f"bulletsCount{index}", 0)

            split = (request.wing == WING_SPLIT and wing_count > 0 and props is not None)
            if split:
                wingman = deepcopy(units)
                codec.put_str(wingman, "name",
                              codec.unique_name(units_root[kind],
                                                f"{slot.name or 'player'}_ai"))
                codec.put_str(wingman, "unit_class", original_model)
                codec.put_str(wingman, "weapons", original_weapons
                              or self.source.default_preset(original_model, kind))
                wing_props = wingman["props"][0]
                codec.put_int(wing_props, "count", wing_count)
                codec.put_int(wing_props, "numInWing",
                              codec.as_int(codec.first(wing_props, "numInWing")) or wing_count)
                units_root[kind].append(wingman)
                codec.put_int(props, "count", 1)
                codec.put_int(props, "numInWing", 1)
            elif props is not None:
                codec.put_int(props, "count", count)

        stem = Path(request.mission).stem
        title_cn, _ = self.source.lang.mission_name(request.mission)
        model_cn = self.source.lang.unit_name(model) or model
        new_name, display, short = plan_names(
            stem=stem, title_cn=title_cn, model=model, model_cn=model_cn,
            weapons=weapons, default_weapons=default_weapons,
            file_tag=file_tag(weapons, model) if model else "",
            display_label=picked_label or (short_label(weapons, model) if model else ""),
            wing_count=wing_count, split=split, copy_mode=copy_mode,
            locname=request.locname,
            stock=bool(model) and not request.fully_upgraded,
        )

        metadata = section["mission_settings"][0]["mission"][0]
        metadata = section["mission_settings"][0]["mission"][0]
        codec.put_str(metadata, "name", new_name)
        codec.put_str(metadata, "locName", display)

        text = codec.to_text(section)
        if not copy_mode:
            if not _contains_unit(text, model):
                raise SwapError("序列化后未找到替换后的 unit_class，已中止")
            if split and not _contains_unit(text, original_model):
                raise SwapError("拆分后未找到保留的原机型僚机，已中止")
        if text.count("{") != text.count("}"):
            raise SwapError("生成结果括号不平衡，已中止（单位组结构可能异常）")

        out_dir = Path(request.out_dir) if request.out_dir else self.default_out
        destination = out_dir / f"{new_name}.blk"
        exists = destination.exists()
        if write:
            if exists and not request.overwrite:
                raise OutputExists(f"目标已存在：{destination.name}", destination)
            _write_blk(destination, text)
            self._remember(destination, request, model, weapons, split, wing_count)

        return BuildResult(
            mission=request.mission, name=new_name, display=display,
            output=destination, original_model=original_model, model=model,
            model_cn=model_cn, weapons=weapons, default_weapons=default_weapons,
            custom_loadout=(not copy_mode) and weapons.casefold() != default_weapons.casefold(),
            kind=kind, wing=WING_SPLIT if split else WING_KEEP,
            wingmen=wing_count if split else 0, copy=copy_mode,
            from_campaign=request.mission.startswith(CAMPAIGN_ROOT),
            mission_type="singleMission" if retyped else "",
            written=write, exists=exists, fully_upgraded=request.fully_upgraded,
        )

    # ---------- 生成清单 ----------
    def generated(self) -> list[dict]:
        """清单里的产物，附带「还在不在」「有没有被改过」的现场状态。"""
        return [self._inspect(entry) for entry in self._manifest_entries()]

    def clean_generated(self, outputs=None, *, keep_modified: bool = True) -> dict:
        """按清单删产物＝还原。

        只删清单里记过的文件，不猜后缀、不碰目录；被外部改过的默认留下
        （`keep_modified=False` 才强制删）。文件已不在的条目顺带清掉。
        """
        targets = {str(Path(item)) for item in outputs} if outputs else None
        removed: list[str] = []
        skipped: list[str] = []
        missing: list[str] = []
        remaining: list[dict] = []
        for entry in self._manifest_entries():
            output = entry.get("output") or ""
            if targets is not None and output not in targets:
                remaining.append(entry)
                continue
            state = self._inspect(entry)
            if not state["exists"]:
                missing.append(output)
                continue
            if keep_modified and state["modified"]:
                skipped.append(output)
                remaining.append(entry)
                continue
            try:
                Path(output).unlink()
            except OSError:
                skipped.append(output)
                remaining.append(entry)
                continue
            removed.append(output)
        self._save_manifest(remaining)
        return {"removed": removed, "skipped": skipped, "missing": missing}

    def _manifest_entries(self) -> list[dict]:
        try:
            data = json.loads(self._manifest_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return []
        entries = data.get("files") if isinstance(data, dict) else None
        return [entry for entry in entries or [] if isinstance(entry, dict)]

    def _inspect(self, entry: dict) -> dict:
        output = Path(entry.get("output") or "")
        exists = bool(str(output) and output.is_file())
        digest = ""
        if exists:
            digest = hashlib.sha256(output.read_bytes()).hexdigest()
        recorded = str(entry.get("sha256") or "")
        return {**entry, "exists": exists, "sha256_now": digest,
                "modified": bool(exists and recorded and digest != recorded)}

    def _save_manifest(self, entries: list[dict]) -> None:
        _atomic_write(self._manifest_path,
                      json.dumps({"files": entries[-500:]}, ensure_ascii=False,
                                 indent=1).encode("utf-8"))

    def _preset_mods(self, model: str, weapons: str, kind: str) -> tuple[str, ...]:
        """选中挂载需要的改装件。

        挂点武器在机型定义里带 `reqModification`（如 A-10 的 `us_gbu_8`）；
        任务里不写明这些改装，引擎就不会装挂点武器，玩家拿到一架空机。
        """
        target = (weapons or "").casefold()
        if not target:
            return ()
        for row in self.loadouts(model, kind):
            if row.name.casefold() == target:
                return row.mods
        return ()

    def _remember(self, destination: Path, request: BuildRequest, model: str,
                  weapons: str, split: bool, wing_count: int) -> None:
        """记录工具写过的文件，卸载/还原时按清单删除，不靠后缀猜。"""
        try:
            data = json.loads(self._manifest_path.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                data = {}
        except (OSError, ValueError):
            data = {}
        entries = data.get("files") or []
        raw = destination.read_bytes()
        entries.append({
            "output": str(destination),
            "mission": request.mission,
            "model": model,
            "weapons": weapons,
            "wing": "split" if split else "keep",
            "wingmen": wing_count,
            "size": len(raw),
            "sha256": hashlib.sha256(raw).hexdigest(),
            "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        })
        data["files"] = entries[-500:]
        _atomic_write(self._manifest_path,
                      json.dumps(data, ensure_ascii=False, indent=1).encode("utf-8"))


def _contains_unit(text: str, model: str) -> bool:
    import re

    return bool(re.search(r'unit_class:t="%s"' % re.escape(model), text))


def _write_blk(destination: Path, text: str) -> None:
    """原子写：先写同目录临时文件，再 replace。

    统一成 CRLF：与 1.2.0 在 Windows 上的输出逐字节一致，跨平台也可复现。
    """
    destination.parent.mkdir(parents=True, exist_ok=True)
    normalized = text.replace("\r\n", "\n").replace("\n", "\r\n")
    _atomic_write(destination, normalized.encode("utf-8"))


def _atomic_write(destination: Path, raw: bytes) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    handle, temp_name = tempfile.mkstemp(prefix=".wtswap-", suffix=".tmp",
                                         dir=str(destination.parent))
    try:
        with os.fdopen(handle, "wb") as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp_name, destination)
    except Exception:
        try:
            os.unlink(temp_name)
        except OSError:
            pass
        raise
