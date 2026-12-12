"""测试夹具：直接使用仓库内置数据包，不需要游戏本体。"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "app") not in sys.path:
    sys.path.insert(0, str(ROOT / "app"))


@pytest.fixture(scope="session")
def data_dir() -> Path:
    folder = ROOT / "data"
    if not (folder / "meta.json").is_file():
        pytest.skip("缺少内置数据包 data/meta.json")
    return folder


@pytest.fixture
def source(data_dir: Path):
    from wtswap.sources.snapshot import SnapshotSource

    return SnapshotSource(data_dir)


@pytest.fixture
def service(source, tmp_path: Path, monkeypatch):
    from wtswap import paths

    monkeypatch.setattr(paths, "user_root", lambda: tmp_path)
    from wtswap.service import BuildService

    return BuildService(source, default_out=tmp_path / "out")


@pytest.fixture
def air_mission(source):
    return next(row for row in source.missions() if row.count > 1)
