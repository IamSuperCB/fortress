"""Profiles."""

import shutil
import stat
import threading
import time
from pathlib import Path

import pytest
from conftest import APP

from iamsupercb import config, paths, profiles
from iamsupercb.errors import ConfigInvalidError, ProfileError, StorageError


def data_in(profile: str) -> Path:
    """Put a document and some working data in a profile."""
    config.save_config("dicom_scu", {"ae": profile}, profile)
    folder = paths.ephemeral_dir(profile) / "notes"
    folder.mkdir(parents=True)
    (folder / "note.md").write_text("working data")
    return paths.profile_dirs(profile).config.parent


def test_default_always_exists(app_root: Path) -> None:
    """There is one profile to start with, and it resolves even if removed by hand."""
    assert profiles.profile_names() == ["default"]
    assert profiles.current_profile() == "default"
    shutil.rmtree(app_root / "profiles" / "default")
    assert profiles.resolve("DEFAULT") == "default"
    paths.use_profile("other")
    profiles.reset_profile("default")  # nothing to empty


def test_create(app_root: Path) -> None:
    """A new profile is an empty owner-only folder."""
    assert profiles.create_profile("Work") == "Work"
    folder = app_root / "profiles" / "Work"
    assert stat.S_IMODE(folder.stat().st_mode) == 0o700
    assert list(folder.iterdir()) == []
    assert profiles.profile_names() == ["default", "Work"]


def test_names_are_case_insensitive(app_root: Path) -> None:
    """Any spelling finds the profile and none makes a second one."""
    profiles.create_profile("Work")
    assert profiles.resolve("wORK") == "Work"
    with pytest.raises(ProfileError, match="exists already"):
        profiles.create_profile("work")
    with pytest.raises(ProfileError, match="default profile exists already"):
        profiles.create_profile("Default")


