"""BLK 边界层。上层只从这里拿 section，不直接依赖 vendor。"""

from .bootstrap import ensure, has_zstandard

__all__ = ["ensure", "has_zstandard"]
