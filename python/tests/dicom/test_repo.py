"""Both archive layouts: keeping, finding and removing instances."""

import logging
import os
import stat
import struct
import threading
from io import BytesIO
from pathlib import Path

import pytest
from pydicom import dcmread
from pydicom.dataset import Dataset
from pydicom.uid import ExplicitVRBigEndian, ImplicitVRLittleEndian, JPEGBaseline8Bit

from dicom.datasets import instance, query, uids
from iamsupercb import permissions
from iamsupercb.dicom.errors import DicomError, DicomNotFoundError, DicomStoreError
from iamsupercb.dicom.repo import files
from iamsupercb.dicom.repo.factory import LazyArchive
from iamsupercb.dicom.repo.files import is_uid
from iamsupercb.dicom.repo.filesystem import FilesystemRepo
from iamsupercb.dicom.repo.hierarchical import HierarchicalRepo


@pytest.fixture(params=[FilesystemRepo, HierarchicalRepo], ids=["filesystem", "hierarchical"])
def repo(request: pytest.FixtureRequest, tmp_path: Path) -> FilesystemRepo:
    """An empty archive of each layout."""
    return request.param(tmp_path / "archive")


def files_of(repo: FilesystemRepo) -> list[str]:
    """The instance files, by their place in the archive."""
    return sorted(path.relative_to(repo.root).as_posix() for path in repo.root.rglob("*.dcm"))


def test_an_instance_is_kept_and_given_back(repo: FilesystemRepo) -> None:
    """As a DICOM file only its owner can read."""
    sent = instance()
    repo.store(sent)
    assert repo.exists("1.2.3.1.1")
    found = repo.retrieve("1.2.3.1.1")
    assert found.PixelData == sent.PixelData
    assert str(found.PatientName) == "Test^Patient"
    where = "1.2.3.1.1.dcm" if repo.depth == 0 else "1.2.3/1.2.3.1/1.2.3.1.1.dcm"
    assert files_of(repo) == [where]
    assert stat.S_IMODE((repo.root / where).stat().st_mode) == 0o600
    assert stat.S_IMODE(repo.root.stat().st_mode) == 0o700
    assert dcmread(repo.root / where).file_meta.MediaStorageSOPInstanceUID == "1.2.3.1.1"
    repo.delete("1.2.3.1.1")
    assert not repo.exists("1.2.3.1.1")
    assert files_of(repo) == []
    assert [entry.name for entry in repo.root.iterdir() if not entry.name.startswith(".")] == []


@pytest.mark.parametrize("syntax", [ImplicitVRLittleEndian, ExplicitVRBigEndian])
def test_the_transfer_syntax_is_kept(repo: FilesystemRepo, syntax: str) -> None:
    """An instance stays in the syntax it came in."""
    repo.store(instance(syntax=syntax))
    assert repo.retrieve("1.2.3.1.1").file_meta.TransferSyntaxUID == syntax


def test_compressed_pixels_are_kept_byte_for_byte(repo: FilesystemRepo) -> None:
    """With or without a codec."""
    sent = instance(syntax=JPEGBaseline8Bit, bits=8)
    frame = b"\xff\xd8 not really a picture \xff\xd9"
    # An empty offset table and one frame, as two items.
    item = b"\xfe\xff\x00\xe0"
    sent.PixelData = item + bytes(4) + item + len(frame).to_bytes(4, "little") + frame
    sent["PixelData"].is_undefined_length = True
    repo.store(sent)
    assert repo.retrieve("1.2.3.1.1").PixelData == sent.PixelData


def test_a_dataset_without_file_meta(repo: FilesystemRepo) -> None:
    """One just made is written as explicit little endian."""
    bare = instance()
    del bare.file_meta
    repo.store(bare)
    assert (
        repo.retrieve("1.2.3.1.1").file_meta.TransferSyntaxUID.name == "Explicit VR Little Endian"
    )


