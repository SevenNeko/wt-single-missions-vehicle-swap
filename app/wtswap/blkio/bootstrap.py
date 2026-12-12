"""把 `vendor/` 挂进解释器，并处理两个历史坑。

1. `blk.binary` 在模块顶层 `import zstandard`，而数据包里的任务正文是未压缩
   fat BLK，根本用不到 zstandard。精简环境（系统 Python、exe 未内置）下补一个
   会明确报错的占位模块，避免整个 blk 库导入失败。
2. 上游解析器按 Construct 2.9 写的，2.10 起 `stream_read/stream_write` 的
   `path` 参数变成必填。这里统一补齐默认值。

只在进程内执行一次，且只发生在本模块——其它层不碰 sys.path / sys.modules。
"""

from __future__ import annotations

import sys
import types
from pathlib import Path

from ..paths import vendor_paths

_loaded = False
_has_zstd = False


def _install_zstd_shim() -> None:
    shim = types.ModuleType("zstandard")

    class ZstdError(Exception):
        pass

    class _Unavailable:
        def __init__(self, *args, **kwargs):
            raise ZstdError(
                "当前环境没有 zstandard，无法读取 zst 压缩的归档数据。"
                "请使用带内置运行时的 exe，或先安装 zstandard。"
            )

    shim.ZstdError = ZstdError
    shim.ZstdCompressor = _Unavailable
    shim.ZstdDecompressor = _Unavailable
    shim.ZstdCompressionDict = _Unavailable
    shim.FLUSH_FRAME = 2
    sys.modules["zstandard"] = shim


def _patch_construct() -> None:
    try:
        import construct as ct
    except ImportError:
        return
    read, write = ct.stream_read, ct.stream_write
    if getattr(read, "_wtx_default_path", False):
        return

    def stream_read(stream, length, path="(blk)"):
        return read(stream, length, path)

    def stream_write(stream, data, length=None, path="(blk)"):
        return write(stream, data, len(data) if length is None else length, path)

    stream_read._wtx_default_path = True
    stream_write._wtx_default_path = True
    ct.stream_read = stream_read
    ct.stream_write = stream_write


def ensure() -> bool:
    """挂载 vendor 并准备运行库；返回是否存在真正的 zstandard。"""
    global _loaded, _has_zstd
    if _loaded:
        return _has_zstd

    for folder in vendor_paths():
        if Path(folder).is_dir() and str(folder) not in sys.path:
            sys.path.insert(0, str(folder))

    try:
        import zstandard  # noqa: F401

        _has_zstd = True
    except ImportError:
        _has_zstd = False
        _install_zstd_shim()

    _patch_construct()
    _loaded = True
    return _has_zstd


def has_zstandard() -> bool:
    return ensure()
