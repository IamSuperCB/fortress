"""The listener, tried with real associations over the loopback."""

import logging
import socket
import ssl
import threading
import time
from collections.abc import Callable, Iterator
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from pydicom import dcmread
from pydicom.dataset import Dataset
from pydicom.sequence import Sequence
from pydicom.uid import (
    DeflatedExplicitVRLittleEndian,
    ExplicitVRLittleEndian,
    ImplicitVRLittleEndian,
    RLELossless,
)
from pynetdicom import evt
from pynetdicom.acse import ACSE
from pynetdicom.dsutils import encode
from pynetdicom.presentation import build_context
from pynetdicom.sop_class import Verification

from dicom.datasets import SECONDARY_CAPTURE, instance, query, uids
from dicom.network import (
    Receiver,
    associate,
    damaged,
    finding,
    free_port,
    getting,
    moving,
    refusal,
    storing,
)
from dicom.test_tls import certificate
from iamsupercb import paths, profiles
from iamsupercb.dicom import receive, status
from iamsupercb.dicom.errors import DicomServerError, DicomStoreError
from iamsupercb.dicom.repo import files
from iamsupercb.dicom.repo.factory import LazyArchive, archive_dir
from iamsupercb.dicom.scp import ae_titles, server
from iamsupercb.dicom.scp.retrieval import names_what_to_retrieve
from iamsupercb.dicom.scp.server import ScpListener, start_scp
from iamsupercb.dicom.scp.settings import load_scp_settings
from iamsupercb.dicom.sop_classes import resolve_query_uid
from iamsupercb.dicom.tls import build_client_context
from iamsupercb.dicom.transcode import transcode


@pytest.fixture
def port(app_root: Path) -> int:
    """A free port, set as the listener's, with `CT1` allowed to call."""
    number = free_port()
    ae_titles.change_settings(port=number, timeout=5)
    ae_titles.add_callers("TESTAPP", [{"ae_title": "CT1"}])
    return number


@pytest.fixture
def listener(port: int) -> Iterator[ScpListener]:
    """A listener serving `TESTAPP` for the default profile."""
    started = start_scp(load_scp_settings())
    yield started
    started.stop()


@pytest.fixture
def receiver(listener: ScpListener) -> Iterator[Receiver]:
    """A move destination that `TESTAPP` lists."""
    started = Receiver()
    ae_titles.add_destination("TESTAPP", started.listed())
    listener.apply(load_scp_settings())
    yield started
    started.close()


def archive(profile: str = "default") -> LazyArchive:
    """A profile's archive."""
    return LazyArchive(archive_dir(profile))


def stored() -> list[str]:
    """What the default profile's archive holds."""
    return uids(archive().find(query()))


def two_studies() -> None:
    """Three instances of one patient, in two studies and two series of the first."""
    for sop, study, series in (
        ("1.1.1.1", "1.1", "1.1.1"),
        ("1.1.2.1", "1.1", "1.1.2"),
        ("1.2.1.1", "1.2", "1.2.1"),
    ):
        archive().store(instance(sop, study, series))


def test_echo(listener: ScpListener, port: int) -> None:
    """A caller that is allowed gets an answer."""
    association = associate(port)
    assert association.send_c_echo().Status == status.SUCCESS
    association.release()


@pytest.mark.parametrize(
    ("called", "calling", "reason"),
    [
        ("NOBODY", "CT1", "Called AE title not recognised"),
        ("testapp", "CT1", "Called AE title not recognised"),
        ("TESTAPP", "CT2", "Calling AE title not recognised"),
    ],
)
def test_refusals(
    listener: ScpListener,
    port: int,
    caplog: pytest.LogCaptureFixture,
    called: str,
    calling: str,
    reason: str,
) -> None:
    """The caller gets the standard code, and the log the reason."""
    assert refusal(associate(port, called=called, calling=calling)) == reason
    assert f"Association refused: '{calling}' -> '{called}' from 127.0.0.1: " in caplog.text


def test_an_ae_title_with_no_caller_refuses_everyone(listener: ScpListener, port: int) -> None:
    """Until a caller is listed, or any is allowed."""
    ae_titles.put_ae_title("EMPTY", {"profile": "default"})
    listener.apply(load_scp_settings())
    assert refusal(associate(port, called="EMPTY")) == "Calling AE title not recognised"
    ae_titles.open_to_any_caller("EMPTY")
    listener.apply(load_scp_settings())
    association = associate(port, called="EMPTY", calling="ANYONE")
    assert association.is_established
    association.release()


@pytest.mark.parametrize(("host", "allowed"), [("127.0.0.0/8", True), ("10.0.0.0/8", False)])
def test_a_caller_from_the_wrong_address(
    listener: ScpListener, port: int, host: str, allowed: bool
) -> None:
    """A caller can be tied to an address or subnet."""
    ae_titles.put_ae_title(
        "TESTAPP", {"profile": "default", "allowed_callers": [{"ae_title": "CT1", "host": host}]}
    )
    listener.apply(load_scp_settings())
    association = associate(port)
    assert association.is_established is allowed
    if allowed:
        association.release()


