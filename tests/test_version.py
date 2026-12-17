from __future__ import annotations

import json
import struct

from wtswap.gamever import VERSION_NAMES, read_game_version, version_name, version_text
from wtswap.models import SourceInfo
from wtswap.sources.snapshot import PACK_FORMAT, SnapshotSource


def _vromfs_header(version: str) -> bytes:
    """伪造一个带版本号的 VRFx 24 字节文件头。"""
    packed = int.from_bytes(bytes(int(part) for part in version.split(".")), "big")
    header = bytearray(24)
    header[:4] = b"VRFx"
    struct.pack_into("<I", header, 20, packed)
    return bytes(header)


def test_read_game_version_from_header(tmp_path):
    (tmp_path / "gui.vromfs.bin").write_bytes(_vromfs_header("2.61.0.71"))
    assert read_game_version(tmp_path) == "2.61.0.71"


def test_read_game_version_skips_bad_headers(tmp_path):
    (tmp_path / "gui.vromfs.bin").write_bytes(b"not a vromfs")
    (tmp_path / "aces.vromfs.bin").write_bytes(_vromfs_header("2.62.0.9"))
    assert read_game_version(tmp_path) == "2.62.0.9"
    assert read_game_version(tmp_path / "missing") == ""


def test_version_name_lookup():
    assert version_name("2.61.0.71") == VERSION_NAMES["2.61"]
    assert version_name("9.99.0.1") == ""


def test_version_text_and_source_info_fallback():
    assert version_text("鹰之暗影", "2.61.0.71") == "鹰之暗影 2.61.0.71"
    assert version_text("", "2.61.0.71") == "2.61.0.71"
    assert version_text("", "", "2026.12.04") == "2026.12.04"
    old = SourceInfo(kind="snapshot", label="", pack_version="2026.12.04")
    assert old.version_text == "2026.12.04"
    new = SourceInfo(kind="snapshot", label="", pack_version="2026.12.04",
                     version_name="鹰之暗影", version_number="2.61.0.71")
    assert new.version_text == "鹰之暗影 2.61.0.71"
    assert new.to_dict()["version_name"] == "鹰之暗影"
    assert new.to_dict()["version_number"] == "2.61.0.71"


def test_snapshot_reads_version_fields(tmp_path):
    meta = {"format": PACK_FORMAT, "pack_version": "2026.12.04",
            "version_name": "鹰之暗影", "version_number": "2.61.0.71"}
    (tmp_path / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
    (tmp_path / "missions.json").write_text("[]", encoding="utf-8")
    (tmp_path / "vehicles.json").write_text("{}", encoding="utf-8")
    (tmp_path / "loadouts.json").write_text("{}", encoding="utf-8")
    (tmp_path / "lang.json").write_text("{}", encoding="utf-8")
    source = SnapshotSource(tmp_path)
    info = source.info()
    assert info.version_name == "鹰之暗影"
    assert info.version_number == "2.61.0.71"
    assert info.version_text == "鹰之暗影 2.61.0.71"
    assert source.label == "内置数据 鹰之暗影 2.61.0.71"
