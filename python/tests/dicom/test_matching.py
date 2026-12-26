"""One set of matching rules: wildcards, alternatives, and what is not matched on."""

import pytest
from pydicom.dataset import Dataset
from pydicom.sequence import Sequence

from dicom.datasets import instance, query
from iamsupercb.dicom.repo import matching


def met(asked: Dataset, **attributes: object) -> bool:
    """Whether an instance with the attributes meets the query."""
    return matching.matches(instance(**attributes), matching.conditions(asked))


@pytest.mark.parametrize(
    ("pattern", "name", "expected"),
    [
        ("Test^Patient", "Test^Patient", True),
        ("Test", "Test^Patient", False),
        ("Test*", "Test^Patient", True),
        ("*Patient", "Test^Patient", True),
        ("test*", "Test^Patient", False),
        ("Te?t^*", "Test^Patient", True),
        ("Test?", "Test", False),
        ("*", "", True),
        ("A[1]", "A[1]", True),
        ("A[1]", "A1", False),
        ("a.b+c", "a.b+c", True),
        ("a.b", "axb", False),
    ],
)
def test_wildcards_and_full_match(pattern: str, name: str, expected: bool) -> None:
    """`*` and `?` are the only special characters, and a value matches in full."""
    assert met(query(PatientName=pattern), PatientName=name) is expected


def test_several_values_are_alternatives() -> None:
    """In the query as a list or with backslashes, and in the instance."""
    assert met(query(Modality=["CT", "OT"]))
    assert met(query(Modality="CT\\OT"))
    assert not met(query(Modality="CT\\MR"))
    assert met(query(ImageType="AXIAL"), ImageType=["ORIGINAL", "AXIAL"])


def test_what_is_not_matched_on() -> None:
    """Empty values, sequences, the level, the character set and group lengths."""
    asked = query(
        PatientID="",
        AccessionNumber=None,
        QueryRetrieveLevel="IMAGE",
        SpecificCharacterSet="ISO_IR 192",
        ReferencedStudySequence=Sequence([query(PatientID="other")]),
    )
    asked.add_new(0x00080000, "UL", 12)
    assert matching.conditions(asked) == []
    assert met(asked)


def test_a_missing_attribute() -> None:
    """Only `*`, which asks for nothing, matches what is not there."""
    assert met(query(AccessionNumber="*"))
    assert not met(query(AccessionNumber="A*"))
    assert not met(query(AccessionNumber="?"))


def test_numbers_and_bytes_are_compared_as_text() -> None:
    """Whatever the element's kind."""
    assert met(query(InstanceNumber="7"), InstanceNumber=7)
    assert matching.values(b"a\\b") == ["a", "b"]
    assert matching.values(None) == []


def test_many_stars_do_not_take_forever() -> None:
    """A peer's pattern can't stall the archive."""
    assert not met(query(PatientName="*a" * 40 + "b"), PatientName="a" * 60)
