"""WT 单机任务载具替换器（替换器）—— 把官方单机任务的玩家载具换成任意机型。

分层：

    gui / cli  →  service  →  domain  →  sources  →  blkio

`blkio` 是唯一接触 `vendor/` 与 zstandard 的层；其它层不读文件、不碰 sys.path。
"""

__version__ = "1.0.0"
APP_NAME = "WT 单机任务载具替换器"
APP_SUBTITLE = "把官方单机任务的座机换成你想飞的任何一架"

APP_SHORT = "替换器"

__all__ = ["__version__", "APP_NAME", "APP_SHORT", "APP_SUBTITLE"]