@pytest.mark.parametrize(
    "uid",
    ["", "..", ".1", "1.", "1..2", "../1", "1/2", "1.2a", "1.2.3\\4", "١.٢", "1" * 65, "1 .2"],
)
@pytest.mark.parametrize("keyword", ["SOPInstanceUID", "StudyInstanceUID", "SeriesInstanceUID"])
def test_a_uid_that_could_leave_the_archive(tmp_path: Path, uid: str, keyword: str) -> None:
    """Refused before anything is written."""
    repo = HierarchicalRepo(tmp_path / "archive")
    sent = instance()
    setattr(sent, keyword, uid)
    with pytest.raises(DicomStoreError, match=keyword):
        repo.store(sent)
    assert not repo.root.exists()
    if keyword == "SOPInstanceUID":
        assert not repo.exists(uid)
        with pytest.raises(DicomNotFoundError):
            repo.retrieve(uid)
        with pytest.raises(DicomNotFoundError):
            repo.delete(uid)


@pytest.mark.parametrize("value", [" 1.2", "1.2 ", "1.2\n", "1.2\x00", None, 12])
def test_what_is_not_a_uid(value: object) -> None:
    """Not even nearly."""
    assert not is_uid(value)


def test_the_longest_uid(repo: FilesystemRepo) -> None:
    """64 characters."""
    uid = "1." * 31 + "12"
    repo.store(instance(uid))
    assert repo.exists(uid)


@pytest.mark.parametrize("keyword", ["SOPInstanceUID", "SOPClassUID"])
def test_an_instance_without_its_uids(repo: FilesystemRepo, keyword: str) -> None:
    """It can't be named."""
    sent = instance()
    del sent[keyword]
    with pytest.raises(DicomStoreError, match=keyword):
        repo.store(sent)


def test_resent_under_another_study_it_moves(tmp_path: Path) -> None:
    """A SOP Instance UID is there once."""
    repo = HierarchicalRepo(tmp_path / "archive")
    repo.store(instance())
    repo.store(instance(study="9.9", series="9.9.1"))
    assert files_of(repo) == ["9.9/9.9.1/1.2.3.1.1.dcm"]
    assert not (repo.root / "1.2.3").exists()


def test_the_newest_of_two_copies_is_given(tmp_path: Path) -> None:
    """A failure between writing and removing can leave two."""
    repo = HierarchicalRepo(tmp_path / "archive")
    repo.store(instance())
    first = repo.root / "1.2.3" / "1.2.3.1" / "1.2.3.1.1.dcm"
    old = first.read_bytes()
    repo.store(instance(study="9.9", series="9.9.1", PatientID="NEW"))
    first.parent.mkdir(parents=True)
    first.write_bytes(old)
    os.utime(first, ns=(1, 1))
    assert repo.retrieve("1.2.3.1.1").PatientID == "NEW"
    repo.delete("1.2.3.1.1")
    assert files_of(repo) == []


def test_replacing_keeps_one(repo: FilesystemRepo) -> None:
    """The later one."""
    repo.store(instance())
    repo.store(instance(PatientID="TEST-2"))
    assert len(files_of(repo)) == 1
    assert repo.retrieve("1.2.3.1.1").PatientID == "TEST-2"


def test_finding(repo: FilesystemRepo) -> None:
    """By any attribute, and headers only."""
    repo.store(instance())
    repo.store(instance("1.2.4.1.1", "1.2.4", "1.2.4.1", PatientID="TEST-2", Modality="CT"))
    repo.store(instance("1.2.3.2.1", series="1.2.3.2", InstanceNumber=5))
    assert uids(repo.find(Dataset())) == ["1.2.3.1.1", "1.2.3.2.1", "1.2.4.1.1"]
    assert uids(repo.find(query(PatientID="TEST-2"))) == ["1.2.4.1.1"]
    assert uids(repo.find(query(StudyInstanceUID="1.2.3"))) == ["1.2.3.1.1", "1.2.3.2.1"]
    assert uids(repo.find(query(StudyInstanceUID=["1.2.3", "1.2.4"], Modality="CT"))) == [
        "1.2.4.1.1"
    ]
    assert uids(repo.find(query(InstanceNumber="5"))) == ["1.2.3.2.1"]
    assert uids(repo.find(query(PatientName="Test*", StudyDate="2026*"))) == uids(
        repo.find(Dataset())
    )
    assert uids(repo.find(query(PatientID="none"))) == []
    assert all("PixelData" not in header for header in repo.find(Dataset()))


