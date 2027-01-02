"""Each profile's archive: its recorded layout, and copying and moving between profiles."""

import json
import logging
from pathlib import Path

import pytest
from pydicom.dataset import Dataset

from dicom.datasets import instance, query, uids, walks_of
from iamsupercb import paths, permissions, profiles
from iamsupercb.dicom.errors import (
    DicomConflictError,
    DicomError,
    DicomNotFoundError,
    DicomStoreError,
)
from iamsupercb.dicom.repo import factory
from iamsupercb.dicom.repo.factory import (
    MARKER_NAME,
    LazyArchive,
    RepoType,
    archive_dir,
    archive_of,
    open_existing_repo,
    open_repo,
    profile_archive_dir,
    transfer_between_profiles,
)
from iamsupercb.dicom.repo.filesystem import FilesystemRepo
from iamsupercb.dicom.repo.hierarchical import HierarchicalRepo
from iamsupercb.dicom.repo.transfer import Transferred, transfer
from iamsupercb.errors import ProfileError


def recorded(root: Path) -> str:
    """What the marker says."""
    return json.loads((root / MARKER_NAME).read_text())["type"]


def test_one_archive_for_each_profile(app_root: Path) -> None:
    """In its ephemeral folder."""
    profiles.create_profile("Work")
    assert profile_archive_dir("work") == (
        app_root / "profiles" / "Work" / "ephemeral" / "dicom" / "archive"
    )
    assert archive_dir() == app_root / "profiles" / "default" / "ephemeral" / "dicom" / "archive"
    with pytest.raises(ProfileError):
        profile_archive_dir("none")


