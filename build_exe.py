"""打包发布版 exe（onedir）并压成 zip。

    python build_exe.py

依赖：pyinstaller、zstandard（exe 内置 zstandard，玩家同步数据包时不需要
再装任何东西）。脚本会先检查，缺了给出安装命令，不会静默失败。
"""

from __future__ import annotations

import hashlib
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DIST = ROOT / "dist"
FOLDER = DIST / "替换器"


def _require(module: str, package: str) -> None:
    try:
        __import__(module)
    except ImportError:
        raise SystemExit(
            f"缺少构建依赖 {package}。先执行：\n"
            f"    {sys.executable} -m pip install pyinstaller zstandard"
        )


def build() -> Path:
    _require("PyInstaller", "pyinstaller")
    _require("zstandard", "zstandard")

    command = [sys.executable, "-m", "PyInstaller", str(ROOT / "packaging" / "wtswap.spec"),
               "--noconfirm", "--distpath", str(DIST), "--workpath", str(ROOT / "build")]
    print("运行：", " ".join(command))
    subprocess.run(command, cwd=str(ROOT), check=True)

    for name in ("LICENSE", "README.md", "THIRD_PARTY_NOTICES.md"):
        source = ROOT / name
        if source.is_file():
            shutil.copy2(source, FOLDER / name)
    return FOLDER


def zip_folder(folder: Path) -> Path:
    target = DIST / f"{_version()}.zip"
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for item in sorted(folder.rglob("*")):
            if item.is_file():
                archive.write(item, item.relative_to(folder.parent))
    return target


def _version() -> str:
    sys.path.insert(0, str(ROOT / "app"))
    from wtswap import __version__

    return __version__


def write_checksums(archive: Path) -> Path:
    """发布包校验：玩家下载后可以核对，也方便 issue 里对版本。"""
    targets = [archive]
    for name in ("替换器.exe", "wtswap-cli.exe"):
        candidate = FOLDER / name
        if candidate.is_file():
            targets.append(candidate)
    lines = []
    for item in targets:
        digest = hashlib.sha256(item.read_bytes()).hexdigest()
        lines.append(f"{digest}  {item.name}")
    target = DIST / "SHA256SUMS.txt"
    target.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return target


def main() -> int:
    folder = build()
    archive = zip_folder(folder)
    checksums = write_checksums(archive)
    size = sum(item.stat().st_size for item in folder.rglob("*") if item.is_file())
    print(f"完成：{folder}")
    print(f"  体积 {size / 1024 / 1024:.1f}MB")
    print(f"  压缩包 {archive}（{archive.stat().st_size / 1024 / 1024:.1f}MB）")
    print(f"  校验 {checksums}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