def test_an_empty_archive(repo: FilesystemRepo) -> None:
    """Nothing to find, and nothing made by looking."""
    assert list(repo.find(Dataset())) == []
    assert not repo.exists("1.2.3")
    with pytest.raises(DicomNotFoundError):
        repo.retrieve("1.2.3")
    with pytest.raises(DicomNotFoundError):
        repo.delete("1.2.3")
    assert not repo.root.exists()


def test_broken_files_are_passed_over(
    repo: FilesystemRepo, caplog: pytest.LogCaptureFixture
) -> None:
    """With one warning, which names nothing."""
    repo.store(instance())
    folder = next(repo.root.rglob("*.dcm")).parent
    (folder / "1.1.1.dcm").write_bytes(b"not DICOM, though named Test^Patient")
    (folder / "2.2.2.dcm").write_bytes(b"")
    with caplog.at_level(logging.WARNING):
        assert uids(repo.find(Dataset())) == ["1.2.3.1.1"]
        assert uids(repo.find(query(PatientID="TEST-1"))) == ["1.2.3.1.1"]
    assert "2 file(s) in the archive can't be read" in caplog.text
    assert "Test^Patient" not in caplog.text
    if repo.depth == 0:
        with pytest.raises(DicomError, match="can't be read"):
            repo.retrieve("1.1.1")


