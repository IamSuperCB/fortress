"""An archive as studies, series and instances."""

import io
import zipfile
from pathlib import Path

import pytest
from pydicom.dataelem import RawDataElement
from pydicom.dataset import Dataset
from pydicom.sequence import Sequence
from pydicom.tag import Tag

from dicom.datasets import instance, walks_of
from iamsupercb.dicom.errors import DicomNotFoundError
from iamsupercb.dicom.repo import browse, files
from iamsupercb.dicom.repo.browse import Order, Search
from iamsupercb.dicom.repo.filesystem import FilesystemRepo
from iamsupercb.dicom.repo.hierarchical import HierarchicalRepo


@pytest.fixture(params=[FilesystemRepo, HierarchicalRepo], ids=["filesystem", "hierarchical"])
def repo(request: pytest.FixtureRequest, tmp_path: Path) -> FilesystemRepo:
    """Two studies: the older with two series, the newer with one."""
    repo = request.param(tmp_path / "archive")
    old = {"StudyDescription": "Head", "SeriesDescription": "Axial", "SeriesNumber": 2}
    repo.store(instance("1.2.3.1.10", InstanceNumber=10, **old))
    repo.store(instance("1.2.3.1.2", InstanceNumber=2, **old))
    repo.store(instance("1.2.3.1.99", **old))
    repo.store(instance("1.2.3.2.1", series="1.2.3.2", Modality="CT", SeriesNumber=1))
    repo.store(
        instance(
            "2.2.2.2.2",
            "2.2",
            "2.2.2",
            PatientID="TEST-2",
            PatientName="Other^Person",
            Modality="MR",
            StudyDate="20260202",
        )
    )
    return repo


def test_the_studies(repo: FilesystemRepo) -> None:
    """The newest first, each with what it holds."""
    found = browse.studies(repo)
    assert (found["total"], found["all"], found["page"], found["left_out"]) == (2, 2, 1, 0)
    assert [each["study_uid"] for each in found["studies"]] == ["2.2", "1.2.3"]
    assert found["studies"][1] == {
        "study_uid": "1.2.3",
        "patient_name": "Test^Patient",
        "patient_id": "TEST-1",
        "accession_number": "",
        "study_date": "20260101",
        "description": "Head",
        "modalities": ["CT", "OT"],
        "series": 2,
        "instances": 4,
    }


def test_the_series_of_a_study(repo: FilesystemRepo) -> None:
    """By their number."""
    found = browse.study(repo, "1.2.3")
    assert found["study"]["instances"] == 4
    assert found["series"] == [
        {
            "series_uid": "1.2.3.2",
            "number": "1",
            "modality": "CT",
            "description": "",
            "instances": 1,
        },
        {
            "series_uid": "1.2.3.1",
            "number": "2",
            "modality": "OT",
            "description": "Axial",
            "instances": 3,
        },
    ]


def test_the_instances_of_a_series(repo: FilesystemRepo) -> None:
    """By their number as a number, and those without one last."""
    found = browse.series(repo, "1.2.3", "1.2.3.1")
    assert [each["number"] for each in found["instances"]] == ["2", "10", ""]
    assert found["series"]["instances"] == 3
    assert found["study"]["series"] == 2


@pytest.mark.parametrize("uid", ["9.9", "*", "1.2.*", "1.2.?", "1.2.3\\2.2"])
def test_what_names_no_study(repo: FilesystemRepo, uid: str) -> None:
    """Nothing is a wildcard here."""
    with pytest.raises(DicomNotFoundError, match="study"):
        browse.instances_of(repo, uid)
    with pytest.raises(DicomNotFoundError, match="series"):
        browse.instances_of(repo, "1.2.3", uid)
    with pytest.raises(DicomNotFoundError, match="series"):
        browse.series(repo, "1.2.3", uid)


def test_no_archive(tmp_path: Path) -> None:
    """Empty, and looking makes nothing."""
    empty = {"studies": [], "total": 0, "all": 0, "page": 1, "left_out": 0}
    assert browse.studies(None) == empty
    assert browse.studies(HierarchicalRepo(tmp_path / "none")) == empty
    assert list(tmp_path.glob("none")) == []


def test_what_cannot_be_listed_is_counted(tmp_path: Path) -> None:
    """A broken file, and an instance of no study."""
    repo = FilesystemRepo(tmp_path / "archive")
    repo.store(instance())
    lone = instance("5.5")
    del lone.StudyInstanceUID
    repo.store(lone)
    (repo.root / "6.6.dcm").write_bytes(b"not a DICOM file")
    found = browse.studies(repo)
    assert found["left_out"] == 2
    assert [each["instances"] for each in found["studies"]] == [1]