def test_two_made_at_once_never_differ_only_in_case(
    app_root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The second waits until the first is there, and then finds it."""
    find = paths.find_folder

    def slow(parent: Path, name: str) -> str | None:
        found = find(parent, name)
        if found is None:
            time.sleep(0.2)  # long enough for the other to look before this one is made
        return found

    monkeypatch.setattr(paths, "find_folder", slow)
    refused: list[ProfileError] = []

    def create(name: str) -> None:
        try:
            profiles.create_profile(name)
        except ProfileError as error:
            refused.append(error)

    threads = [threading.Thread(target=create, args=(name,)) for name in ("Work", "work")]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert len(refused) == 1
    assert len(profiles.profile_names()) == 2


def test_a_lock_that_cannot_be_taken_is_a_storage_error(
    app_root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Nothing is made without it."""

    def fail(path: Path) -> None:
        raise PermissionError(13, "Permission denied")

    monkeypatch.setattr(profiles, "locked", fail)
    with pytest.raises(StorageError, match="can't be locked: Permission denied"):
        profiles.create_profile("work")
    assert profiles.profile_names() == ["default"]


def test_a_file_in_the_way(app_root: Path) -> None:
    """A file with the name counts as taken."""
    (app_root / "profiles" / "work").touch()
    with pytest.raises(ProfileError, match="exists already"):
        profiles.create_profile("work")
    assert profiles.profile_names() == ["default"]


def test_a_missing_profile_says_where_to_look(app_root: Path) -> None:
    """The message names the command that lists profiles."""
    with pytest.raises(ProfileError, match=f"`{APP} profile list`"):
        profiles.set_profile("absent")
    assert profiles.current_profile() == "default"


def test_set_profile(app_root: Path) -> None:
    """The active profile takes the folder's spelling."""
    profiles.create_profile("Work")
    profiles.set_profile("work")
    assert profiles.current_profile() == "Work"


def test_folders_no_command_could_use_are_skipped(app_root: Path) -> None:
    """A folder with an unusable name is not a profile."""
    (app_root / "profiles" / "has space").mkdir()
    assert profiles.profile_names() == ["default"]


def test_clone_copies_documents_only(app_root: Path) -> None:
    """Settings are copied and working data is not."""
    profiles.create_profile("work")
    data_in("work")
    profiles.clone_profile("WORK", "copy")
    assert config.load_config("dicom_scu", "copy") == {"ae": "work"}
    assert list(paths.ephemeral_dir("copy").glob("*")) == []


def test_a_failed_clone_leaves_nothing(app_root: Path) -> None:
    """A half-made profile is removed."""
    profiles.create_profile("work")
    config.save_config("a", {}, "work")
    (paths.config_dir("work") / "b.json").write_text("broken")
    with pytest.raises(ConfigInvalidError):
        profiles.clone_profile("work", "copy")
    assert profiles.profile_names() == ["default", "work"]


def test_delete(app_root: Path) -> None:
    """The profile and its data are gone."""
    profiles.create_profile("work")
    folder = data_in("work")
    profiles.delete_profile("WORK")
    assert not folder.exists()
    assert profiles.profile_names() == ["default"]


def test_reset(app_root: Path) -> None:
    """The profile stays, empty."""
    profiles.create_profile("work")
    folder = data_in("work")
    profiles.reset_profile("work")
    assert folder.is_dir() and list(folder.iterdir()) == []


def test_the_default_and_the_active_profile_are_protected(app_root: Path) -> None:
    """The default is never deleted, and the profile in use is neither deleted nor reset."""
    profiles.create_profile("work")
    with pytest.raises(ProfileError, match="default profile can't be deleted"):
        profiles.delete_profile("DEFAULT")
    with pytest.raises(ProfileError, match="in use"):
        profiles.reset_profile("default")
    profiles.set_profile("work")
    with pytest.raises(ProfileError, match="in use"):
        profiles.delete_profile("Work")
    profiles.reset_profile("default")


def test_a_linked_profile_is_left_alone(app_root: Path, tmp_path: Path) -> None:
    """Neither command follows a link out of the data folder."""
    target = tmp_path / "elsewhere"
    target.mkdir()
    (target / "keep").write_text("keep")
    (app_root / "profiles" / "linked").symlink_to(target)
    for remove in (profiles.delete_profile, profiles.reset_profile):
        with pytest.raises(ProfileError, match="is a link"):
            remove("linked")
    assert (target / "keep").read_text() == "keep"


def test_reset_does_not_follow_links_inside(app_root: Path, tmp_path: Path) -> None:
    """A link inside a profile is removed and its target kept."""
    target = tmp_path / "elsewhere"
    target.mkdir()
    (target / "keep").write_text("keep")
    profiles.create_profile("work")
    (app_root / "profiles" / "work" / "link").symlink_to(target)
    profiles.reset_profile("work")
    assert list((app_root / "profiles" / "work").iterdir()) == []
    assert (target / "keep").read_text() == "keep"


def test_filesystem_failures_are_storage_errors(
    app_root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A create, delete or reset that fails is one readable line, without the path."""
    with pytest.raises(StorageError, match="could not be created"):
        profiles.create_profile("x" * 300)
    profiles.create_profile("work")
    data_in("work")

    def denied(*args: object, **kwargs: object) -> None:
        raise PermissionError(13, "Permission denied")

    monkeypatch.setattr(shutil, "rmtree", denied)
    for remove, message in (
        (profiles.delete_profile, "could not be deleted"),
        (profiles.reset_profile, "could not be reset"),
    ):
        with pytest.raises(StorageError, match=message) as raised:
            remove("work")
        assert str(app_root) not in str(raised.value)


def test_a_list_that_cannot_be_read_is_a_storage_error(
    app_root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An unreadable profiles folder is one line."""

    def denied(self: Path) -> None:
        raise PermissionError(13, "Permission denied")

    monkeypatch.setattr(Path, "iterdir", denied)
    with pytest.raises(StorageError, match="can't be listed"):
        profiles.profile_names()
