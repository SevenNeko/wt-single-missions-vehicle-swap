from __future__ import annotations

import re

from wtswap.l10n import DictL10n, clean


def test_clean_removes_zero_width_and_private_glyphs():
    raw = "\uf059米格-21\u200b 2000\u00a0 "
    assert clean(raw) == "米格-21 2000"


def test_dict_l10n_lookup():
    lang = DictL10n({"missions": {"MISSION_A": "任务甲"},
                     "units": {"mig_21": "\uf059米格-21"},
                     "chapters": {"britain": "不列颠之战"},
                     "campaigns": {"pacific": "太平洋战场"}})
    assert lang.mission_name("gamedata/x/Mission_A.blk") == ("任务甲", "任务甲")
    assert lang.unit_name("MIG_21") == "米格-21"
    assert lang.chapter_name("Britain") == "不列颠之战"
    assert lang.campaign_name("PACIFIC") == "太平洋战场"


def test_pack_language_has_no_private_glyphs(data_dir):
    import json

    data = json.loads((data_dir / "lang.json").read_text(encoding="utf-8"))
    for table in data.values():
        for value in table.values():
            assert not re.search(r"[\ue000-\uf8ff]", value), value
