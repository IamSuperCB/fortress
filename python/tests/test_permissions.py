"""Owner-only files."""

import errno
import os
import stat
from pathlib import Path
from typing import Self

import pytest

from iamsupercb import permissions
from iamsupercb.errors import StorageError


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    """An empty folder."""
    path = tmp_path / "folder-under-test"
    path.mkdir()
    return path


def mode_of(path: Path) -> int:
    """The permission bits of a path."""
    return stat.S_IMODE(path.stat().st_mode)


def test_restricts_files_and_folders(tmp_path: Path) -> None:
    """A file becomes 0600 and a folder 0700."""
    file = tmp_path / "file"
    file.touch(mode=0o644)
    folder = tmp_path / "folder"
    folder.mkdir(mode=0o755)
    assert permissions.restrict_to_owner(file) is True
    assert permissions.restrict_to_owner(folder, is_dir=True) is True
    assert (mode_of(file), mode_of(folder)) == (0o600, 0o700)


def test_a_failure_is_logged_without_the_folder_and_not_raised(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """The log says which file, not where."""
    assert permissions.restrict_to_owner(tmp_path / "absent") is False
    assert "absent" in caplog.text
    assert str(tmp_path) not in caplog.text


def test_a_filesystem_that_ignores_chmod_is_noticed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A chmod that changes nothing does not count."""
    file = tmp_path / "file"
    file.touch()
    file.chmod(0o644)
    monkeypatch.setattr(os, "chmod", lambda path, mode: None)
    assert permissions.restrict_to_owner(file) is False


def test_missing_folders_are_made_private_and_existing_ones_left(tmp_path: Path) -> None:
    """Only what is created, and the folder asked for, is changed."""
    existing = tmp_path / "existing"
    existing.mkdir()
    existing.chmod(0o755)
    permissions.make_private_dirs(existing / "a" / "b")
    assert mode_of(existing) == 0o755
    assert (mode_of(existing / "a"), mode_of(existing / "a" / "b")) == (0o700, 0o700)


def test_a_file_in_the_way_of_a_folder_is_an_error(tmp_path: Path) -> None:
    """A file is not mistaken for the folder."""
    (tmp_path / "file").touch()
    with pytest.raises(FileExistsError):
        permissions.make_private_dirs(tmp_path / "file")


def test_staged_file_is_private_and_removed(folder: Path) -> None:
    """The temporary file sits beside the target, private, and goes away."""
    with permissions.staged(folder / "target", "content") as temp:
        assert temp.parent == folder
        assert (temp.read_text(), mode_of(temp)) == ("content", 0o600)
    assert list(folder.iterdir()) == []


def test_staged_file_can_be_moved_into_place(folder: Path) -> None:
    """What the caller moves stays."""
    target = folder / "target"
    with permissions.staged(target, b"content") as temp:
        temp.replace(target)
    assert list(folder.iterdir()) == [target]


def test_staged_file_is_removed_when_the_caller_fails(folder: Path) -> None:
    """A failure leaves nothing behind, and the caller's error comes through."""
    with pytest.raises(KeyError), permissions.staged(folder / "target", "content"):
        raise KeyError("boom")
    assert list(folder.iterdir()) == []


def test_content_is_written_only_after_restricting(
    folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The file is still empty when its permissions are set."""
    sizes = []

    def record(path: Path, is_dir: bool = False) -> bool:
        sizes.append(path.stat().st_size)
        return True

    monkeypatch.setattr(permissions, "restrict_to_owner", record)
    with permissions.staged(folder / "target", "content"):
        pass
    assert sizes == [0]


def test_nothing_is_written_if_it_cannot_be_private(
    folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The content never reaches a filesystem that can't keep it private."""
    monkeypatch.setattr(permissions, "restrict_to_owner", lambda path, is_dir=False: False)
    with (
        pytest.raises(StorageError, match="target was not written") as raised,
        permissions.staged(folder / "target", "secret"),
    ):
        pytest.fail("the body must not run")
    assert str(folder) not in str(raised.value)
    assert list(folder.iterdir()) == []


def test_a_caller_may_accept_a_file_that_cannot_be_private(
    folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Content that is not secret may still be staged."""
    monkeypatch.setattr(permissions, "restrict_to_owner", lambda path, is_dir=False: False)
    with permissions.staged(folder / "target", "public", must_be_private=False) as temp:
        assert temp.read_text() == "public"


def test_a_missing_folder_is_a_storage_error(folder: Path) -> None:
    """A write that can't start is reported as one line."""
    with (
        pytest.raises(StorageError, match="could not be written"),
        permissions.staged(folder / "absent" / "target", "content"),
    ):
        pytest.fail("the body must not run")


def test_a_private_file_is_never_replaced(folder: Path) -> None:
    """A second write is refused."""
    path = folder / "key.pem"
    permissions.create_private_file(path, b"first")
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    with pytest.raises(StorageError, match="exists already"):
        permissions.create_private_file(path, b"second")
    assert path.read_bytes() == b"first"
    with pytest.raises(StorageError, match="could not be written"):
        permissions.create_private_file(folder / "none" / "key.pem", b"x")


def test_a_private_file_that_cannot_be_private_is_not_left(
    folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Nothing secret stays where others can read it."""
    monkeypatch.setattr(permissions, "restrict_to_owner", lambda path, is_dir=False: False)
    with pytest.raises(StorageError, match="can't be made private"):
        permissions.create_private_file(folder / "key.pem", b"secret")
    assert list(folder.iterdir()) == []


class FullDisk:
    """An open file on a disk with room for only its first bytes."""

    def __init__(self, handle: int, mode: str) -> None:
        self.handle = handle

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *error: object) -> None:
        os.close(self.handle)

    def write(self, data: bytes) -> None:
        os.write(self.handle, data[:2])
        raise OSError(errno.ENOSPC, os.strerror(errno.ENOSPC))


def test_a_private_file_that_cannot_be_written_whole_is_not_left(
    folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Half a key is of no use, and would stand in the way of another try."""
    path = folder / "key.pem"
    with monkeypatch.context() as patch:
        patch.setattr(os, "fdopen", FullDisk)
        with pytest.raises(StorageError, match="could not be written: No space left"):
            permissions.create_private_file(path, b"secret")
    assert list(folder.iterdir()) == []
    permissions.create_private_file(path, b"secret")
    assert path.read_bytes() == b"secret"


def test_nothing_is_made_once_the_folder_to_stay_within_is_gone(tmp_path: Path) -> None:
    """A deleted profile is not made again for what was on its way into it."""
    profile = tmp_path / "profile"
    profile.mkdir()
    permissions.make_private_dirs(profile / "a" / "b", within=profile)
    assert (profile / "a" / "b").is_dir()
    (profile / "a" / "b").rmdir()
    (profile / "a").rmdir()
    profile.rmdir()
    with pytest.raises(FileNotFoundError):
        permissions.make_private_dirs(profile / "a" / "b", within=profile)
    assert not profile.exists()