def test_an_archive_that_cannot_keep_files_private(
    repo: FilesystemRepo, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Nothing is written."""
    monkeypatch.setattr(permissions, "restrict_to_owner", lambda *args, **options: False)
    with pytest.raises(DicomStoreError, match="private") as raised:
        repo.store(instance())
    assert str(repo.root) not in str(raised.value)
    assert files_of(repo) == []


def test_an_archive_that_cannot_be_changed(tmp_path: Path) -> None:
    """A file where the folder should be."""
    (tmp_path / "archive").write_text("")
    with pytest.raises(DicomStoreError) as raised:
        FilesystemRepo(tmp_path / "archive").store(instance())
    assert str(tmp_path) not in str(raised.value)


def test_stored_at_the_same_time(tmp_path: Path) -> None:
    """Two copies of one instance never remove each other."""
    repo = HierarchicalRepo(tmp_path / "archive")
    start = threading.Barrier(6)

    def store(number: int) -> None:
        sent = instance(study=f"5.{number}", series=f"5.{number}.1")
        start.wait()
        repo.store(sent)

    threads = [threading.Thread(target=store, args=(number,)) for number in range(6)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert len(files_of(repo)) == 1


@pytest.mark.parametrize(
    ("syntax", "implicit", "little"),
    [
        ("1.2.840.10008.1.2", True, True),
        ("1.2.840.10008.1.2.1", False, True),
        ("1.2.840.10008.1.2.2", False, False),
    ],
)
def test_an_instance_with_no_file_meta(
    tmp_path: Path, syntax: str, implicit: bool, little: bool
) -> None:
    """Its syntax is the one it was read in, or explicit little endian."""
    bare = dcmread(BytesIO(files.encode(instance(syntax=syntax))))
    del bare.file_meta
    assert bare.original_encoding == (implicit, little)
    assert dcmread(BytesIO(files.encode(bare))).file_meta.TransferSyntaxUID == syntax
    built = instance()
    del built.file_meta
    assert dcmread(BytesIO(files.encode(built))).file_meta.TransferSyntaxUID == (
        "1.2.840.10008.1.2.1"
    )


def test_an_instance_that_cannot_be_encoded(tmp_path: Path) -> None:
    """Refused, quoting nothing."""
    broken = instance()
    broken.Rows = "TEST"
    repo = HierarchicalRepo(tmp_path / "archive")
    with pytest.raises(DicomStoreError, match="can't be encoded") as raised:
        repo.store(broken)
    assert "TEST" not in str(raised.value)
    assert list(repo.find(Dataset())) == []


@pytest.mark.parametrize("indexed", [True, False])
def test_a_file_that_goes_while_being_looked_at(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, indexed: bool
) -> None:
    """Passed over, without a warning."""
    repo = HierarchicalRepo(tmp_path / "archive")
    repo.store(instance())
    repo.store(instance("1.2.3.1.2"))
    if not indexed:
        monkeypatch.setattr(repo.index, "candidates", lambda wanted: None)
    real = files.read

    def read(path: Path, **options: object) -> Dataset:
        if path.name == "1.2.3.1.1.dcm":
            path.unlink(missing_ok=True)
            raise FileNotFoundError(path)
        return real(path, **options)

    monkeypatch.setattr(files, "read", read)
    assert uids(repo.find(Dataset())) == ["1.2.3.1.2"]


@pytest.mark.parametrize("mode", [0o000, 0o600, 0o500, 0o300])
@pytest.mark.parametrize("locked", [".", "archive", "archive/1.2.3", "archive/1.2.3/1.2.3.1"])
def test_folders_with_their_permissions_changed(tmp_path: Path, locked: str, mode: int) -> None:
    """Every operation works or says why in the archive's own words, naming no path."""
    outer = tmp_path / "dicom"
    archive = LazyArchive(outer / "archive")
    archive.store(instance())
    folder = outer / locked
    operations = (
        lambda: list(archive.find(Dataset())),
        lambda: list(archive.find(query(PatientID="TEST-1"))),
        lambda: archive.exists("1.2.3.1.1"),
        lambda: archive.retrieve("1.2.3.1.1"),
        lambda: archive.store(instance("1.2.3.1.2")),
        lambda: archive.delete("1.2.3.1.1"),
    )
    try:
        for operation in operations:
            folder.chmod(mode)  # changing an archive may put the permissions right
            try:
                operation()
            except DicomError as error:
                assert str(tmp_path) not in str(error)
    finally:
        folder.chmod(0o700)


def test_a_folder_that_cannot_be_listed_is_not_passed_over(tmp_path: Path) -> None:
    """An answer that left out whatever it holds would look complete."""
    repo = HierarchicalRepo(tmp_path / "archive")
    repo.store(instance())
    repo.store(instance("2.2.2", "2.2", "2.2.1"))
    series = repo.root / "2.2" / "2.2.1"
    series.chmod(0o000)
    try:
        with pytest.raises(DicomStoreError, match="can't be read: Permission denied"):
            list(repo.find(Dataset()))
    finally:
        series.chmod(0o700)


def test_delete_only_what_is_unchanged(repo: FilesystemRepo) -> None:
    """As a move asks: stored again since it was read, it stays."""
    repo.store(instance())
    seen = repo.version("1.2.3.1.1")
    assert repo.version("1.2.3.1.1") == seen
    repo.store(instance())
    assert not repo.delete("1.2.3.1.1", unchanged_since=seen)
    assert repo.exists("1.2.3.1.1")
    assert repo.delete("1.2.3.1.1", unchanged_since=repo.version("1.2.3.1.1"))
    assert not repo.exists("1.2.3.1.1")


def moved_away(folder: Path, away: Path) -> None:
    """Move a folder out of the archive and leave a link to it in its place."""
    folder.rename(away)
    folder.symlink_to(away, target_is_directory=True)


@pytest.fixture(params=["1.2.3", "1.2.3/1.2.3.1"], ids=["study", "series"])
def linked(request: pytest.FixtureRequest, tmp_path: Path) -> HierarchicalRepo:
    """An archive holding one instance behind a link."""
    repo = HierarchicalRepo(tmp_path / "archive")
    repo.store(instance())
    moved_away(repo.root / request.param, tmp_path / "away")
    return repo


def test_a_linked_folder_is_not_part_of_the_archive(linked: HierarchicalRepo) -> None:
    """Queries don't enter one, so nothing else does either."""
    assert list(linked.find(Dataset())) == []
    assert not linked.exists("1.2.3.1.1")
    with pytest.raises(DicomNotFoundError):
        linked.retrieve("1.2.3.1.1")
    with pytest.raises(DicomNotFoundError):
        linked.delete("1.2.3.1.1")


def test_nothing_is_removed_through_a_link(linked: HierarchicalRepo, tmp_path: Path) -> None:
    """Sent again under another study, an instance does not move out of what a link leads to."""
    linked.store(instance(study="9.9", series="9.9.1"))
    assert [path.name for path in (tmp_path / "away").rglob("*.dcm")] == ["1.2.3.1.1.dcm"]
    assert uids(linked.find(Dataset())) == ["1.2.3.1.1"]


def test_nothing_is_written_through_a_link(linked: HierarchicalRepo, tmp_path: Path) -> None:
    """It would be kept where no query would find it."""
    with pytest.raises(DicomStoreError, match="is a link") as raised:
        linked.store(instance("1.2.3.1.2"))
    assert str(tmp_path) not in str(raised.value)
    assert [path.name for path in (tmp_path / "away").rglob("*.dcm")] == ["1.2.3.1.1.dcm"]


def test_an_archive_that_is_itself_a_link(tmp_path: Path) -> None:
    """The whole archive may be kept elsewhere."""
    (tmp_path / "away").mkdir()
    (tmp_path / "archive").symlink_to(tmp_path / "away", target_is_directory=True)
    repo = HierarchicalRepo(tmp_path / "archive")
    repo.store(instance())
    assert uids(repo.find(Dataset())) == ["1.2.3.1.1"]
    assert repo.delete("1.2.3.1.1")


def test_a_look_says_what_looking_for_each_would(repo: FilesystemRepo) -> None:
    """One that is not there has nothing, and neither has one that was not asked about."""
    repo.store(instance("1.1.1.1", "1.1", "1.1.1"))
    repo.store(instance("1.2.1.1", "1.2", "1.2.1"))
    held = repo.look(["1.1.1.1", "9.9", "../x"])
    assert held("1.1.1.1") == repo._copies("1.1.1.1") != []
    assert held("9.9") == []
    # What has gone since is not told of.
    repo.delete("1.1.1.1")
    assert held("1.1.1.1") == []


def test_a_delete_finds_what_has_moved_since_the_look(tmp_path: Path) -> None:
    """Stored again under another series, it is deleted where it is."""
    repo = HierarchicalRepo(tmp_path / "archive")
    repo.store(instance())
    held = repo.look(["1.2.3.1.1"])
    repo.store(instance(series="1.2.3.9"))
    assert repo.delete("1.2.3.1.1", held=held)
    assert files_of(repo) == []


@pytest.mark.skipif(os.geteuid() == 0, reason="root reads any folder")
def test_a_look_finds_what_is_in_a_folder_that_can_not_be_listed(tmp_path: Path) -> None:
    """One that can be entered and not listed is asked about each."""
    repo = HierarchicalRepo(tmp_path / "archive")
    repo.store(instance())
    series = repo.root / "1.2.3" / "1.2.3.1"
    series.chmod(0o300)
    try:
        assert repo.look(["1.2.3.1.1"])("1.2.3.1.1") == [series / "1.2.3.1.1.dcm"]
    finally:
        series.chmod(0o700)


def test_a_delete_looks_for_the_files_once(
    repo: FilesystemRepo, monkeypatch: pytest.MonkeyPatch
) -> None:
    """In the layout by study, looking asks every series folder."""
    repo.store(instance())
    looked: list[str] = []
    copies = repo._copies
    monkeypatch.setattr(repo, "_copies", lambda uid: looked.append(uid) or copies(uid))
    assert repo.delete("1.2.3.1.1")
    assert looked == ["1.2.3.1.1"]
    assert not repo.exists("1.2.3.1.1")


@pytest.mark.skipif(os.geteuid() == 0, reason="root reads any folder")
def test_a_folder_that_can_not_be_read_is_passed_over(tmp_path: Path) -> None:
    """The other studies are still found."""
    repo = HierarchicalRepo(tmp_path / "archive")
    repo.store(instance("1.1.1.1", "1.1", "1.1.1"))
    repo.store(instance("1.2.1.1", "1.2", "1.2.1"))
    (repo.root / "1.1").chmod(0)
    try:
        assert repo.exists("1.2.1.1")
        assert not repo.exists("1.1.1.1")
    finally:
        (repo.root / "1.1").chmod(0o700)


@pytest.mark.skipif(os.geteuid() == 0, reason="root enters any folder")
def test_a_folder_that_can_not_be_entered_says_so(tmp_path: Path) -> None:
    """Only for what it holds: a second copy would be kept, or an instance thought gone."""
    repo = HierarchicalRepo(tmp_path / "archive")
    repo.store(instance("1.1.1.1", "1.1", "1.1.1"))
    repo.store(instance("1.2.1.1", "1.2", "1.2.1"))
    (repo.root / "1.1" / "1.1.1").chmod(0o600)
    try:
        assert repo.exists("1.2.1.1")
        with pytest.raises(DicomStoreError, match="the archive can't be read: Permission denied"):
            repo.exists("1.1.1.1")
        with pytest.raises(DicomStoreError, match="the archive can't be read: Permission denied"):
            repo.delete("1.1.1.1")
        # The same of one looked for with others, and only of it.
        held = repo.look(["1.1.1.1", "1.2.1.1"])
        with pytest.raises(DicomStoreError, match="the archive can't be read: Permission denied"):
            repo.delete("1.1.1.1", held=held)
        assert repo.delete("1.2.1.1", held=held)
    finally:
        (repo.root / "1.1" / "1.1.1").chmod(0o700)


def test_a_sequence_that_can_not_be_parsed_leaves_the_file_readable(tmp_path: Path) -> None:
    """Looked into for the sake of signed values, and passed over."""
    data = files.encode(instance(syntax=ImplicitVRLittleEndian, PixelRepresentation=1))
    broken = struct.pack("<HHI", 0x0008, 0x1140, 3) + b"abc"  # too short to hold an item
    at = data.index(struct.pack("<HH", 0x0010, 0x0010))  # before the patient's name
    path = tmp_path / "image.dcm"
    path.write_bytes(data[:at] + broken + data[at:])
    read = files.read(path)
    assert read.PatientID == "TEST-1"
    with pytest.raises(OSError):  # it is broken still, and says so where it is used
        read["ReferencedImageSequence"]


def test_a_broken_pixel_representation_leaves_the_file_readable(tmp_path: Path) -> None:
    """Whether the pixels are signed is then not known."""
    data = files.encode(instance(syntax=ImplicitVRLittleEndian, PixelRepresentation=1))
    signed = struct.pack("<HHIH", 0x0028, 0x0103, 2, 1)
    assert data.count(signed) == 1
    path = tmp_path / "image.dcm"
    path.write_bytes(data.replace(signed, struct.pack("<HHI", 0x0028, 0x0103, 3) + b"abc"))
    assert files.read(path).PatientID == "TEST-1"
