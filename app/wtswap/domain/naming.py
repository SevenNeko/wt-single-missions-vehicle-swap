"""输出文件名与任务显示名。

命名规则是玩家已经习惯的契约，重构只做搬迁：
- 文件名：`<任务名>_<机型>[_<挂载短名>]_<solo|wing|one|copy>.blk`
- 显示名：`<任务中文名> · <机型中文名>（僚机原机 · 挂载短名）`
"""

from __future__ import annotations

import re


def safe_model(model: str) -> str:
    return re.sub(r"[^A-Za-z0-9_]+", "_", model)


def safe_tag(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9]+", "_", text).strip("_")


def plan_names(*, stem: str, title_cn: str, model: str, model_cn: str,
               weapons: str, default_weapons: str,
               file_tag: str, display_label: str, wing_count: int, split: bool,
               copy_mode: bool, locname: str | None,
               stock: bool = False) -> tuple[str, str, str]:
    """返回 (内部文件名, 显示名, 显示用短名)。

    `file_tag` 沿用 1.2.0 的短名规则（含 `_default`），保证同一任务同一选择
    仍落在同一个文件上；`display_label` 是给人看的，去掉了 `_default` 噪音。

    `stock` 为真时在自动生成的显示名里补一个「白板」标记，方便在任务列表里
    分辨这架是按无改装生成的。文件名不带这个标记（文件名规则是对外契约），
    所以同一组合的完全体与白板落在同一个文件上，需要覆盖确认。
    """
    if copy_mode:
        new_name = f"{stem}_copy"
        display = locname or f"{title_cn}（原样）"
        return new_name, display, ""

    short = ""
    if weapons.casefold() != default_weapons.casefold():
        short = display_label or file_tag

    tag = "solo" if split else ("wing" if wing_count else "one")
    loadout_tag = "_" + safe_tag(file_tag) if short and file_tag else ""
    new_name = f"{stem}_{safe_model(model)}{loadout_tag}_{tag}"

    if locname:
        display = locname
    elif wing_count:
        parts = ["僚机原机" if split else "整队"]
        if short:
            parts.append(short)
        if stock:
            parts.append("白板")
        display = f"{title_cn} · {model_cn}（{' · '.join(parts)}）"
    else:
        parts = [short] if short else []
        if stock:
            parts.append("白板")
        display = f"{title_cn} · {model_cn}" + (f"（{' · '.join(parts)}）" if parts else "")
    return new_name, display, short
