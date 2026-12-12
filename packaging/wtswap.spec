# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller 打包描述（onedir，双 exe）。

用法：
    python build_exe.py
产物：
    dist/替换器/替换器.exe
    dist/替换器/wtswap-cli.exe
"""

import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules

ROOT = Path(SPECPATH).parent
APP = ROOT / "app"
VENDOR = ROOT / "vendor"

for folder in (APP, VENDOR / "python", VENDOR / "blk" / "src", VENDOR / "asset-reader"):
    if str(folder) not in sys.path:
        sys.path.insert(0, str(folder))

hidden = ["archives", "zstandard"]
hidden += collect_submodules("blk")
hidden += collect_submodules("construct")

datas = [
    (str(ROOT / "data"), "data"),
    (str(ROOT / "assets"), "assets"),
    (str(VENDOR), "vendor"),
    (str(ROOT / "LICENSE"), "."),
    (str(ROOT / "README.md"), "."),
    (str(ROOT / "THIRD_PARTY_NOTICES.md"), "."),
]

a = Analysis(
    [str(ROOT / "packaging" / "entry.py")],
    pathex=[str(APP), str(VENDOR / "python"), str(VENDOR / "blk" / "src"),
            str(VENDOR / "asset-reader")],
    binaries=[],
    datas=datas,
    hiddenimports=hidden,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["pytest", "setuptools", "pip"],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe_gui = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="替换器",
    icon=str(ROOT / "assets" / "icon.ico"),
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
exe_cli = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="wtswap-cli",
    icon=str(ROOT / "assets" / "icon.ico"),
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
coll = COLLECT(
    exe_gui,
    exe_cli,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="替换器",
)
