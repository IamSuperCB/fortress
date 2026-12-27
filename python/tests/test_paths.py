"""Where data lives."""

import stat
import subprocess
import sys
from pathlib import Path

import pytest
from conftest import APP

from iamsupercb import paths
from iamsupercb.errors import ProfileError, StorageError


def test_base_dir_is_xdg_data_home(data_home: Path) -> None:
    """An absolute XDG_DATA_HOME is used."""
    assert paths.base_dir() == data_home


@pytest.mark.parametrize("value", ["relative/folder", "", None])
def test_base_dir_ignores_a_relative_or_missing_value(
    monkeypatch: pytest.MonkeyPatch, value: str | None
) -> None:
    """Data never lands under the current folder."""
    if value is None:
        monkeypatch.delenv("XDG_DATA_HOME")
    else:
        monkeypatch.setenv("XDG_DATA_HOME", value)
    assert paths.base_dir() == Path.home() / ".local" / "share"


def test_the_private_layout_is_made_when_first_asked_for(data_home: Path) -> None:
    """The core and default profile folders appear under <base>/iamsupercb/<app>/."""
    paths.use_app(APP)
    assert list(data_home.iterdir()) == []
    root = paths.app_root()
    assert root == data_home / "iamsupercb" / APP
    for folder in ("core/config", "core/ephemeral", "profiles/default/config"):
        assert stat.S_IMODE((root / folder).stat().st_mode) == 0o700
    assert (root / "profiles" / "default" / "ephemeral").is_dir()
    assert (paths.app_name(), paths.active_profile()) == (APP, "default")


def test_no_app_is_a_programming_error() -> None:
    """Asking for data before choosing an app fails loudly."""
    with pytest.raises(RuntimeError, match="use_app"):
        paths.app_root()


def test_a_bad_app_name_changes_nothing(data_home: Path) -> None:
    """Nothing is created and no app is chosen."""
    with pytest.raises(ProfileError):
        paths.use_app("../escape")
    assert list(data_home.iterdir()) == []


def test_a_failure_keeps_the_previous_app(data_home: Path) -> None:
    """If the folders can't be made, the chosen app stays."""
    paths.use_app(APP)
    paths.app_root()
    (data_home / "iamsupercb" / "other").write_text("a file in the way")
    with pytest.raises(StorageError, match="could not be created") as raised:
        paths.use_app("other")
    assert str(data_home) not in str(raised.value)
    assert paths.app_name() == APP


def test_a_capitalised_default_folder_is_the_default(data_home: Path) -> None:
    """A folder made by hand as `Default` is used, and no second one appears."""
    profiles = data_home / "iamsupercb" / APP / "profiles"
    (profiles / "Default").mkdir(parents=True)
    paths.use_app(APP)
    assert paths.active_profile() == "Default"
    assert [folder.name for folder in profiles.iterdir()] == ["Default"]


def test_scopes(app_root: Path) -> None:
    """A scope is core, a named profile or the active one."""
    assert paths.config_dir(paths.CORE) == app_root / "core" / "config"
    assert paths.ephemeral_dir() == app_root / "profiles" / "default" / "ephemeral"
    assert paths.config_dir("work") == app_root / "profiles" / "work" / "config"
    paths.use_profile("work")
    assert paths.config_dir() == app_root / "profiles" / "work" / "config"


def test_a_profile_is_found_whatever_its_case(app_root: Path) -> None:
    """The folder's own spelling is used, preferring an exact one."""
    (app_root / "profiles" / "Work").mkdir()
    assert paths.config_dir("WORK") == app_root / "profiles" / "Work" / "config"
    (app_root / "profiles" / "work").mkdir()
    assert paths.config_dir("work") == app_root / "profiles" / "work" / "config"


@pytest.mark.parametrize("name", ["", "..", "a/b", "a b", "é", "a.b", "a\n"])
def test_bad_names_are_refused(app_root: Path, name: str) -> None:
    """Only letters, digits, _ and - make a name."""
    with pytest.raises(ProfileError):
        paths.check_name(name)
    with pytest.raises(ProfileError):
        paths.use_profile(name)


def test_importing_the_core_does_nothing(data_home: Path) -> None:
    """No folder is made, no system detected and no heavy library loaded."""
    code = (
        "import sys\n"
        "from iamsupercb import config, errors, lifecycle, log, osinfo, paths, permissions\n"
        "from iamsupercb import profiles\n"
        "assert osinfo.current.cache_info().currsize == 0\n"
        "assert not {'pydantic', 'typer'} & set(sys.modules)\n"
    )
    subprocess.run([sys.executable, "-c", code], check=True)
    assert list(data_home.iterdir()) == []
    assert list(Path.home().iterdir()) == []