def test_without_an_index(repo: FilesystemRepo, monkeypatch: pytest.MonkeyPatch) -> None:
    """The files say the same."""
    (repo.root / "6.6.dcm").write_bytes(b"not a DICOM file")
    indexed = browse.studies(repo), browse.study(repo, "1.2.3")
    monkeypatch.setattr(repo.index, "entries", lambda wanted: None)
    assert (browse.studies(repo), browse.study(repo, "1.2.3")) == indexed


@pytest.mark.parametrize(
    ("tag", "vr", "value"),
    [
        (Tag(0x00200013), "IS", b"abc "),
        (Tag(0x0008103E), "LO", b"+2AA-"),
        (Tag(0x00080050), "SH", b"+2AA-"),
    ],
    ids=["InstanceNumber", "SeriesDescription", "AccessionNumber"],
)
def test_a_value_only_shown_that_cannot_be_read(
    tmp_path: Path, tag: Tag, vr: str, value: bytes
) -> None:
    """Its instance is listed still."""
    repo = FilesystemRepo(tmp_path / "archive")
    dataset = instance()
    if vr != "IS":
        dataset.SpecificCharacterSet = "utf-7"
    dataset[tag] = RawDataElement(tag, vr, len(value), value, 0, False, True)
    repo.store(dataset)
    found = browse.series(repo, "1.2.3", "1.2.3.1")
    assert [each["instance_uid"] for each in found["instances"]] == ["1.2.3.1.1"]
    listed = browse.studies(repo)
    assert listed["left_out"] == 0
    assert listed["studies"][0]["accession_number"] == ""


def test_the_elements_of_an_instance(tmp_path: Path) -> None:
    """As text: a sequence with its items, binary as its size, long text cut."""
    code = Dataset()
    code.CodeValue = "T-D1100"
    items = []
    for number in range(25):
        item = Dataset()
        item.InstanceNumber = number
        items.append(item)
    dataset = instance(
        StudyDescription="x" * 300,
        ImageType=["ORIGINAL", "PRIMARY"],
        AnatomicRegionSequence=Sequence([code]),
        ReferencedImageSequence=Sequence(items),
        EncapsulatedDocument=b"12345678",
    )
    repo = FilesystemRepo(tmp_path / "archive")
    repo.store(dataset)
    lines = browse.tag_lines(repo.path_of("1.2.3.1.1"), Order("tag", size=200))["lines"]
    shown = {each["name"]: each for each in lines if each["depth"] == 0}
    assert shown["Transfer Syntax UID"]["value"] == "1.2.840.10008.1.2.1"
    assert shown["Patient's Name"] == {
        "depth": 0,
        "tag": "(0010,0010)",
        "name": "Patient's Name",
        "vr": "PN",
        "value": "Test^Patient",
    }
    assert shown["Image Type"]["value"] == "ORIGINAL\\PRIMARY"
    assert shown["Study Description"]["value"] == "x" * 200 + "…"
    assert shown["Encapsulated Document"]["value"] == "(8 bytes)"
    assert shown["Anatomic Region Sequence"]["value"] == "1 item(s)"
    at = lines.index(shown["Anatomic Region Sequence"])
    assert [(each["depth"], each["name"], each["value"]) for each in lines[at + 1 : at + 3]] == [
        (1, "Item 1", ""),
        (1, "Code Value", "T-D1100"),
    ]
    assert shown["Referenced Image Sequence"]["value"] == "25 item(s)"
    assert len([each for each in lines if each["name"].startswith("Item ")]) == 1 + 20


def test_an_element_that_cannot_be_decoded() -> None:
    """It says so, and the rest is shown."""
    dataset = Dataset()
    dataset.PatientID = "TEST-1"
    tag = Tag(0x00280010)
    dataset[tag] = RawDataElement(tag, "US", 3, b"abc", 0, False, True)
    assert [(each["tag"], each["value"]) for each in browse.tags(dataset)] == [
        ("(0010,0020)", "TEST-1"),
        ("(0028,0010)", "(can't be read)"),
    ]


def test_the_frames(tmp_path: Path) -> None:
    """How many there are to draw, and none without an image."""
    repo = FilesystemRepo(tmp_path / "archive")
    repo.store(instance(frames=3))
    plain = instance("5.5")
    del plain.Rows, plain.Columns, plain.PixelData
    repo.store(plain)
    assert browse.frames_of(repo.path_of("1.2.3.1.1")) == 3
    assert browse.frames_of(repo.path_of("5.5")) == 0


