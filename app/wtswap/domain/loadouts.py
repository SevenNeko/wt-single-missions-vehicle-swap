"""挂载名处理：短名、占位机型判定。

这些规则是实测出来的，重构只搬迁不改语义：
- 预设名大小写 / 分隔符不统一（`Ju87_B2_250` / `ju-87b-2_500`），按字母数字骨架剥前缀；
- 骨架对不上时（`ef_2000a` 的预设叫 `f_2000a_*`）退回「全体预设名的公共起始段」。
"""

from __future__ import annotations

import re


def tokens(name: str) -> list[str]:
    return [part for part in re.split(r"[_\-\s]+", name) if part]


def _strip_model_prefix(name: str, model: str) -> str:
    bones = re.sub(r"[^a-z0-9]", "", model.casefold())
    if not bones:
        return name
    seen = ""
    cut = 0
    for index, char in enumerate(name):
        if not char.isalnum():
            continue
        seen += char.casefold()
        if not bones.startswith(seen):
            return name
        if len(seen) == len(bones):
            cut = index + 1
            break
    if not cut:
        return name
    rest = name[cut:].lstrip("_- ")
    return rest or name


def short_label(name: str, model: str) -> str:
    """界面用的短名：去掉机型前缀，并去掉 `_default` 这种噪音后缀。"""
    rest = _strip_model_prefix(name, model)
    stripped = re.sub(r"[_\-\s]+default$", "", rest, flags=re.IGNORECASE)
    return stripped or rest


def file_tag(name: str, model: str) -> str:
    """文件名用的短名：与 1.2.0 完全一致，保证同一选择仍落在同一个文件上。"""
    return _strip_model_prefix(name, model)


def common_token_prefix(names: list[str]) -> int:
    """所有预设名共有的起始段数，如 f_2000a_aim_9m / f_2000a_mk83 → 2。"""
    if len(names) < 2:
        return 0
    split = [tokens(name) for name in names]
    if any(len(parts) < 2 for parts in split):
        return 0
    prefix = 0
    for index in range(min(len(parts) for parts in split) - 1):
        head = split[0][index].casefold()
        if all(parts[index].casefold() == head for parts in split):
            prefix += 1
        else:
            break
    return prefix


def is_placeholder(model: str) -> bool:
    """占位 / AI 专用机型，不能当玩家载具。

    `*_killstreak` 不在此列：那是陆战核打击奖励单位，工具保留它以便本地体验；
    正式服会提示「载具未购买」，这是账号授权，任务文件改不了。
    """
    folded = model.casefold()
    return ("dummy" in folded or folded.endswith(("_ai", "_ai_only"))
            or "for_tutorial" in folded or folded.startswith("test"))
