"""控制台输出编码。

Windows 上 Python 的 stdout 跟控制台代码页走（英文系统是 cp1252 / cp437），
直接打印中文会抛 UnicodeEncodeError。CLI 的 JSON、自检的日志都靠 print 输出，
所以在两个入口处统一切成 UTF-8，并把无法编码的字符降级成占位符，不让编码问题
变成进程崩溃。
"""

from __future__ import annotations

import sys


def force_utf8() -> None:
    """把 stdout / stderr 切到 UTF-8；无此能力的环境（被重定向到不支持的对象）跳过。"""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError, OSError):
            pass