def test_a_zip(repo: FilesystemRepo) -> None:
    """The files as they are kept, by series, without one that has gone meanwhile."""
    rows = browse.instances_of(repo, "1.2.3")
    kept = {values["SOPInstanceUID"]: path.read_bytes() for path, values in rows}
    repo.delete("1.2.3.1.99")
    pieces = list(browse.zipped(rows))
    assert len(pieces) > 1
    with zipfile.ZipFile(io.BytesIO(b"".join(pieces))) as archive:
        assert archive.testzip() is None
        assert sorted(archive.namelist()) == [
            "1.2.3.1/1.2.3.1.10.dcm",
            "1.2.3.1/1.2.3.1.2.dcm",
            "1.2.3.2/1.2.3.2.1.dcm",
        ]
        assert archive.read("1.2.3.2/1.2.3.2.1.dcm") == kept["1.2.3.2.1"]


def test_removing(repo: FilesystemRepo, monkeypatch: pytest.MonkeyPatch) -> None:
    """What went and what couldn't: one gone already is neither."""
    assert browse.remove(repo, ["1.2.3.1.2", "9.9"]) == {"removed": 1, "failed": 0}

    def refuse(uid: str, unchanged_since: object = None, held: object = None) -> bool:
        raise files.DicomStoreError("the archive can't be changed")

    monkeypatch.setattr(repo, "delete", refuse)
    assert browse.remove(repo, ["1.2.3.1.10"]) == {"removed": 0, "failed": 1}


