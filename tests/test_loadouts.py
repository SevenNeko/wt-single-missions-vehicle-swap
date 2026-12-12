from __future__ import annotations

from wtswap.domain.loadouts import (common_token_prefix, file_tag, is_placeholder,
                                     short_label, tokens)


def test_short_label_strips_model_bones():
    assert short_label("tornado_gr1_1000lb_default", "tornado_gr1") == "1000lb"
    assert short_label("Ju87_B2_250", "ju-87b-2") == "250"
    assert short_label("Ju87_B2_default", "ju-87b-2") == "default"


def test_file_tag_keeps_legacy_suffix():
    # 文件名必须与 1.2.0 一致，否则同一选择会生成近似重名文件
    assert file_tag("tornado_gr1_1000lb_default", "tornado_gr1") == "1000lb_default"
    assert file_tag("Ju87_B2_250", "ju-87b-2") == "250"


def test_short_label_prefix_mismatch_returns_name():
    # 骨架对不上时保留原名，只去掉 _default 后缀（公共前缀由挂载表层再剥）
    assert short_label("f_2000a_default", "ef_2000a") == "f_2000a"
    assert short_label("f_2000a_brimstone_dm", "ef_2000a") == "f_2000a_brimstone_dm"


def test_common_token_prefix():
    names = ["f_2000a_aim_9m", "f_2000a_mk83", "f_2000a_default"]
    assert common_token_prefix(names) == 2
    assert tokens("a_b-c d") == ["a", "b", "c", "d"]


def test_placeholders():
    assert is_placeholder("aaa_dummy")
    assert is_placeholder("something_ai")
    assert is_placeholder("test_model")
    assert not is_placeholder("b_52h")
    assert not is_placeholder("f_16a_block_15_killstreak")
