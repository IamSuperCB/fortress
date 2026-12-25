"""Fixtures every test shares."""

from pathlib import Path

import pytest

from iamsupercb import paths

APP = "testapp"


@pytest.fixture(autouse=True)
def data_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Point every test at an empty data folder and choose no app, so the real one is never touched."""
    home = tmp_path / "home"
    data = tmp_path / "data"
    home.mkdir()
    data.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("XDG_DATA_HOME", str(data))
    monkeypatch.setattr(paths, "_app", None)
    monkeypatch.setattr(paths, "_profile", paths.DEFAULT_PROFILE)
    return data


@pytest.fixture
def app_root() -> Path:
    """The data folder of a freshly chosen app."""
    paths.use_app(APP)
    return paths.app_root()
