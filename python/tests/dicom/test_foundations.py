"""Status codes, query classes, transfer syntaxes, peers, and the log guard."""

import logging
import warnings
from io import BytesIO

import pytest
from pydantic import ValidationError
from pydicom import config, dcmread, uid
from pydicom.dataset import Dataset
from pydicom.sequence import Sequence

from dicom.datasets import instance
from dicom.network import damaged
from iamsupercb.dicom import netlog, status
from iamsupercb.dicom.errors import (
    DicomError,
    DicomNotFoundError,
    InvalidQueryError,
    InvalidValueError,
)
from iamsupercb.dicom.remote import AllowedCaller, Destination, validate_ae_title
from iamsupercb.dicom.repo import files
from iamsupercb.dicom.sop_classes import (
    LEVEL_KEYS,
    QUERY_SOP_CLASSES,
    check_level,
    resolve_query_uid,
)
from iamsupercb.dicom.transfer_syntaxes import (
    normalize_transfer_syntaxes,
    parse_transfer_syntax,
    resolve_transfer_syntaxes,
)
from iamsupercb.errors import CoreError


def test_errors() -> None:
    """Every one is a failure the commands and routes know."""
    for error in (DicomError, DicomNotFoundError, InvalidValueError, InvalidQueryError):
        assert issubclass(error, CoreError)
    assert issubclass(InvalidQueryError, ValueError)


def test_status_codes() -> None:
    """A response after a timeout or an abort is empty."""
    assert status.status_code(None) is None
    assert status.status_code(Dataset()) is None
    answered = Dataset()
    answered.Status = status.PENDING
    assert status.status_code(answered) == 0xFF00


def test_the_query_classes_are_the_standards() -> None:
    """Each is the class the network library names."""
    for model, root in (("patient", "PatientRoot"), ("study", "StudyRoot")):
        for operation, ending in (("find", "Find"), ("move", "Move"), ("get", "Get")):
            found = uid.UID(resolve_query_uid(model.upper(), operation))
            assert found.keyword == f"{root}QueryRetrieveInformationModel{ending}"
    assert len(QUERY_SOP_CLASSES) == 2
    with pytest.raises(InvalidQueryError):
        resolve_query_uid("series", "find")
    with pytest.raises(InvalidQueryError):
        resolve_query_uid("study", "delete")


def test_query_levels() -> None:
    """The study model has no patient level."""
    assert check_level("patient", "patient") == "PATIENT"
    assert check_level("Image") == "IMAGE"
    assert set(LEVEL_KEYS) == {"PATIENT", "STUDY", "SERIES", "IMAGE"}
    for level in ("patient", "frame"):
        with pytest.raises(InvalidQueryError):
            check_level(level)


@pytest.mark.parametrize(
    "value",
    ["1.2.840.10008.1.2.5", "RLE Lossless", "rle lossless", "RLELossless", " rlelossless "],
)
def test_naming_a_transfer_syntax(value: str) -> None:
    """By UID, name or keyword."""
    assert parse_transfer_syntax(value) == uid.RLELossless


def test_lists_of_transfer_syntaxes() -> None:
    """In order and once each; none named means all of them."""
    named = ["RLELossless", "1.2.840.10008.1.2", "RLE Lossless"]
    assert normalize_transfer_syntaxes(named) == ["1.2.840.10008.1.2.5", "1.2.840.10008.1.2"]
    assert len(resolve_transfer_syntaxes([])) == 45
    assert resolve_transfer_syntaxes(["RLELossless"]) == ["1.2.840.10008.1.2.5"]
    for value in ("", "gzip", "1.2.3"):
        with pytest.raises(InvalidValueError, match="not a transfer syntax"):
            parse_transfer_syntax(value)


@pytest.mark.parametrize("title", ["A", "STORE_SCP", "has space", "x" * 16, "a.b-c"])
def test_ae_titles(title: str) -> None:
    """1 to 16 printable characters."""
    assert validate_ae_title(title) == title


@pytest.mark.parametrize(
    "title",
    ["", "x" * 17, " lead", "trail ", "   ", "a\\b", "a/b", "tab\there", "é", "a\n", ".", ".."],
)
def test_ae_titles_refused(title: str) -> None:
    """A backslash separates values, and a slash would end a web address."""
    with pytest.raises(InvalidValueError):
        validate_ae_title(title)


