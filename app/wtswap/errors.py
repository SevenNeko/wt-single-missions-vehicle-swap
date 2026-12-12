"""类型化错误：GUI 按类型给提示，CLI 按类型给退出码。"""

from __future__ import annotations


class SwapError(Exception):
    """所有可预期失败的基类。"""

    code = 1
    title = "操作失败"

    def __init__(self, message: str, *, detail: str = ""):
        super().__init__(message)
        self.message = message
        self.detail = detail


class NoDataSource(SwapError):
    code = 2
    title = "没有可用数据源"


class PackFormatMismatch(SwapError):
    code = 3
    title = "数据包版本不匹配"


class NoPlayerSlot(SwapError):
    code = 4
    title = "任务没有玩家槽位"


class UnknownVehicle(SwapError):
    code = 5
    title = "载具不在可用清单里"


class UnknownPreset(SwapError):
    code = 6
    title = "挂载预设不存在"


class OutputExists(SwapError):
    code = 7
    title = "同名文件已存在"

    def __init__(self, message: str, path):
        super().__init__(message)
        self.path = path


class ExportFailed(SwapError):
    code = 8
    title = "同步数据包失败"


class ArchiveUnavailable(SwapError):
    code = 9
    title = "无法读取游戏归档"