def test_a_profile_that_is_gone(
    listener: ScpListener, port: int, caplog: pytest.LogCaptureFixture
) -> None:
    """Its AE title says nothing to the caller beyond the refusal."""
    profiles.create_profile("work")
    ae_titles.put_ae_title("WORK", {"profile": "work", "allow_any_caller": True})
    listener.apply(load_scp_settings())
    (paths.profiles_root() / "work").rmdir()  # by hand: a command would refuse
    assert refusal(associate(port, called="WORK")) == "No reason given"
    assert "its profile work is gone" in caplog.text


def test_a_deleted_profile_stays_deleted(listener: ScpListener, port: int) -> None:
    """An association that was open when it went can't bring it back."""
    profiles.create_profile("work")
    ae_titles.put_ae_title("WORK", {"profile": "work", "allow_any_caller": True})
    listener.apply(load_scp_settings())
    contexts = [build_context(SECONDARY_CAPTURE, ExplicitVRLittleEndian)]
    association = associate(port, contexts, called="WORK")
    assert association.send_c_store(instance()).Status == status.SUCCESS
    ae_titles.remove_ae_title("WORK")
    listener.apply(load_scp_settings())
    profiles.delete_profile("work")
    assert association.send_c_store(instance("9.9")).Status == status.STORE_REJECTED
    association.release()
    assert profiles.profile_names() == ["default"]
    assert not (paths.profiles_root() / "work").exists()


