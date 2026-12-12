from __future__ import annotations

import pytest

from wtswap.errors import OutputExists
from wtswap.models import BuildRequest, WING_KEEP, WING_SPLIT


def test_preview_writes_nothing(service, air_mission, tmp_path):
    request = BuildRequest(mission=air_mission.path, vehicle="tornado_gr1",
                           preset="tornado_gr1_1000lb_default",
                           wing=WING_SPLIT, out_dir=tmp_path / "out")
    result = service.preview(request)
    assert result.written is False
    assert result.name.endswith("_solo")
    assert "狂风 GR.1" in result.display
    assert not Path_exists(result.output)


def Path_exists(path) -> bool:
    from pathlib import Path

    return Path(path).exists()


def test_build_writes_crlf_and_swaps_unit(service, air_mission, tmp_path):
    out = tmp_path / "out"
    request = BuildRequest(mission=air_mission.path, vehicle="tornado_gr1",
                           preset="tornado_gr1_1000lb_default",
                           wing=WING_SPLIT, out_dir=out)
    result = service.build(request)
    raw = result.output.read_bytes()
    assert b"\r\n" in raw
    text = raw.decode("utf-8")
    assert 'unit_class:t="tornado_gr1"' in text
    assert air_mission.model in text          # 僚机保留原机型
    assert text.count("{") == text.count("}")
    # 清单记一笔，便于卸载时按清单还原
    assert (tmp_path / "generated.json").is_file()


def test_output_exists_requires_overwrite(service, air_mission, tmp_path):
    request = BuildRequest(mission=air_mission.path, vehicle="tornado_gr1",
                           wing=WING_SPLIT, out_dir=tmp_path / "out")
    service.build(request)
    with pytest.raises(OutputExists):
        service.build(request)
    result = service.build(BuildRequest(**{**request.__dict__, "overwrite": True}))
    assert result.written


def test_copy_mode_retypes_campaign(service, source, tmp_path):
    campaign = next(row for row in source.missions() if "historic_campaign" in row.path)
    result = service.build(BuildRequest(mission=campaign.path, wing=WING_KEEP,
                                        out_dir=tmp_path / "out"))
    assert result.copy and result.name.endswith("_copy")
    text = result.output.read_text(encoding="utf-8")
    assert 'type:t="singleMission"' in text
    assert 'unit_class:t="%s"' % campaign.model in text


def test_custom_locname(service, air_mission, tmp_path):
    result = service.build(BuildRequest(mission=air_mission.path, vehicle="tornado_gr1",
                                        wing=WING_SPLIT, locname="自定义名字",
                                        out_dir=tmp_path / "out"))
    assert result.display == "自定义名字"
    assert 'locName:t="自定义名字"' in result.output.read_text(encoding="utf-8")


def test_unknown_vehicle_rejected(service, air_mission, tmp_path):
    from wtswap.errors import UnknownVehicle

    with pytest.raises(UnknownVehicle):
        service.build(BuildRequest(mission=air_mission.path, vehicle="no_such_plane",
                                   wing=WING_SPLIT, out_dir=tmp_path / "out"))


def test_loadout_mods_are_declared(service, air_mission, tmp_path):
    """挂点武器带 reqModification 时，任务里必须写明改装，否则玩家拿到空挂载。"""
    rows = {row.name: row for row in service.loadouts("a_10a_early")}
    row = rows["a_10a_early_2000lb_gbu_8_aim_9l"]
    assert "us_gbu_8" in row.mods and "us_aim_9l" in row.mods

    result = service.build(BuildRequest(
        mission=air_mission.path, vehicle="a_10a_early",
        preset="a_10a_early_2000lb_gbu_8_aim_9l", wing=WING_KEEP,
        out_dir=tmp_path / "out"))
    text = result.output.read_text(encoding="utf-8")
    for mod in row.mods:
        assert f'modification:t="{mod}"' in text
    # 原任务单位带 applyAllMods:b=no，换型后必须改成 yes，否则引擎按「无改装」丢挂载
    player = text[text.index('unit_class:t="a_10a_early"'):]
    assert 'applyAllMods:b=yes' in player[:600]


def test_plain_preset_has_no_mods(service):
    """前置要求为空的挂载不该凭空写出 modification 行。"""
    rows = {row.name: row for row in service.loadouts("f_15ex")}
    assert rows["f_15ex_default"].mods == ()


def test_fully_upgraded_toggle(service, air_mission, tmp_path):
    """完全体＝applyAllMods:yes 并补齐改装行；白板＝no 且不声明改装。"""
    common = dict(mission=air_mission.path, vehicle="a_10a_early",
                  preset="a_10a_early_2000lb_gbu_8_aim_9l", wing=WING_KEEP,
                  out_dir=tmp_path / "out")

    full = service.build(BuildRequest(fully_upgraded=True, **common))
    text = full.output.read_text(encoding="utf-8")
    assert full.fully_upgraded is True
    assert 'applyAllMods:b=yes' in text
    assert 'modification:t="us_gbu_8"' in text

    stock = service.build(BuildRequest(fully_upgraded=False, overwrite=True, **common))
    text = stock.output.read_text(encoding="utf-8")
    assert stock.fully_upgraded is False
    assert 'applyAllMods:b=no' in text
    assert 'modification:t="us_gbu_8"' not in text
    # 白板写进默认显示名，文件名保持原规则（两种状态落同一个文件）。
    assert "白板" in stock.display
    assert stock.name == full.name
    assert "白板" not in full.display


def test_clean_generated_removes_recorded_files(service, air_mission, tmp_path):
    """删清单里的产物＝还原；清单外的文件一个都不许碰。"""
    out = tmp_path / "out"
    result = service.build(BuildRequest(mission=air_mission.path, vehicle="tornado_gr1",
                                        wing=WING_KEEP, out_dir=out))
    stranger = out / "player_own.blk"
    stranger.write_text("手放的文件", encoding="utf-8")

    listed = service.generated()
    assert listed and listed[0]["exists"] and listed[0]["modified"] is False

    cleaned = service.clean_generated()
    assert str(result.output) in cleaned["removed"]
    assert not result.output.exists()
    assert stranger.is_file()          # 清单外的不动
    assert service.generated() == []


def test_clean_generated_keeps_modified_files(service, air_mission, tmp_path):
    """被外部改过的文件默认留下，避免误删玩家手改的成果。"""
    result = service.build(BuildRequest(mission=air_mission.path, vehicle="tornado_gr1",
                                        wing=WING_KEEP, out_dir=tmp_path / "out"))
    result.output.write_text("手改过", encoding="utf-8")
    cleaned = service.clean_generated()
    assert cleaned["skipped"] == [str(result.output)]
    assert result.output.is_file()

    forced = service.clean_generated(keep_modified=False)
    assert str(result.output) in forced["removed"]
    assert not result.output.exists()