def test_removing_many_looks_through_the_archive_once(
    repo: FilesystemRepo, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Not once for each instance: there can be thousands of series."""
    uids = [values["SOPInstanceUID"] for _, values in browse.instances_of(repo, "1.2.3")]
    walked = walks_of(monkeypatch)
    assert browse.remove(repo, uids) == {"removed": 4, "failed": 0}
    assert walked.count(repo.root) == (1 if isinstance(repo, HierarchicalRepo) else 0)


def test_removing_a_file_added_by_hand_under_another_name(repo: FilesystemRepo) -> None:
    """It can't be deleted, and the answer must not say that all went."""
    named = repo.path_of("1.2.3.1.2")
    other = named.with_name("added-by-hand.dcm")
    named.rename(other)
    uids = [values["SOPInstanceUID"] for _, values in browse.instances_of(repo, "1.2.3")]
    assert browse.remove(repo, uids) == {"removed": 3, "failed": 1}
    assert other.is_file()


@pytest.fixture
def unlike(tmp_path: Path) -> FilesystemRepo:
    """Three studies, `1` to `3`, that differ in every column, each lacking something."""
    repo = FilesystemRepo(tmp_path / "archive")

    def keep(study: str, instances: int, series: int, **attributes: object) -> None:
        for number in range(instances):
            sop, of = f"{study}.{number}", f"{study}.{number % series}"
            repo.store(instance(sop, study, of, **attributes))

    keep(
        "1",
        1,
        1,
        PatientName="adams",
        PatientID="3",
        StudyDate="20260101",
        AccessionNumber="a30",
        StudyDescription="Chest",
        Modality="CT",
    )
    keep(
        "2",
        2,
        2,
        PatientName="Baker",
        PatientID="1",
        StudyDate="",
        StudyDescription="",
        Modality="MR",
    )
    keep(
        "3",
        3,
        1,
        PatientName="",
        PatientID="2",
        StudyDate="20260303",
        AccessionNumber="B10",
        StudyDescription="abdomen",
        Modality="",
    )
    return repo


@pytest.mark.parametrize(
    ("column", "rising", "falling"),
    [
        # In any case, and the study with no name last both ways.
        ("patient_name", "123", "213"),
        ("patient_id", "231", "132"),
        ("accession_number", "132", "312"),
        ("study_date", "132", "312"),
        ("description", "312", "132"),
        ("modalities", "123", "213"),
        # Studies `1` and `3` tie, and keep their order: by name, so `3` first.
        ("series", "312", "231"),
        ("instances", "123", "321"),
    ],
)
def test_studies_by_a_column(
    unlike: FilesystemRepo, column: str, rising: str, falling: str
) -> None:
    for descending, expected in ((False, rising), (True, falling)):
        found = browse.studies(unlike, Order(column, descending))["studies"]
        assert "".join(each["study_uid"] for each in found) == expected


@pytest.mark.parametrize(
    ("page", "size", "shown", "answered"),
    [(1, 2, "12", 1), (2, 2, "3", 2), (9, 2, "3", 2), (2, 3, "123", 1), (1, 200, "123", 1)],
)
def test_a_page_of_studies(
    unlike: FilesystemRepo, page: int, size: int, shown: str, answered: int
) -> None:
    """One past the end is the last one."""
    found = browse.studies(unlike, Order("instances", page=page, size=size))
    assert "".join(each["study_uid"] for each in found["studies"]) == shown
    assert (found["page"], found["total"], found["all"]) == (answered, 3, 3)


@pytest.mark.parametrize(
    ("typed", "shown"),
    [
        ({}, "312"),
        ({"patient_name": " ADA "}, "1"),
        ({"patient_id": "2"}, "3"),
        ({"accession_number": " b1"}, "3"),
        ({"accession_number": "0"}, "31"),
        ({"modality": "r"}, "2"),
        ({"date": "2026-03"}, "3"),
        ({"date": "202601"}, "1"),
        ({"patient_name": "ada", "patient_id": "1"}, ""),
        ({"patient_name": "*"}, ""),
        ({"patient_name": "a?a"}, ""),
    ],
)
def test_searching_the_studies(unlike: FilesystemRepo, typed: dict[str, str], shown: str) -> None:
    """Part of each value, in any case, with no character standing for another."""
    found = browse.studies(unlike, search=Search(**typed))
    # The newest first, and the one with no date last.
    assert "".join(each["study_uid"] for each in found["studies"]) == shown
    assert (found["total"], found["all"], found["page"]) == (len(shown), 3, 1)


@pytest.mark.parametrize(
    ("column", "descending", "shown"),
    [
        ("number", False, ["1.2.3.2", "1.2.3.1"]),
        ("number", True, ["1.2.3.1", "1.2.3.2"]),
        ("modality", False, ["1.2.3.2", "1.2.3.1"]),
        ("description", False, ["1.2.3.1", "1.2.3.2"]),
        ("description", True, ["1.2.3.1", "1.2.3.2"]),
        ("instances", True, ["1.2.3.1", "1.2.3.2"]),
    ],
)
def test_series_by_a_column(
    repo: FilesystemRepo, column: str, descending: bool, shown: list[str]
) -> None:
    found = browse.study(repo, "1.2.3", Order(column, descending))
    assert [each["series_uid"] for each in found["series"]] == shown
    assert (found["total"], found["page"]) == (2, 1)


@pytest.mark.parametrize(
    ("column", "descending", "shown"),
    [
        ("number", True, ["10", "2", ""]),
        ("instance_uid", False, ["10", "2", ""]),  # as text: ...10 before ...2 before ...99
        ("instance_uid", True, ["", "2", "10"]),
    ],
)
def test_instances_by_a_column(
    repo: FilesystemRepo, column: str, descending: bool, shown: list[str]
) -> None:
    found = browse.series(repo, "1.2.3", "1.2.3.1", Order(column, descending))
    assert [each["number"] for each in found["instances"]] == shown


def test_a_page_of_a_series(repo: FilesystemRepo) -> None:
    """With the whole series counted, and its study."""
    found = browse.series(repo, "1.2.3", "1.2.3.1", Order("number", page=2, size=2))
    assert [each["number"] for each in found["instances"]] == [""]
    assert (found["total"], found["page"], found["series"]["instances"]) == (3, 2, 3)
    assert (
        browse.study(repo, "1.2.3", Order("number", page=2, size=1))["series"][0]["series_uid"]
        == "1.2.3.1"
    )


def test_the_tags_by_a_column(tmp_path: Path) -> None:
    """A sequence keeps what it holds under it, and a page counts lines."""
    code = Dataset()
    code.CodeValue = "T-D1100"
    code.CodeMeaning = "Head"
    repo = FilesystemRepo(tmp_path / "archive")
    repo.store(instance(AnatomicRegionSequence=Sequence([code]), PatientID=""))
    path = repo.path_of("1.2.3.1.1")

    def lines(order: Order) -> list[dict]:
        return browse.tag_lines(path, order)["lines"]

    by_tag = lines(Order("tag", size=200))
    top = [each["tag"] for each in by_tag if each["depth"] == 0]
    assert top == sorted(top)
    back = lines(Order("tag", True, size=200))
    assert [each["tag"] for each in back if each["depth"] == 0] == top[::-1]
    by_name = lines(Order("name", size=200))
    names = [each["name"].casefold() for each in by_name if each["depth"] == 0]
    assert names == sorted(names)
    at = [each["name"] for each in by_name].index("Anatomic Region Sequence")
    # What it holds, in its own order.
    assert [each["name"] for each in by_name[at + 1 : at + 4]] == [
        "Item 1",
        "Code Value",
        "Code Meaning",
    ]
    for descending in (False, True):
        assert lines(Order("value", descending, size=200))[-1]["name"] == "Patient ID"
    second = browse.tag_lines(path, Order("tag", page=2, size=5))
    assert second["lines"] == by_tag[5:10]
    assert (second["total"], second["page"]) == (len(by_tag), 2)