@pytest.mark.parametrize(
    ("host", "address", "allowed"),
    [
        ("", "203.0.113.9", True),
        ("10.0.0.5", "10.0.0.5", True),
        ("10.0.0.5", "10.0.0.6", False),
        ("10.0.0.0/24", "10.0.0.200", True),
        ("10.0.0.7/24", "10.0.0.200", True),
        ("10.0.0.0/24", "10.0.1.1", False),
        ("10.0.0.5", "::ffff:10.0.0.5", True),
        ("::1", "::1", True),
        ("::1", "127.0.0.1", False),
        ("10.0.0.5", "not an address", False),
    ],
)
def test_who_may_call(host: str, address: str, allowed: bool) -> None:
    """By title, and by address or subnet if one is given."""
    caller = AllowedCaller(ae_title="SCU", host=host)
    assert caller.allows("SCU", address) is allowed
    assert caller.allows("SCU  ", address) is allowed
    assert not caller.allows("OTHER", address)


@pytest.mark.parametrize(
    "host",
    [
        "server.example",
        "10.0.0.0/33",
        "10.0.0.256",
        "fe80::1%a\nb",
        "fe80::1% a",
    ],
)
def test_a_caller_is_not_named_by_host_name(host: str) -> None:
    """A name could be made to point anywhere."""
    with pytest.raises(ValidationError, match="IP address or subnet"):
        AllowedCaller(ae_title="SCU", host=host)


def test_a_caller_with_a_very_long_host() -> None:
    """No address is longer than a name can be."""
    with pytest.raises(ValidationError, match="at most 253"):
        AllowedCaller(ae_title="SCU", host="::1%" + "a" * 250)


def test_a_caller_on_a_named_interface() -> None:
    """A zone that names an interface is part of an address."""
    assert AllowedCaller(ae_title="SCU", host="fe80::1%eth0.100").host == "fe80::1%eth0.100"


def test_a_destination() -> None:
    """A host and a port, with the syntaxes it takes kept as UIDs."""
    made = Destination(
        ae_title="ARCHIVE", host="pacs.example", port=104, transfer_syntaxes=["RLELossless"]
    )
    assert made.transfer_syntaxes == ["1.2.840.10008.1.2.5"]
    assert not made.tls


@pytest.mark.parametrize(
    "change",
    [
        {"host": ""},
        {"host": "a b"},
        {"host": "http://x"},
        {"port": 0},
        {"port": 65536},
        {"transfer_syntaxes": ["gzip"]},
        {"ae_title": "x" * 17},
        {"password": "no such field"},
    ],
)
def test_destinations_refused(change: dict) -> None:
    """And unknown fields."""
    given = {"ae_title": "ARCHIVE", "host": "pacs", "port": 104, **change}
    with pytest.raises(ValidationError):
        Destination(**given)


def test_the_libraries_write_no_values(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """Their logs and warnings can name a patient."""
    monkeypatch.setattr(netlog, "_done", False)
    for name in ("pynetdicom", "pydicom"):
        monkeypatch.setattr(logging.getLogger(name), "level", logging.NOTSET)
    monkeypatch.setattr(config.settings, "reading_validation_mode", config.WARN)
    monkeypatch.setattr(config.settings, "writing_validation_mode", config.WARN)
    body = b"".join(
        tag + kind + len(value).to_bytes(2, "little") + value
        for tag, kind, value in (
            (b"\x08\x00\x05\x00", b"CS", b"SECRET-CHARSET"),
            (b"\x08\x00\x20\x00", b"DA", b"SECRETDATE"),
            (b"\x10\x00\x10\x00", b"PN", b"SECRET\xff\xfeNAME" + b"x" * 80),
            (b"\x10\x00\x20\x00", b"UI", b"SECRET..1.2 "),
        )
    )
    with warnings.catch_warnings(record=True) as seen, caplog.at_level(logging.DEBUG):
        warnings.simplefilter("always")
        netlog.quiet()
        netlog.quiet()
        broken = dcmread(BytesIO(bytes(128) + b"DICM" + body), force=True)
        for element in broken:
            str(element.value)
        Dataset().PatientName = "SECRET" * 40
        warnings.warn_explicit("SECRET", UserWarning, "file", 2, module="pynetdicom.dsutils")
        warnings.warn_explicit("kept", UserWarning, "file", 3, module="other")
    assert [str(each.message) for each in seen] == ["kept"]
    assert "SECRET" not in caplog.text
    assert not logging.getLogger("pynetdicom.dsutils").isEnabledFor(logging.ERROR)


def test_a_damaged_element_inside_a_sequence_is_dropped_too() -> None:
    """The rest of the item stays."""
    item = Dataset()
    item.PatientID, item.IssuerOfPatientID = "TEST-2", "HOSPITAL"
    encoded = files.encode(instance(OtherPatientIDsSequence=Sequence([item])))
    read = dcmread(BytesIO(damaged(encoded, b"\x10\x00\x21\x00", b"LO")))
    assert files.drop_unreadable(read)
    [kept] = read.OtherPatientIDsSequence
    assert [element.keyword for element in kept] == ["PatientID"]
    assert not files.drop_unreadable(read)
