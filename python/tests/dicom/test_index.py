"""The index is a cache: it narrows what is read, and never changes an answer."""

import logging
import os
import sqlite3
import stat
import time
from pathlib import Path

import pytest
from pydicom.dataset import Dataset

from dicom.datasets import instance, query, uids
from iamsupercb.dicom.repo import files
from iamsupercb.dicom.repo.hierarchical import HierarchicalRepo
from iamsupercb.dicom.repo.index import INDEX_NAME, ArchiveIndex

# Far enough ahead that nothing written in a test counts as young.
LATER = 10_000_000_000


@pytest.fixture
def repo(tmp_path: Path) -> HierarchicalRepo:
    """Three instances of two patients, with an index that sees them as settled."""
    repo = HierarchicalRepo(tmp_path / "archive")
    repo.index = ArchiveIndex(repo.root, repo.depth, clock=lambda: time.time_ns() + LATER)
    repo.store(instance())
    repo.store(instance("1.2.3.1.2"))
    other = {"PatientID": "TEST-2", "Modality": "CT", "AccessionNumber": "ACC-2"}
    repo.store(instance("2.2.2.2.2", "2.2", "2.2.2", **other))
    return repo


@pytest.fixture
def reads(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """The files read from now on."""
    seen: list[str] = []
    real = files.read

    def read(path: Path, **options: object) -> Dataset:
        seen.append(path.name)
        return real(path, **options)

    monkeypatch.setattr(files, "read", read)
    return seen


def file_of(repo: HierarchicalRepo, uid: str) -> Path:
    """Where an instance is."""
    return next(repo.root.rglob(f"{uid}.dcm"))


def test_only_candidates_are_read(repo: HierarchicalRepo, reads: list[str]) -> None:
    """After the first look, a query for one patient reads one file."""
    assert uids(repo.find(query(PatientID="TEST-2"))) == ["2.2.2.2.2"]
    reads.clear()
    assert uids(repo.find(query(PatientID="TEST-2"))) == ["2.2.2.2.2"]
    assert reads == ["2.2.2.2.2.dcm"]
    reads.clear()
    assert uids(repo.find(query(Modality="C?", StudyInstanceUID="2.*"))) == ["2.2.2.2.2"]
    assert reads == ["2.2.2.2.2.dcm"]
    reads.clear()
    # An attribute the index doesn't hold narrows nothing.
    assert uids(repo.find(query(InstitutionName="*"))) == uids(repo.find(Dataset()))
    assert len(reads) == 6
    reads.clear()
    assert uids(repo.find(query(AccessionNumber="ACC-*"))) == ["2.2.2.2.2"]
    assert reads == ["2.2.2.2.2.dcm"]


def test_the_index_is_private(repo: HierarchicalRepo) -> None:
    """It holds names and IDs."""
    list(repo.find(Dataset()))
    assert stat.S_IMODE((repo.root / INDEX_NAME).stat().st_mode) == 0o600


def test_changes_by_hand_are_seen(repo: HierarchicalRepo) -> None:
    """A file added, rewritten in place, or removed."""
    assert len(uids(repo.find(Dataset()))) == 3
    path = file_of(repo, "1.2.3.1.1")
    other = files.encode(instance("7.7", "1.2.3", "1.2.3.1", PatientID="TEST-7"))
    (path.parent / "7.7.dcm").write_bytes(other)
    assert uids(repo.find(query(PatientID="TEST-7"))) == ["7.7"]

    before = path.parent.stat().st_mtime_ns
    changed = files.encode(instance(PatientID="TEST-changed"))
    with path.open("r+b") as opened:  # the folder's time does not change
        opened.write(changed)
        opened.truncate()
    assert path.parent.stat().st_mtime_ns == before
    assert uids(repo.find(query(PatientID="TEST-changed"))) == ["1.2.3.1.1"]

    file_of(repo, "2.2.2.2.2").unlink()
    assert uids(repo.find(query(PatientID="TEST-2"))) == []
    (repo.root / "2.2" / "2.2.2").rmdir()
    (repo.root / "2.2").rmdir()
    assert uids(repo.find(Dataset())) == ["1.2.3.1.1", "1.2.3.1.2", "7.7"]


def test_what_is_young_is_read_again(tmp_path: Path, reads: list[str]) -> None:
    """A change in the same instant would not show in the times."""
    repo = HierarchicalRepo(tmp_path / "archive")
    repo.store(instance())
    # The clock stays at the writing, however long a busy machine takes to get to a query.
    written = file_of(repo, "1.2.3.1.1").stat().st_mtime_ns
    repo.index = ArchiveIndex(repo.root, repo.depth, clock=lambda: written)
    for _ in range(2):
        reads.clear()
        list(repo.find(query(PatientID="none")))
        assert reads == ["1.2.3.1.1.dcm"]


def test_the_same_answers_as_reading_everything(
    repo: HierarchicalRepo, monkeypatch: pytest.MonkeyPatch
) -> None:
    """For every kind of condition."""
    queries = [
        Dataset(),
        query(PatientID="TEST*"),
        query(PatientName="*Patient", Modality=["CT", "MR"]),
        query(SOPInstanceUID="2.2.2.2.2"),
        query(StudyDate="20260101", SeriesInstanceUID="1.2.3.1"),
        query(Rows="4"),
    ]
    indexed = [uids(repo.find(each)) for each in queries]
    monkeypatch.setattr(repo.index, "candidates", lambda wanted: None)
    assert [uids(repo.find(each)) for each in queries] == indexed
    assert indexed[1] == ["1.2.3.1.1", "1.2.3.1.2", "2.2.2.2.2"]


@pytest.mark.parametrize("damage", [b"not a database at all" * 100, b"SQLite format 3\x00" + b"x"])
def test_a_corrupt_index_is_made_again(repo: HierarchicalRepo, damage: bytes) -> None:
    """Without a word: nothing was lost."""
    list(repo.find(Dataset()))
    (repo.root / INDEX_NAME).write_bytes(damage)
    assert uids(repo.find(query(PatientID="TEST-2"))) == ["2.2.2.2.2"]
    assert repo.index.candidates([]) is not None


def test_an_index_of_another_version_is_made_again(repo: HierarchicalRepo) -> None:
    """Its tables may differ."""
    list(repo.find(Dataset()))
    with sqlite3.connect(repo.root / INDEX_NAME) as database:
        database.execute("PRAGMA user_version = 99")
    assert len(uids(repo.find(Dataset()))) == 3


def test_a_locked_index_is_passed_over(
    repo: HierarchicalRepo, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """Every file is read, with one warning."""
    list(repo.find(Dataset()))
    real = sqlite3.connect
    monkeypatch.setattr(
        sqlite3, "connect", lambda path, **options: real(path, **{**options, "timeout": 0})
    )
    holder = real(repo.root / INDEX_NAME, isolation_level=None)
    holder.execute("BEGIN EXCLUSIVE")
    try:
        with caplog.at_level(logging.WARNING):
            assert uids(repo.find(query(PatientID="TEST-2"))) == ["2.2.2.2.2"]
    finally:
        holder.close()
    assert caplog.text.count("every file is read") == 1


@pytest.mark.parametrize("damage", ["folder", "readonly"])
def test_an_index_that_cannot_be_used(repo: HierarchicalRepo, damage: str) -> None:
    """A query still answers."""
    if damage == "folder":
        (repo.root / INDEX_NAME).mkdir()
    else:
        list(repo.find(Dataset()))
        (repo.root / INDEX_NAME).chmod(0o400)
        os.chmod(repo.root, 0o500)
    try:
        assert uids(repo.find(query(PatientID="TEST-2"))) == ["2.2.2.2.2"]
    finally:
        os.chmod(repo.root, 0o700)


def test_a_pipe_named_like_an_instance(repo: HierarchicalRepo) -> None:
    """It is not opened, which would hang."""
    os.mkfifo(file_of(repo, "1.2.3.1.1").parent / "8.8.dcm")
    assert len(uids(repo.find(Dataset()))) == 3


def half_a_character(uid: str) -> Dataset:
    """An instance whose name decodes to half of a character, which is not text."""
    dataset = instance(uid)
    dataset.SpecificCharacterSet = "utf-7"
    dataset["PatientName"].value = b"+2AA-"
    return dataset


def test_a_value_that_is_not_text(repo: HierarchicalRepo) -> None:
    """One instance with such a value leaves every other query as it was."""
    repo.store(half_a_character("6.6"))
    assert uids(repo.find(query(PatientID="TEST-2"))) == ["2.2.2.2.2"]
    assert len(uids(repo.find(Dataset()))) == 4
    assert "6.6" in uids(repo.find(query(StudyInstanceUID="1.2.3")))


def test_a_file_name_that_is_not_text(repo: HierarchicalRepo) -> None:
    """Put there by hand: every file is read, and the query still answers."""
    folder = file_of(repo, "1.2.3.1.1").parent
    name = os.fsencode(folder) + b"/caf\xe9.dcm"
    with open(name, "wb") as file:
        file.write(files.encode(instance("8.8")))
    assert "8.8" in uids(repo.find(Dataset()))
