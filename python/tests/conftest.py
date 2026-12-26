"""Fixtures every test shares."""

from collections.abc import Iterator
from pathlib import Path

import pytest

from iamsupercb import paths

APP = "testapp"


@pytest.fixture(autouse=True, scope="session")
def no_real_folders(tmp_path_factory: pytest.TempPathFactory) -> Iterator[None]:
    """Stand in for the real folders for any fixture set up before a test's own `data_home`."""
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("HOME", str(tmp_path_factory.mktemp("session-home")))
        patch.setenv("XDG_DATA_HOME", str(tmp_path_factory.mktemp("session-data")))
        yield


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