def test_the_layout_is_recorded_once(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    """A later request for another one is not obeyed."""
    root = tmp_path / "archive"
    assert isinstance(open_repo(root), HierarchicalRepo)
    assert recorded(root) == "hierarchical"
    with caplog.at_level(logging.WARNING):
        assert isinstance(open_repo(root), HierarchicalRepo)
        assert caplog.text == ""
        assert isinstance(open_repo(root, RepoType.FILESYSTEM), HierarchicalRepo)
    assert "stays so" in caplog.text
    flat = tmp_path / "flat"
    assert type(open_repo(flat, RepoType.FILESYSTEM)) is FilesystemRepo
    assert recorded(flat) == "filesystem"


@pytest.mark.parametrize("layout", list(RepoType))
def test_a_lost_record_is_read_from_the_files(tmp_path: Path, layout: RepoType) -> None:
    """So that nothing stored is hidden."""
    root = tmp_path / "archive"
    open_repo(root, layout).store(instance())
    (root / MARKER_NAME).unlink()
    other = next(each for each in RepoType if each != layout)
    assert open_existing_repo(root).exists("1.2.3.1.1")
    assert open_repo(root, other).exists("1.2.3.1.1")
    assert recorded(root) == layout.value


@pytest.mark.parametrize("marker", ["{", "[]", '{"type": "cloud"}', "{}"])
def test_a_record_that_cannot_be_read(tmp_path: Path, marker: str) -> None:
    """Refused, rather than guessed."""
    root = tmp_path / "archive"
    root.mkdir()
    (root / MARKER_NAME).write_text(marker)
    with pytest.raises(DicomError, match="layout can't be read"):
        open_repo(root)


def test_an_archive_that_cannot_be_opened(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A file in the way, or a filesystem that can't keep it private."""
    (tmp_path / "file").write_text("")
    with pytest.raises(DicomStoreError, match="can't be"):
        open_repo(tmp_path / "file" / "archive")
    monkeypatch.setattr(permissions, "restrict_to_owner", lambda *args, **options: False)
    with pytest.raises(DicomStoreError, match="private"):
        open_repo(tmp_path / "archive")


def test_an_archive_that_cannot_be_looked_into(tmp_path: Path) -> None:
    """Reported without its path."""
    root = tmp_path / "archive"
    root.mkdir(mode=0o000)
    try:
        with pytest.raises((DicomStoreError, DicomError)) as raised:
            open_existing_repo(root)
        assert str(tmp_path) not in str(raised.value)
    finally:
        root.chmod(0o700)


def test_reading_makes_no_archive(tmp_path: Path) -> None:
    """Only storing does."""
    lazy = LazyArchive(tmp_path / "archive")
    assert open_existing_repo(tmp_path / "archive") is None
    assert not lazy.exists("1.2")
    assert list(lazy.find(Dataset())) == []
    for attempt in (lazy.retrieve, lazy.delete):
        with pytest.raises(DicomNotFoundError):
            attempt("1.2")
    assert not (tmp_path / "archive").exists()
    lazy.store(instance())
    assert lazy.exists("1.2.3.1.1")
    assert uids(lazy.find(Dataset())) == ["1.2.3.1.1"]
    assert lazy.retrieve("1.2.3.1.1").PatientID == "TEST-1"
    lazy.delete("1.2.3.1.1")
    assert not lazy.exists("1.2.3.1.1")


@pytest.fixture
def two(app_root: Path) -> tuple[LazyArchive, LazyArchive]:
    """Profile `default` with two patients, and an empty profile `work`."""
    profiles.create_profile("work")
    source = LazyArchive(profile_archive_dir("default"))
    source.store(instance())
    source.store(instance("2.2.2", "2.2", "2.2.1", PatientID="TEST-2"))
    return source, LazyArchive(profile_archive_dir("work"))


def test_copy(two: tuple[LazyArchive, LazyArchive]) -> None:
    """What matches, leaving the source."""
    source, work = two
    done = transfer_between_profiles("default", "work", query(PatientID="TEST-2"))
    assert done == Transferred(copied=1)
    assert str(done) == "copied=1 skipped=0 failed=0 removed=0"
    assert uids(work.find(Dataset())) == ["2.2.2"]
    assert len(uids(source.find(Dataset()))) == 2


def test_move(two: tuple[LazyArchive, LazyArchive]) -> None:
    """What the destination has stored goes from the source."""
    source, work = two
    done = transfer_between_profiles("default", "work", Dataset(), move=True)
    assert done == Transferred(copied=2, removed=2)
    assert uids(source.find(Dataset())) == []
    assert len(uids(work.find(Dataset()))) == 2


def test_what_is_there_already(two: tuple[LazyArchive, LazyArchive]) -> None:
    """Skipped and not removed, unless it is to be overwritten."""
    source, work = two
    work.store(instance(PatientID="TEST-old"))
    done = transfer_between_profiles("default", "work", Dataset(), move=True)
    assert done == Transferred(copied=1, skipped=1, removed=1)
    assert uids(source.find(Dataset())) == ["1.2.3.1.1"]
    assert work.retrieve("1.2.3.1.1").PatientID == "TEST-old"
    done = transfer_between_profiles("default", "work", Dataset(), move=True, overwrite=True)
    assert done == Transferred(copied=1, removed=1)
    assert work.retrieve("1.2.3.1.1").PatientID == "TEST-1"


def test_a_dry_run_changes_nothing(two: tuple[LazyArchive, LazyArchive]) -> None:
    """It only counts."""
    source, work = two
    done = transfer_between_profiles("default", "work", Dataset(), move=True, dry_run=True)
    assert done == Transferred(copied=2, removed=2)
    assert len(uids(source.find(Dataset()))) == 2
    assert not work.root.exists()


@pytest.mark.parametrize("fails", ["store", "report"])
def test_a_move_keeps_what_was_not_stored(
    two: tuple[LazyArchive, LazyArchive],
    monkeypatch: pytest.MonkeyPatch,
    fails: str,
) -> None:
    """Whether the destination fails or does not report the instance."""
    source, work = two
    if fails == "store":
        (work.root.parent).mkdir(parents=True)
        work.root.write_text("in the way")
    else:  # said to be kept, and it is nowhere
        nowhere = work.root / "nowhere.dcm"
        monkeypatch.setattr(work, "store", lambda *args, **options: nowhere)
    done = transfer(source, work, Dataset(), move=True)
    assert done == Transferred(failed=2)
    assert len(uids(source.find(Dataset()))) == 2


def test_an_instance_with_no_usable_uid(tmp_path: Path, two: tuple) -> None:
    """One put there by hand is left."""
    source, work = two

    class Odd(LazyArchive):
        def find(self, asked: Dataset):
            yield Dataset()

    assert transfer(Odd(source.root), work, Dataset(), move=True) == Transferred(failed=1)


@pytest.mark.parametrize("destination", ["default", "DEFAULT"])
def test_an_archive_is_not_moved_onto_itself(app_root: Path, destination: str) -> None:
    """Which would delete everything."""
    LazyArchive(profile_archive_dir("default")).store(instance())
    with pytest.raises(DicomConflictError, match="same archive"):
        transfer_between_profiles("default", destination, Dataset(), move=True)


def test_two_names_for_one_archive(two: tuple[LazyArchive, LazyArchive]) -> None:
    """A link from one profile's archive to another's counts."""
    source, work = two
    work.root.parent.mkdir(parents=True)
    work.root.symlink_to(source.root)
    with pytest.raises(DicomConflictError):
        transfer_between_profiles("default", "work", Dataset(), move=True)
    assert len(uids(source.find(Dataset()))) == 2


def test_deleting_a_profile_takes_its_archive(two: tuple[LazyArchive, LazyArchive]) -> None:
    """And cloning one copies no instance."""
    _, work = two
    work.store(instance())
    profiles.clone_profile("work", "other")
    assert not profile_archive_dir("other").exists()
    paths.use_profile("default")
    profiles.delete_profile("work")
    assert not work.root.exists()


def test_the_marker_is_a_layout_the_factory_knows() -> None:
    """Every type has one."""
    assert set(factory._LAYOUTS) == set(RepoType)


def test_a_store_never_brings_a_profile_back(app_root: Path) -> None:
    """Whether it was deleted before the archive was made or after."""
    profiles.create_profile("work")
    archive = archive_of("work")
    archive.store(instance())
    opened = open_existing_repo(archive.root, archive.within)
    profiles.delete_profile("work")
    with pytest.raises(DicomStoreError, match="the profile of this archive is gone"):
        archive.store(instance())
    # One that was already open when the profile went.
    with pytest.raises(DicomStoreError):
        opened.store(instance())
    with pytest.raises(DicomNotFoundError):
        archive.delete("1.2.3.1.1")
    assert not (paths.profiles_root() / "work").exists()


@pytest.mark.parametrize("series", ["1.2.3.1", "1.2.3.9"], ids=["same-series", "another"])
@pytest.mark.parametrize("layout", list(RepoType))
def test_a_move_keeps_what_was_stored_again(
    two: tuple[LazyArchive, LazyArchive],
    monkeypatch: pytest.MonkeyPatch,
    layout: RepoType,
    series: str,
) -> None:
    """A sender may correct an instance while it is being moved."""
    profiles.create_profile("old")
    source = LazyArchive(archive_dir("old"), layout)
    source.store(instance(PatientID="TEST-first"))
    _, work = two
    real = work.store

    def store_while_it_is_sent_again(dataset: Dataset, data=None, replace=True):
        stored = real(dataset, data, replace)
        source.store(instance(series=series, PatientID="TEST-corrected"))
        return stored

    monkeypatch.setattr(work, "store", store_while_it_is_sent_again)
    assert transfer(source, work, Dataset(), move=True) == Transferred(copied=1, failed=1)
    assert source.retrieve("1.2.3.1.1").PatientID == "TEST-corrected"
    assert work.retrieve("1.2.3.1.1").PatientID == "TEST-first"


def test_a_move_looks_through_each_archive_once(
    two: tuple[LazyArchive, LazyArchive], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Not once for each question about each instance: there can be thousands of series."""
    source, work = two
    work.store(instance("3.3.3", "3.3", "3.3.1"))
    walked = walks_of(monkeypatch)
    assert transfer(source, work, Dataset(), move=True) == Transferred(copied=2, removed=2)
    assert walked.count(source.root) == 1
    # Once for what is there already, and once for each stored, which looks for itself.
    assert walked.count(work.root) == 1 + 2


def test_a_move_follows_what_went_to_another_series_before_its_turn(
    two: tuple[LazyArchive, LazyArchive], monkeypatch: pytest.MonkeyPatch
) -> None:
    """It is not where it was looked for, and is found where it is."""
    source, work = two
    real = work.store
    first: list[str] = []

    def store(dataset: Dataset, data=None, replace=True):
        if not first:
            first.append(dataset.SOPInstanceUID)
            source.store(instance("2.2.2", "2.2", "2.2.9", PatientID="TEST-moved"))
        return real(dataset, data, replace)

    monkeypatch.setattr(work, "store", store)
    assert transfer(source, work, Dataset(), move=True) == Transferred(copied=2, removed=2)
    assert first == ["1.2.3.1.1"]  # so the one that moved was still to come
    assert uids(source.find(Dataset())) == []
    assert work.retrieve("2.2.2").PatientID == "TEST-moved"


def test_what_arrives_during_a_transfer_is_not_replaced(
    two: tuple[LazyArchive, LazyArchive], monkeypatch: pytest.MonkeyPatch
) -> None:
    """The destination was looked through before it came: storing looks again."""
    source, work = two
    work.store(instance("3.3.3", "3.3", "3.3.1"))
    real = source.retrieve

    def retrieve(uid: str, held=None) -> Dataset:
        if uid == "1.2.3.1.1":
            work.store(instance(PatientID="TEST-arrived"))
        return real(uid, held)

    monkeypatch.setattr(source, "retrieve", retrieve)
    done = transfer(source, work, Dataset(), move=True)
    assert done == Transferred(copied=1, skipped=1, removed=1)
    assert work.retrieve("1.2.3.1.1").PatientID == "TEST-arrived"
    assert uids(source.find(Dataset())) == ["1.2.3.1.1"]
