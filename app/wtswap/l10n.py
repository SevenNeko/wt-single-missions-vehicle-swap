"""官方语言表：任务名、载具名、章节名。

两个数据源共用同一套查询接口：
- `ArchiveL10n` 直接从 `lang.vromfs.bin` 读（同步数据包、实时归档模式）；
- `DictL10n` 读数据包里的 `lang.json`（内置数据包模式，不碰归档）。
"""

from __future__ import annotations

import re
from pathlib import Path

LANG_VROMFS = "lang.vromfs.bin"
# 零宽排版字符 + 私用区图标（付费标记之类，tkinter 里显示成方块）
_FORMAT_CHARS = re.compile(r"[\u200b-\u200f\u202a-\u202e\ufeff\ue000-\uf8ff]")


def clean(text: str) -> str:
    """去掉零宽字符与图标字形，把不换行空格 / 全角空格换成普通空格。"""
    return _FORMAT_CHARS.sub("", text).replace("\u00a0", " ").replace("\u3000", " ").strip()


class L10n:
    """查询接口约定；两个实现只差数据来源。"""

    def mission_name(self, path: str) -> tuple[str, str]:  # (显示名, 中文)
        raise NotImplementedError

    def unit_name(self, model: str) -> str:
        raise NotImplementedError

    def chapter_name(self, folder: str) -> str:
        raise NotImplementedError

    def campaign_name(self, campaign: str) -> str:
        raise NotImplementedError

    def shop_models(self) -> list[str]:
        return []

    def dump(self) -> dict[str, dict[str, str]]:
        return {"missions": {}, "units": {}, "chapters": {}, "campaigns": {}}


class DictL10n(L10n):
    """数据包里的扁平字典（key 已 casefold）。"""

    def __init__(self, data: dict):
        def fold(table: dict) -> dict:
            return {str(key).casefold(): clean(str(value))
                    for key, value in (table or {}).items() if value}

        self._missions = fold(data.get("missions"))
        self._units = fold(data.get("units"))
        self._chapters = fold(data.get("chapters"))
        self._campaigns = fold(data.get("campaigns"))

    def mission_name(self, path: str) -> tuple[str, str]:
        stem = Path(path).stem.casefold()
        chinese = self._missions.get(stem, "")
        return (chinese or stem), chinese

    def unit_name(self, model: str) -> str:
        return self._units.get(model.casefold(), "")

    def chapter_name(self, folder: str) -> str:
        return self._chapters.get(folder.casefold(), "")

    def campaign_name(self, campaign: str) -> str:
        return self._campaigns.get(campaign.casefold(), "")

    def dump(self) -> dict[str, dict[str, str]]:
        return {"missions": dict(self._missions), "units": dict(self._units),
                "chapters": dict(self._chapters), "campaigns": dict(self._campaigns)}


class ArchiveL10n(L10n):
    """官方语言包只读视图；缺列时自动退回英文。"""

    def __init__(self, root: Path):
        self.root = Path(root)
        self._archive = None
        self._missions: dict[str, str] | None = None
        self._units: dict[str, str] | None = None
        self._chapters: dict[str, str] | None = None
        self._campaigns: dict[str, str] | None = None
        self._shop: set[str] = set()

    def _rows(self, entry: str) -> dict[str, tuple[str, str]]:
        if self._archive is None:
            path = self.root / LANG_VROMFS
            if not path.is_file():
                return {}
            from archives import VromfsArchive
            self._archive = VromfsArchive(path)
        table = {item.name: item for item in self._archive.entries}
        if entry not in table:
            return {}
        text = self._archive.read(table[entry]).decode("utf-8", "replace")
        result: dict[str, tuple[str, str]] = {}
        for line in text.splitlines()[1:]:
            if not line.startswith('"'):
                continue
            cols = line.split('";"')
            key = cols[0].strip('"')
            english = clean(cols[1]) if len(cols) > 1 else ""
            chinese = clean(cols[10]) if len(cols) > 10 else ""
            if key and key not in result:
                result[key] = (english, chinese)
        return result

    def mission_name(self, path: str) -> tuple[str, str]:
        if self._missions is None:
            self._missions = {}
            for table in ("lang/missions_single.csv", "lang/missions_campaign.csv"):
                for key, (english, chinese) in self._rows(table).items():
                    if key.startswith("missions/") and key.count("/") == 1:
                        self._missions[key[len("missions/"):].casefold()] = chinese or english
        stem = Path(path).stem.casefold()
        chinese = self._missions.get(stem, "")
        return (chinese or stem), chinese

    def _ensure_units(self) -> None:
        if self._units is not None:
            return
        self._units = {}
        for key, (english, chinese) in self._rows("lang/units.csv").items():
            if key.endswith("_shop"):
                base = key[: -len("_shop")]
                self._shop.add(base)
            elif key.endswith("_0"):
                base = key[: -len("_0")]
            else:
                continue
            value = chinese or english
            if value and base.casefold() not in self._units:
                self._units[base.casefold()] = value

    def unit_name(self, model: str) -> str:
        self._ensure_units()
        return self._units.get(model.casefold(), "")

    def shop_models(self) -> list[str]:
        """商城在售机型代号。仅用于统计，候选表已改为读单位定义。"""
        self._ensure_units()
        return sorted(self._shop)

    def chapter_name(self, folder: str) -> str:
        if self._chapters is None:
            self._chapters = {}
            for key, (english, chinese) in self._rows("lang/missions_chapters.csv").items():
                if key.startswith("chapters/") and key.count("/") == 1:
                    self._chapters[key[len("chapters/"):].casefold()] = chinese or english
        return self._chapters.get(folder.casefold(), "")

    def campaign_name(self, campaign: str) -> str:
        if self._campaigns is None:
            self._campaigns = {}
            for key, (english, chinese) in self._rows("lang/missions_chapters.csv").items():
                if key.startswith("campaigns/") and key.count("/") == 1:
                    self._campaigns[key[len("campaigns/"):].casefold()] = chinese or english
        return self._campaigns.get(campaign.casefold(), "")

    def dump(self) -> dict[str, dict[str, str]]:
        self.mission_name("")
        self._ensure_units()
        self.chapter_name("")
        self.campaign_name("")
        return {
            "missions": dict(self._missions or {}),
            "units": dict(self._units or {}),
            "chapters": dict(self._chapters or {}),
            "campaigns": dict(self._campaigns or {}),
        }
