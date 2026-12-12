from __future__ import annotations

from wtswap.domain.naming import plan_names


def _names(**overrides):
    base = dict(stem="britain_channelbattles", title_cn="海峡之战",
                model="tornado_gr1", model_cn="狂风 GR.1",
                weapons="tornado_gr1_1000lb_default",
                default_weapons="tornado_gr1_default",
                file_tag="1000lb_default", display_label="1000lb",
                wing_count=3, split=True, copy_mode=False, locname=None)
    base.update(overrides)
    return plan_names(**base)


def test_split_name_and_display():
    name, display, short = _names()
    assert name == "britain_channelbattles_tornado_gr1_1000lb_default_solo"
    assert display == "海峡之战 · 狂风 GR.1（僚机原机 · 1000lb）"
    assert short == "1000lb"


def test_default_loadout_has_no_tag():
    name, display, _ = _names(weapons="tornado_gr1_default")
    assert name == "britain_channelbattles_tornado_gr1_solo"
    assert display == "海峡之战 · 狂风 GR.1（僚机原机）"


def test_single_seat_uses_one_tag():
    name, display, _ = _names(wing_count=0, split=False)
    assert name.endswith("_one")
    assert display == "海峡之战 · 狂风 GR.1（1000lb）"


def test_keep_wing_tag():
    name, display, _ = _names(split=False)
    assert name.endswith("_wing")
    assert "整队" in display


def test_copy_mode():
    name, display, _ = _names(copy_mode=True, locname=None)
    assert name == "britain_channelbattles_copy"
    assert display == "海峡之战（原样）"


def test_custom_locname_wins():
    _name, display, _ = _names(locname="我的任务")
    assert display == "我的任务"


def test_stock_marks_display_only():
    """白板只加在显示名上，文件名仍按原规则。"""
    name, display, _ = _names(stock=True)
    assert name == "britain_channelbattles_tornado_gr1_1000lb_default_solo"
    assert display == "海峡之战 · 狂风 GR.1（僚机原机 · 1000lb · 白板）"


def test_stock_without_loadout_tag():
    _name, display, _ = _names(weapons="tornado_gr1_default", wing_count=0,
                               split=False, stock=True)
    assert display == "海峡之战 · 狂风 GR.1（白板）"


def test_stock_keeps_custom_locname():
    _name, display, _ = _names(locname="我的任务", stock=True)
    assert display == "我的任务"
