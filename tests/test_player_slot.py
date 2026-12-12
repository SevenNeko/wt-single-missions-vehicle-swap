from __future__ import annotations

from wtswap.domain.player_slot import find_player_slot
from wtswap.models import KIND_AIR


def test_all_pack_missions_have_player_slot(source):
    rows = source.missions()
    assert len(rows) == 130
    for row in rows:
        assert row.kind == KIND_AIR
        slot = find_player_slot(source.raw(row.path))
        assert slot is not None, row.path
        assert slot.model, row.path
        assert slot.count >= 1


def test_wing_match_is_case_insensitive():
    section = {
        "mission_settings": [{"player": [{"wing": ["PLAYER_A"], "army": [1]}]}],
        "units": [{"armada": [{
            "name": ["player_a"], "unit_class": ["test_model"],
            "props": [{"count": [4], "army": [1]}],
        }]}],
    }
    slot = find_player_slot(section)
    assert slot and slot.name == "player_a" and slot.count == 4


def test_prefers_same_army_when_wing_missing():
    section = {
        "mission_settings": [{"player": [{"army": [2]}]}],
        "units": [{"armada": [
            {"name": ["player_axis"], "unit_class": ["a"],
             "props": [{"count": [1], "army": [1]}]},
            {"name": ["Player_Unit"], "unit_class": ["b"],
             "props": [{"count": [2], "army": [2]}]},
        ]}],
    }
    slot = find_player_slot(section)
    assert slot and slot.model == "b" and slot.count == 2


def test_missing_units_returns_none():
    assert find_player_slot({"mission_settings": [{}]}) is None