def test_a_refusal_that_can_not_be_sent_still_refuses(
    listener: ScpListener, port: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The library would otherwise go on to accept."""

    def broken(*given: object) -> None:
        raise RuntimeError("cannot send")

    monkeypatch.setattr(ACSE, "send_reject", broken)
    assert not associate(port, calling="CT2").is_established


def test_a_failure_while_routing_refuses(
    listener: ScpListener,
    port: int,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Whatever goes wrong, nothing is accepted."""

    def broken(*given: object) -> None:
        raise RuntimeError("SECRET")

    monkeypatch.setattr(server, "route_for", broken)
    assert refusal(associate(port)) == "No reason given"
    assert "it could not be checked (RuntimeError)" in caplog.text
    assert "SECRET" not in caplog.text


def test_too_many_associations(
    listener: ScpListener, port: int, caplog: pytest.LogCaptureFixture
) -> None:
    """The limit is the settings'."""
    ae_titles.change_settings(maximum_associations=1)
    listener.apply(load_scp_settings())
    first = associate(port)
    assert first.is_established
    second = associate(port)
    assert refusal(second) == "Local limit exceeded"
    # Transient, from the presentation layer: the caller may try again.
    assert (second.acceptor.primitive.result, second.acceptor.primitive.result_source) == (2, 3)
    first.release()
    assert (
        "Association refused: 'CT1' -> 'TESTAPP' from 127.0.0.1: too many are open" in caplog.text
    )


def test_stored_as_it_arrived(
    listener: ScpListener, port: int, caplog: pytest.LogCaptureFixture
) -> None:
    """In its own syntax, byte for byte, and counted in the log."""
    caplog.set_level(logging.INFO, "iamsupercb")
    plain = instance("1.2.3.1.1")
    packed = instance("1.2.3.1.2")
    transcode(packed, RLELossless)
    assert storing(port, plain) == [status.SUCCESS]
    assert storing(port, packed) == [status.SUCCESS]
    found = {path.stem: path for path in archive_dir("default").rglob("*.dcm")}
    assert found["1.2.3.1.1"].read_bytes().endswith(encode(plain, False, True))
    assert dcmread(found["1.2.3.1.2"]).file_meta.TransferSyntaxUID == RLELossless
    assert "released: stored 1 instance(s), refused 0" in caplog.text
    assert (
        "Association accepted: 'CT1' -> 'TESTAPP' from 127.0.0.1 (profile default; "
        "presentation contexts: 1 accepted, 0 refused)" in caplog.text
    )
    for private in ("Test^Patient", "TEST-1", str(paths.app_root())):
        assert private not in caplog.text


def test_explicit_little_endian_is_preferred(listener: ScpListener, port: int) -> None:
    """Of the syntaxes a caller offers in one context."""
    offered = [RLELossless, ImplicitVRLittleEndian, ExplicitVRLittleEndian]
    association = associate(port, [build_context(SECONDARY_CAPTURE, offered)])
    assert association.accepted_contexts[0].transfer_syntax == [ExplicitVRLittleEndian]
    association.release()


def test_only_the_listed_syntaxes(
    listener: ScpListener, port: int, caplog: pytest.LogCaptureFixture
) -> None:
    """An AE title can narrow what it takes. Echo and queries are not narrowed."""
    ae_titles.put_ae_title(
        "TESTAPP",
        {
            "profile": "default",
            "allow_any_caller": True,
            "transfer_syntaxes": [str(RLELossless)],
        },
    )
    listener.apply(load_scp_settings())
    association = associate(port, [build_context(SECONDARY_CAPTURE, [ExplicitVRLittleEndian])])
    assert not association.is_established
    assert "has no presentation context" in caplog.text
    echo = associate(port)
    assert echo.send_c_echo().Status == status.SUCCESS
    echo.release()


@pytest.mark.parametrize("sop_class", [SECONDARY_CAPTURE, resolve_query_uid("study", "find")])
def test_a_deflated_syntax_is_not_accepted(
    listener: ScpListener, port: int, sop_class: str
) -> None:
    """What arrives in one is inflated without a limit: a little sent can be gigabytes here."""
    alone = associate(port, [build_context(sop_class, [DeflatedExplicitVRLittleEndian])])
    assert not alone.is_established

    offered = [DeflatedExplicitVRLittleEndian, ImplicitVRLittleEndian]
    both = associate(port, [build_context(sop_class, offered)])
    assert both.accepted_contexts[0].transfer_syntax == [ImplicitVRLittleEndian]
    both.release()


def test_listing_a_deflated_syntax_does_not_have_it_accepted(
    listener: ScpListener, port: int
) -> None:
    """Nor does it stop the listener echoing or answering queries."""
    ae_titles.put_ae_title(
        "TESTAPP",
        {
            "profile": "default",
            "allow_any_caller": True,
            "transfer_syntaxes": [str(DeflatedExplicitVRLittleEndian)],
        },
    )
    listener.apply(load_scp_settings())
    wanted = build_context(SECONDARY_CAPTURE, [DeflatedExplicitVRLittleEndian])
    assert not associate(port, [wanted]).is_established
    echo = associate(port)
    assert echo.send_c_echo().Status == status.SUCCESS
    echo.release()
    assert finding(port, query(QueryRetrieveLevel="STUDY", StudyInstanceUID=""))[0] == [0x0000]


def fake_store(dataset: Dataset, sop_class: str = SECONDARY_CAPTURE) -> Any:
    """What a handler sees of a C-STORE, for requests the library would not send."""
    return SimpleNamespace(
        dataset=dataset,
        file_meta=dataset.file_meta,
        context=SimpleNamespace(abstract_syntax=sop_class),
        encoded_dataset=lambda include_meta: encode(dataset, False, True),
    )


@pytest.mark.parametrize(
    ("change", "sop_class", "reason"),
    [
        ({}, "1.2.840.10008.5.1.4.1.1.2", "not the one that was negotiated"),
        ({"SOPInstanceUID": ""}, SECONDARY_CAPTURE, "no usable SOPInstanceUID"),
        ({"SOPInstanceUID": "../x"}, SECONDARY_CAPTURE, "no usable SOPInstanceUID"),
    ],
)
def test_an_instance_that_is_refused(
    app_root: Path,
    caplog: pytest.LogCaptureFixture,
    change: dict[str, str],
    sop_class: str,
    reason: str,
) -> None:
    """With the status of this package's own."""
    dataset = instance()
    for keyword, value in change.items():
        setattr(dataset, keyword, value)
    event = fake_store(dataset, sop_class)
    assert receive.keep(event, archive()) == status.STORE_REJECTED
    assert reason in caplog.text
    assert not archive_dir("default").exists()
    assert "../x" not in caplog.text


@pytest.mark.parametrize("error", [DicomStoreError("disk"), RuntimeError("SECRET")])
def test_an_archive_that_fails(
    listener: ScpListener,
    port: int,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    error: Exception,
) -> None:
    """The caller is told, and nothing of the data reaches the log."""

    def broken(*given: object) -> None:
        raise error

    monkeypatch.setattr(LazyArchive, "store", broken)
    with caplog.at_level(logging.DEBUG):
        assert storing(port, instance()) == [status.STORE_REJECTED]
    assert "instance 1.2.3.1.1 was not stored" in caplog.text
    assert "SECRET" not in caplog.text


def test_a_store_that_would_fill_the_disk(
    listener: ScpListener, port: int, caplog: pytest.LogCaptureFixture
) -> None:
    """Refused as out of resources, and nothing is written."""
    ae_titles.change_settings(min_free_mb=10**9)
    listener.apply(load_scp_settings())
    assert storing(port, instance()) == [status.OUT_OF_RESOURCES]
    assert "too little free disk space" in caplog.text
    assert not archive_dir("default").exists()


def test_each_ae_title_has_its_own_archive(listener: ScpListener, port: int) -> None:
    """The called title chooses the profile."""
    profiles.create_profile("work")
    ae_titles.put_ae_title("WORK", {"profile": "work", "allow_any_caller": True})
    listener.apply(load_scp_settings())
    association = associate(port, [build_context(SECONDARY_CAPTURE)], called="WORK")
    assert association.send_c_store(instance()).Status == status.SUCCESS
    association.release()
    assert uids(archive("work").find(query())) == ["1.2.3.1.1"]
    assert stored() == []


@pytest.mark.parametrize(
    ("level", "keys", "expected"),
    [
        ("STUDY", {"StudyInstanceUID": ""}, [("1.1",), ("1.2",)]),
        (
            "SERIES",
            {"SeriesInstanceUID": "", "StudyInstanceUID": "1.1"},
            [("1.1", "1.1.1"), ("1.1", "1.1.2")],
        ),
        (
            "IMAGE",
            {"SOPInstanceUID": "", "SeriesInstanceUID": "1.1.2"},
            [("1.1", "1.1.2", "1.1.2.1")],
        ),
    ],
)
def test_find_answers_once_for_each_thing_at_a_level(
    listener: ScpListener,
    port: int,
    level: str,
    keys: dict[str, str],
    expected: list[tuple[str, ...]],
) -> None:
    """With the keys from the study down."""
    two_studies()
    codes, matches = finding(port, query(QueryRetrieveLevel=level, **keys))
    assert codes == [status.PENDING] * len(expected) + [status.SUCCESS]
    names = ("StudyInstanceUID", "SeriesInstanceUID", "SOPInstanceUID")[: len(expected[0])]
    assert sorted(tuple(str(match[name].value) for name in names) for match in matches) == expected


def test_find_returns_what_was_asked_for(listener: ScpListener, port: int) -> None:
    """Absent attributes come back empty, and the answer says where to retrieve."""
    two_studies()
    codes, [match] = finding(
        port,
        query(
            QueryRetrieveLevel="PATIENT", PatientID="TEST-*", PatientName="", PatientBirthDate=""
        ),
        model="patient",
    )
    assert codes == [status.PENDING, status.SUCCESS]
    assert (match.PatientID, str(match.PatientName)) == ("TEST-1", "Test^Patient")
    assert match.PatientBirthDate == ""
    assert (match.QueryRetrieveLevel, match.RetrieveAETitle) == ("PATIENT", "TESTAPP")


def test_find_in_an_empty_archive(listener: ScpListener, port: int) -> None:
    """Nothing is found, and no archive is made."""
    assert finding(port, query(QueryRetrieveLevel="STUDY", StudyInstanceUID="")) == (
        [status.SUCCESS],
        [],
    )
    assert not archive_dir("default").exists()


@pytest.mark.parametrize("level", ["PATIENT", "FRAME", ""])
def test_find_with_a_level_the_model_lacks(listener: ScpListener, port: int, level: str) -> None:
    """The identifier does not fit."""
    codes, _ = finding(port, query(QueryRetrieveLevel=level, StudyInstanceUID=""))
    assert codes == [status.IDENTIFIER_MISMATCH]


def test_a_level_can_not_add_lines_to_the_log(
    listener: ScpListener, port: int, caplog: pytest.LogCaptureFixture
) -> None:
    """A caller can send anything as the level, so the refusal does not repeat it."""
    codes, _ = finding(port, query(QueryRetrieveLevel="X\nFORGED", StudyInstanceUID=""))
    assert codes == [status.IDENTIFIER_MISMATCH]
    assert "a C-FIND was refused: the study model has no such level" in caplog.text
    assert "FORGED" not in caplog.text


def test_find_when_a_stored_value_can_not_be_read(
    listener: ScpListener, port: int, caplog: pytest.LogCaptureFixture
) -> None:
    """That value comes back empty, and everything is still answered."""
    archive().store(instance("1.1.1.1", "1.1", "1.1.1"))
    encoded = files.encode(instance("1.2.1.1", "1.2", "1.2.1"))
    broken = damaged(encoded, b"\x10\x00\x10\x00", b"PN")
    archive().store(dcmread(BytesIO(broken)), broken)
    codes, matches = finding(
        port, query(QueryRetrieveLevel="STUDY", StudyInstanceUID="", PatientName="")
    )
    assert codes == [status.PENDING, status.PENDING, status.SUCCESS]
    assert sorted((match.StudyInstanceUID, str(match.PatientName)) for match in matches) == [
        ("1.1", "Test^Patient"),
        ("1.2", ""),
    ]
    assert "a C-FIND left out values of the archive that can't be read" in caplog.text


def test_find_with_a_name_that_is_not_text(listener: ScpListener, port: int) -> None:
    """The instance is stored, and it does not stop the queries that follow."""
    odd = instance("9.9.1", "9.9", "9.9.0")
    odd.SpecificCharacterSet = "utf-7"
    odd["PatientName"].value = b"+2AA-"
    assert storing(port, instance(), odd) == [status.SUCCESS, status.SUCCESS]
    asked = query(QueryRetrieveLevel="STUDY", StudyInstanceUID="", PatientName="")
    codes, matches = finding(port, asked)
    assert codes[-1] == status.SUCCESS
    assert sorted(str(match.StudyInstanceUID) for match in matches) == ["1.2.3", "9.9"]


def test_find_that_fails(
    listener: ScpListener,
    port: int,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Not answered as if nothing matched, and nothing of the query is logged."""

    def broken(*given: object) -> None:
        raise RuntimeError("SECRET")

    monkeypatch.setattr(LazyArchive, "find", broken)
    with caplog.at_level(logging.DEBUG):
        codes, _ = finding(port, query(QueryRetrieveLevel="STUDY", PatientName="SECRET^NAME"))
    assert codes == [status.UNABLE_TO_PROCESS]
    assert "a C-FIND failed (RuntimeError)" in caplog.text
    assert "SECRET" not in caplog.text


@pytest.mark.parametrize(
    ("level", "keys", "expected"),
    [
        ("STUDY", {"StudyInstanceUID": "1.1"}, ["1.1.1.1", "1.1.2.1"]),
        ("SERIES", {"SeriesInstanceUID": "1.1.2"}, ["1.1.2.1"]),
        ("IMAGE", {"SOPInstanceUID": ["1.1.1.1", "1.2.1.1"]}, ["1.1.1.1", "1.2.1.1"]),
        ("STUDY", {"StudyInstanceUID": "9.9"}, []),
    ],
)
def test_get(
    listener: ScpListener, port: int, level: str, keys: dict[str, Any], expected: list[str]
) -> None:
    """What is named comes back on the same association."""
    two_studies()
    final, arrived = getting(port, query(QueryRetrieveLevel=level, **keys))
    assert final.Status == status.SUCCESS
    assert final.NumberOfCompletedSuboperations == len(expected)
    assert uids(arrived) == expected


def test_get_converts_for_the_peer(listener: ScpListener, port: int) -> None:
    """A compressed instance goes uncompressed to a peer that takes only that."""
    packed = instance()
    transcode(packed, RLELossless)
    archive().store(packed)
    final, [arrived] = getting(
        port,
        query(QueryRetrieveLevel="STUDY", StudyInstanceUID="1.2.3"),
        [ExplicitVRLittleEndian],
    )
    assert final.Status == status.SUCCESS
    assert arrived.file_meta.TransferSyntaxUID == ExplicitVRLittleEndian
    assert arrived.PixelData == instance().PixelData


def test_get_counts_what_can_not_be_sent(
    listener: ScpListener, port: int, caplog: pytest.LogCaptureFixture
) -> None:
    """It is not reported as success."""
    two_studies()
    final, arrived = getting(
        port, query(QueryRetrieveLevel="STUDY", StudyInstanceUID="1.1"), storage=False
    )
    assert arrived == []
    assert final.Status != status.SUCCESS
    assert final.NumberOfFailedSuboperations == 2
    assert (
        "instance 1.1.1.1 can't be sent: the peer accepts no instance of this kind" in caplog.text
    )


NOT_EXACT = [
    {"QueryRetrieveLevel": "STUDY"},
    {"QueryRetrieveLevel": "STUDY", "StudyInstanceUID": ""},
    {"QueryRetrieveLevel": "STUDY", "StudyInstanceUID": "*"},
    {"QueryRetrieveLevel": "STUDY", "StudyInstanceUID": "1.?"},
    {"QueryRetrieveLevel": "STUDY", "StudyInstanceUID": ["", ""]},
    {"QueryRetrieveLevel": "STUDY", "StudyInstanceUID": ["1.1", ""]},
    {"QueryRetrieveLevel": "STUDY", "StudyInstanceUID": "1.1", "PatientName": "*"},
    {"QueryRetrieveLevel": "STUDY", "PatientID": "TEST-1"},
    {"QueryRetrieveLevel": "PATIENT", "PatientID": "TEST-1"},  # not in the study model
    {"StudyInstanceUID": "1.1"},
]


@pytest.mark.parametrize("asked", NOT_EXACT)
def test_what_is_not_exact_names_nothing(asked: dict[str, Any]) -> None:
    """A wildcard, an empty value or the wrong key would mean far more than was said."""
    assert not names_what_to_retrieve(query(**asked), "study")


def key_as_a_sequence() -> Dataset:
    """A study UID declared a sequence, which the matching passes over."""
    identifier = query(QueryRetrieveLevel="STUDY")
    identifier.add_new(0x0020000D, "SQ", Sequence([query(PatientID="x")]))
    return identifier


def test_a_key_that_would_match_everything_names_nothing(listener: ScpListener, port: int) -> None:
    """However it is dressed up, over the network too."""
    assert not names_what_to_retrieve(key_as_a_sequence(), "study")
    two_studies()
    final, arrived = getting(port, key_as_a_sequence())
    assert (final.Status, arrived) == (status.IDENTIFIER_MISMATCH, [])


def test_get_needs_an_exact_identifier(listener: ScpListener, port: int) -> None:
    """Or nothing is sent."""
    two_studies()
    final, arrived = getting(port, query(QueryRetrieveLevel="STUDY", StudyInstanceUID="*"))
    assert (final.Status, arrived) == (status.IDENTIFIER_MISMATCH, [])


def test_move(listener: ScpListener, port: int, receiver: Receiver) -> None:
    """To a listed destination, calling as the AE title that was called."""
    two_studies()
    final = moving(port, query(QueryRetrieveLevel="STUDY", StudyInstanceUID="1.1"), "DEST")
    assert final.Status == status.SUCCESS
    assert final.NumberOfCompletedSuboperations == 2
    assert uids(receiver.arrived) == ["1.1.1.1", "1.1.2.1"]
    assert set(receiver.callers) == {"TESTAPP"}


def test_move_of_nothing(listener: ScpListener, port: int, receiver: Receiver) -> None:
    """Succeeds without calling anyone."""
    final = moving(port, query(QueryRetrieveLevel="STUDY", StudyInstanceUID="9.9"), "DEST")
    assert (final.Status, receiver.callers) == (status.SUCCESS, [])


def test_move_only_to_listed_destinations(
    listener: ScpListener, port: int, receiver: Receiver, caplog: pytest.LogCaptureFixture
) -> None:
    """Any other is unknown."""
    two_studies()
    final = moving(port, query(QueryRetrieveLevel="STUDY", StudyInstanceUID="1.1"), "OTHER")
    assert final.Status == status.DESTINATION_UNKNOWN
    assert "a C-MOVE to 'OTHER' was refused: it is not a listed destination" in caplog.text
    assert receiver.arrived == []


def test_move_needs_an_exact_identifier(
    listener: ScpListener, port: int, receiver: Receiver, caplog: pytest.LogCaptureFixture
) -> None:
    """And the destination is not called."""
    two_studies()
    final = moving(port, query(QueryRetrieveLevel="STUDY", StudyInstanceUID="*"), "DEST")
    assert final.Status == 0xC514  # unable to process
    assert "a C-MOVE was refused: it does not name what it wants exactly" in caplog.text
    assert receiver.callers == []


def test_move_to_a_destination_that_is_down(
    listener: ScpListener, port: int, receiver: Receiver
) -> None:
    """A failure, not a move of nothing."""
    two_studies()
    receiver.close()
    final = moving(port, query(QueryRetrieveLevel="STUDY", StudyInstanceUID="1.1"), "DEST")
    assert final.Status == status.DESTINATION_UNKNOWN


def test_move_in_the_destinations_syntax(listener: ScpListener, port: int) -> None:
    """A destination can ask for one."""
    packed = Receiver([RLELossless])
    ae_titles.add_destination("TESTAPP", packed.listed(transfer_syntaxes=[str(RLELossless)]))
    listener.apply(load_scp_settings())
    archive().store(instance())
    final = moving(port, query(QueryRetrieveLevel="STUDY", StudyInstanceUID="1.2.3"), "DEST")
    packed.close()
    assert final.Status == status.SUCCESS
    assert [each.file_meta.TransferSyntaxUID for each in packed.arrived] == [RLELossless]


def test_a_port_in_use(port: int) -> None:
    """Said in one line."""
    with socket.socket() as taken:
        taken.bind(("127.0.0.1", port))
        taken.listen()
        with pytest.raises(DicomServerError, match=f"can't listen on 127.0.0.1:{port}: "):
            start_scp(load_scp_settings())


def test_an_exposed_listener_without_tls_warns(port: int, caplog: pytest.LogCaptureFixture) -> None:
    """Other machines could read what travels."""
    ae_titles.change_settings(host="0.0.0.0")
    started = start_scp(load_scp_settings())
    started.stop()
    assert "the DICOM SCP can be reached by other machines and TLS is off" in caplog.text


def test_stopping_ends_open_associations(listener: ScpListener, port: int) -> None:
    """Including a connection that has asked for nothing."""
    association = associate(port)
    idle = socket.create_connection(("127.0.0.1", port))
    time.sleep(0.2)
    listener.stop()
    deadline = time.monotonic() + 5
    while association.is_established and time.monotonic() < deadline:
        time.sleep(0.05)
    assert not association.is_established
    idle.close()


def test_stopping_ends_a_caller_yet_to_shake_hands(
    secured: ScpListener, port: int, certificates: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """It could otherwise do so, and store, after the listener is disabled."""
    with silent(port) as connection:
        assert soon(lambda: bool(secured._waiting._open))
        secured.stop()
        with pytest.raises(OSError):
            client_context(certificates).wrap_socket(connection, server_hostname="127.0.0.1")
    assert "handshake" not in caplog.text


@pytest.fixture(scope="module")
def certificates(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """An authority with a server and a client certificate."""
    folder = tmp_path_factory.mktemp("scp-tls")
    authority = certificate(folder, "ca")
    certificate(folder, "server", authority)
    certificate(folder, "client", authority)
    return folder


@pytest.fixture
def secured(port: int, certificates: Path) -> Iterator[ScpListener]:
    """A listener that requires a client certificate."""
    ae_titles.change_settings(
        tls_certfile=str(certificates / "server.pem"),
        tls_keyfile=str(certificates / "server.key"),
        tls_cafile=str(certificates / "ca.pem"),
    )
    started = start_scp(load_scp_settings())
    yield started
    started.stop()


def client_context(folder: Path, certified: bool = True) -> ssl.SSLContext:
    """A caller's context, with or without its certificate."""
    pair = ("client.pem", "client.key") if certified else ()
    return build_client_context(str(folder / "ca.pem"), *[str(folder / name) for name in pair])


def test_tls(
    secured: ScpListener,
    port: int,
    certificates: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Only a caller with a certificate of the authority gets in."""
    trusted = associate(port, tls_args=(client_context(certificates), "127.0.0.1"))
    assert trusted.send_c_echo().Status == status.SUCCESS
    trusted.release()
    for options in ({}, {"tls_args": (client_context(certificates, False), "127.0.0.1")}):
        assert not associate(port, **options).is_established
    assert str(certificates) not in caplog.text


def test_a_silent_connection_does_not_keep_others_out(
    secured: ScpListener, port: int, certificates: Path
) -> None:
    """One that never shakes hands."""
    with socket.create_connection(("127.0.0.1", port)):
        time.sleep(0.2)
        found: list[bool] = []

        def call() -> None:
            association = associate(port, tls_args=(client_context(certificates), "127.0.0.1"))
            found.append(association.is_established)
            if association.is_established:
                association.release()

        caller = threading.Thread(target=call)
        caller.start()
        caller.join(timeout=3)
        assert found == [True]


def test_move_to_a_tls_destination(listener: ScpListener, port: int, certificates: Path) -> None:
    """Over TLS, checked against the listener's authority."""
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(certificates / "server.pem", certificates / "server.key")
    secure = Receiver(ssl_context=context)
    plain = Receiver()
    ae_titles.change_settings(
        tls_certfile=str(certificates / "server.pem"),
        tls_keyfile=str(certificates / "server.key"),
        tls_cafile=str(certificates / "ca.pem"),
        tls_require_client_cert=False,
    )
    archive().store(instance())
    wanted = query(QueryRetrieveLevel="STUDY", StudyInstanceUID="1.2.3")
    # The listener started without TLS; what it dials follows the settings it has.
    ae_titles.add_destination("TESTAPP", secure.listed(tls=True))
    listener.apply(load_scp_settings())
    assert moving(port, wanted, "DEST").Status == status.SUCCESS
    assert uids(secure.arrived) == ["1.2.3.1.1"]
    # A destination marked TLS is never called in the clear.
    ae_titles.remove_destinations("TESTAPP", ["DEST"])
    ae_titles.add_destination("TESTAPP", plain.listed(tls=True))
    listener.apply(load_scp_settings())
    assert moving(port, wanted, "DEST").Status == status.DESTINATION_UNKNOWN
    assert plain.arrived == []
    secure.close()
    plain.close()


def test_verification_is_all_that_is_offered_unrouted(listener: ScpListener, port: int) -> None:
    """The server's own contexts allow nothing to be stored."""
    assert [str(cx.abstract_syntax) for cx in listener._server.contexts] == [str(Verification)]


def silent(port: int, source: str = "127.0.0.1") -> socket.socket:
    """A connection that has sent nothing, from an address of this machine."""
    return socket.create_connection(("127.0.0.1", port), timeout=5, source_address=(source, 0))


def closed(connection: socket.socket, within: float = 3) -> bool:
    """Whether the listener closes a connection in so many seconds."""
    connection.settimeout(within)
    try:
        while connection.recv(4096):
            pass
    except TimeoutError:
        return False
    except ConnectionError:
        return True
    return True


def soon(found: Callable[[], bool], within: float = 3) -> bool:
    """Whether something becomes true."""
    deadline = time.monotonic() + within
    while not found():
        if time.monotonic() > deadline:
            return False
        time.sleep(0.02)
    return True


def room(
    monkeypatch: pytest.MonkeyPatch, listener: ScpListener, from_one: int, in_all: int
) -> None:
    """Leave room for so few connections that have not been taken."""
    monkeypatch.setattr(server, "MAX_WAITING_PER_ADDRESS", from_one, raising=False)
    monkeypatch.setattr(server, "MAX_WAITING", in_all, raising=False)
    ae_titles.change_settings(maximum_associations=1)
    listener.apply(load_scp_settings())


def test_silent_connections_do_not_keep_a_caller_out(port: int) -> None:
    """Hundreds that ask for nothing."""
    ae_titles.change_settings(timeout=30)
    started = start_scp(load_scp_settings())
    others: list[socket.socket] = []
    try:
        began = time.monotonic()
        others = [silent(port) for _ in range(300)]
        opened_in = time.monotonic() - began
        association = associate(port)
        assert association.is_established
        assert association.send_c_echo().Status == status.SUCCESS
        association.release()
        # Only so many are waited for, each on threads of its own.
        assert soon(lambda: len(started._associations()) <= server.MAX_WAITING_PER_ADDRESS)
        # With a short backlog, callers are dropped and try again a second or more later.
        assert opened_in < 10
    finally:
        for other in others:
            other.close()
        started.stop()


def test_only_callers_that_asked_count_towards_the_limit(listener: ScpListener, port: int) -> None:
    """Silent connections take none of the places."""
    ae_titles.change_settings(maximum_associations=1)
    listener.apply(load_scp_settings())
    others = [silent(port) for _ in range(3)]
    association = associate(port)
    assert association.is_established
    association.release()
    for other in others:
        other.close()


def test_callers_arriving_together_are_taken_up_to_the_limit(
    listener: ScpListener, port: int
) -> None:
    """Neither more than the limit, nor fewer."""
    ae_titles.change_settings(maximum_associations=3)
    listener.apply(load_scp_settings())
    together = threading.Barrier(8)
    found: list[Any] = []

    def call() -> None:
        together.wait(5)
        found.append(associate(port))

    callers = [threading.Thread(target=call) for _ in range(8)]
    for caller in callers:
        caller.start()
    for caller in callers:
        caller.join(timeout=10)
    taken = [association for association in found if association.is_established]
    for association in taken:
        association.release()
    assert (len(found), len(taken)) == (8, 3)


def test_the_one_waiting_longest_makes_room(
    listener: ScpListener,
    port: int,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """From the same address first, and otherwise from any."""
    room(monkeypatch, listener, from_one=2, in_all=3)
    first, second, elsewhere = silent(port), silent(port), silent(port, "127.0.0.2")
    third = silent(port)
    assert closed(first)
    assert not closed(second, 0.3)
    assert not closed(elsewhere, 0.3)
    another = silent(port, "127.0.0.3")
    assert closed(second)
    for kept in (elsewhere, third, another):
        assert not closed(kept, 0.3)
        kept.close()
    assert "connections that ask for nothing are being closed to make room" in caplog.text


def test_a_refused_caller_that_is_still_being_read_gives_up_its_place(
    listener: ScpListener,
    port: int,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A byte sent while it is being decided, and the library reads on instead of hanging up."""
    ae_titles.change_settings(timeout=30)
    listener.close()
    listener.start()
    room(monkeypatch, listener, from_one=2, in_all=3)
    sent: list[bytes] = []
    keep = (evt.EVT_DATA_SENT, lambda event: sent.append(event.data))
    refusal(associate(port, called="NOBODY", evt_handlers=[keep]))
    route = server.route_for

    def slowly(*args: Any) -> Any:
        time.sleep(0.5)
        return route(*args)

    monkeypatch.setattr(server, "route_for", slowly)
    caplog.clear()
    with silent(port) as stays:
        stays.sendall(sent[0])  # the same request
        time.sleep(0.2)
        stays.sendall(b"\x01")
        assert soon(lambda: "-> 'NOBODY'" in caplog.text)
        assert not closed(stays, 0.3)
        others = [silent(port), silent(port)]
        assert closed(stays)
        assert soon(lambda: len(listener._associations()) == len(others))
        for other in others:
            other.close()


def restart(listener: ScpListener, **changes: Any) -> None:
    """Take new settings, and open the port again, so that its timeouts follow them."""
    ae_titles.change_settings(**changes)
    listener.apply(load_scp_settings())
    listener.close()
    listener.start()


def test_a_caller_refused_for_the_limit_does_not_hold_up_later_ones(
    listener: ScpListener,
    port: int,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """One byte after its request, which the library reads on for while the refusal waits."""
    restart(listener, timeout=30, maximum_associations=1)
    sent: list[bytes] = []
    keep = (evt.EVT_DATA_SENT, lambda event: sent.append(event.data))
    held = associate(port, evt_handlers=[keep])
    assert held.is_established
    route = server.route_for

    def slowly(*args: Any) -> Any:
        time.sleep(0.5)
        return route(*args)

    monkeypatch.setattr(server, "route_for", slowly)
    with silent(port) as stays:
        stays.sendall(sent[0])  # the same request
        time.sleep(0.2)
        stays.sendall(b"\x01")
        assert soon(lambda: "too many are open" in caplog.text)
        monkeypatch.setattr(server, "route_for", route)
        held.release()
        later = associate(port)
        assert later.is_established
        later.release()


def stopped_halfway(port: int, context: ssl.SSLContext | None = None) -> socket.socket:
    """A caller that was accepted, sent the first byte of a message, and nothing more."""
    sent: list[bytes] = []
    keep = (evt.EVT_DATA_SENT, lambda event: sent.append(event.data))
    options = {"tls_args": (context, "127.0.0.1")} if context else {}
    associate(port, evt_handlers=[keep], **options).release()
    connection = silent(port)
    if context:
        connection = context.wrap_socket(connection, server_hostname="127.0.0.1")
    connection.sendall(sent[0])
    assert connection.recv(1) == b"\x02"  # accepted
    connection.sendall(b"\x04")
    return connection


@pytest.mark.parametrize("secure", [False, True], ids=["plain", "tls"])
def test_a_caller_that_stops_halfway_through_a_message_loses_its_place(
    request: pytest.FixtureRequest, port: int, certificates: Path, secure: bool
) -> None:
    """As one that loses power or its network does."""
    listener = request.getfixturevalue("secured" if secure else "listener")
    context = client_context(certificates) if secure else None
    options = {"tls_args": (context, "127.0.0.1")} if context else {}
    restart(listener, timeout=1, maximum_associations=1)
    with stopped_halfway(port, context):
        found: list[Any] = []

        def given_a_place() -> bool:
            found.append(associate(port, **options))
            return found[-1].is_established

        assert soon(given_a_place, within=8)
        found[-1].release()


def test_stopping_does_not_wait_for_a_caller_halfway_through_a_message(
    listener: ScpListener, port: int
) -> None:
    """The library's abort would, until the message timed out."""
    restart(listener, timeout=60)
    with stopped_halfway(port):
        time.sleep(0.3)
        stopping = threading.Thread(target=listener.stop, daemon=True)
        stopping.start()
        stopping.join(timeout=server.ABORT_GRACE + 5)
        assert not stopping.is_alive()


def test_half_a_request_is_not_waited_for_beyond_the_timeout(
    listener: ScpListener, port: int
) -> None:
    """The first byte of one, and nothing more."""
    restart(listener, timeout=1)
    with silent(port) as connection:
        connection.sendall(b"\x01")
        assert closed(connection, 6)


def test_a_connection_that_hangs_up_is_not_waited_for(
    listener: ScpListener, port: int, caplog: pytest.LogCaptureFixture
) -> None:
    """As a check of the port does."""
    silent(port).close()
    time.sleep(0.2)
    assert soon(lambda: not listener._associations(), 2)
    assert [record for record in caplog.records if record.levelno >= logging.WARNING] == []


def test_a_port_check_is_not_a_failed_handshake(
    secured: ScpListener, port: int, caplog: pytest.LogCaptureFixture
) -> None:
    """Nothing was tried. What is tried and fails is still said."""
    silent(port).close()
    time.sleep(0.5)
    assert "handshake" not in caplog.text
    with silent(port) as wrong:
        wrong.sendall(b"not a handshake\r\n")
        assert soon(lambda: "TLS handshake with 127.0.0.1 failed" in caplog.text)


def test_making_room_is_not_a_failed_handshake(
    secured: ScpListener,
    port: int,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """The listener closed it, so the caller did nothing wrong."""
    room(monkeypatch, secured, from_one=1, in_all=2)
    first = silent(port)
    second = silent(port)
    assert closed(first)
    time.sleep(0.3)
    assert "handshake" not in caplog.text
    second.close()
