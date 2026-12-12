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
