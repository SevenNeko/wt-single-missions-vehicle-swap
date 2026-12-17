from __future__ import annotations

import json

from wtswap.models import KIND_AIR
from wtswap.sources.snapshot import PACK_FORMAT


def test_meta_contract(data_dir):
    meta = json.loads((data_dir / "meta.json").read_text(encoding="utf-8"))
    assert meta["format"] == PACK_FORMAT
    assert meta["pack_version"]
    assert meta["preset_source"] == "unit"
    assert meta["missions"] == 130
    assert meta["vehicles"] == {KIND_AIR: 1680}
    assert meta["loadouts"] == 1680


def test_every_vehicle_has_loadouts(source):
    vehicles = source.vehicles()
    assert len(vehicles) == 1680
    for vehicle in vehicles:
        rows = source.loadouts(vehicle.model)
        assert rows, vehicle.model
        assert any(row.default for row in rows), vehicle.model


def test_default_preset_belongs_to_list(source):
    for model in ("tornado_gr1", "b_52h", "f_16a_block_15_adf"):
        default = source.default_preset(model)
        assert default in {row.name for row in source.loadouts(model)}, model


def test_ground_missions_excluded(source):
    rows = source.missions()
    assert rows and all(row.kind == KIND_AIR for row in rows)
    assert len(source.missions(include_ground=True)) == len(rows)
