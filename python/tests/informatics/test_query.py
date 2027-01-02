"""Searching an archive and retrieving from it, against stand-ins on the loopback."""

import contextlib
import logging
import time
import weakref
from collections.abc import Iterator
from typing import Any

import pytest
from dicom.datasets import query
from dicom.network import free_port
from pydicom.dataset import Dataset
from pynetdicom import AE, evt
from pynetdicom.sop_class import StudyRootQueryRetrieveInformationModelFind

from iamsupercb import paths, profiles
from iamsupercb.dicom.errors import DicomConflictError, DicomError, InvalidQueryError
from iamsupercb.dicom.scp import ae_titles
from iamsupercb.dicom.scp.server import start_scp
from iamsupercb.dicom.scp.settings import load_scp_settings
from iamsupercb.dicom.scu import find, move
from iamsupercb.dicom.scu.association import Outcome
from iamsupercb.informatics import query as archive_query
from iamsupercb.informatics.query import move_destination, retrieve, search, search_query
from iamsupercb.informatics.settings import InformaticsSettings
from informatics import standin


@pytest.fixture(autouse=True)
def solitude() -> Iterator[None]:
    """`solitude`, with its log level put back afterwards."""
    library = logging.getLogger("iamsupercb")
    before = library.level
    paths.use_app("solitude")
    yield
    library.setLevel(before)


@pytest.fixture
def port() -> int:
    """The port of a stand-in that is set up and not yet listening."""
    number = free_port()
    standin.configure(number)
    return number


@pytest.fixture
def archive(port: int) -> Iterator[InformaticsSettings]:
    """The settings, with the stand-in listening."""
    listener = start_scp(load_scp_settings())
    yield InformaticsSettings.load()
    listener.stop()


@contextlib.contextmanager
def answering(*matches: Dataset, final: int = 0, wait: float = 0) -> Iterator[tuple[int, list]]:
    """A system that answers a search with what it is given: its port, and what it was asked."""
    asked: list[Dataset] = []

    def answer(event: Any) -> Iterator[tuple[int, Dataset | None]]:
        asked.append(event.identifier)
        time.sleep(wait)
        for match in matches:
            yield 0xFF00, match
        if final:
            yield final, None

    port = free_port()
    entity = AE(ae_title="ARCHIVE")
    entity.add_supported_context(StudyRootQueryRetrieveInformationModelFind)
    handlers = [(evt.EVT_C_FIND, answer)]
    server = entity.start_server(("127.0.0.1", port), block=False, evt_handlers=handlers)
    try:
        yield port, asked
    finally:
        server.shutdown()


def settings(port: int, **more: Any) -> InformaticsSettings:
    """Settings that call a stand-in."""
    return InformaticsSettings(host="127.0.0.1", port=port, timeout=5, **more)


def match(uid: str, **more: str) -> Dataset:
    """One answer of a search."""
    return query(QueryRetrieveLevel="STUDY", StudyInstanceUID=uid, **more)


# -- searching


def test_a_search_finds_a_study_and_says_what_it_is(archive: InformaticsSettings) -> None:
    found = search(archive, patient_id="ZZMRN-1")
    assert (found.more, found.unreadable) == (False, False)
    [study] = found.studies
    assert study == archive_query.Study(
        study_uid=standin.CT,
        patient_id="ZZMRN-1",
        issuer_of_patient_id="",
        patient_name="Zzpatient^Jane",
        accession_number="ZZACC-1",
        study_date="20260102",
        study_time="090000",
        description="Made-up chest",
        modalities=["CT"],
        instances=None,  # the stand-in does not count them
    )


@pytest.mark.parametrize(
    ("wanted", "uids"),
    [
        ({"patient_name": "Zzpatient*"}, [standin.MR, standin.CT]),
        ({"accession_number": "ZZACC-2"}, [standin.MR]),
        ({"study_date": "20260102"}, [standin.CT]),
        ({"modality": "mr"}, [standin.MR]),
        ({"patient_id": "ZZMRN-1", "modality": "MR"}, []),
        ({"patient_id": "nobody"}, []),
    ],
)
def test_each_thing_searched_by_narrows_newest_first(
    archive: InformaticsSettings, wanted: dict[str, str], uids: list[str]
) -> None:
    assert [study.study_uid for study in search(archive, **wanted).studies] == uids


def test_what_the_archive_is_asked(port: int) -> None:
    with answering() as (number, asked):
        given = settings(number, issuer_of_patient_id="SITE-A")
        search(given, study_date="20260101-20260131", modality="ct", patient_name="Doe*")
    [sent] = asked
    assert (sent.QueryRetrieveLevel, sent.StudyDate) == ("STUDY", "20260101-20260131")
    assert (sent.ModalitiesInStudy, sent.PatientName) == ("CT", "Doe*")
    assert sent.IssuerOfPatientID == "SITE-A"
    wanted_back = ["StudyInstanceUID", "PatientID", "AccessionNumber", "StudyDescription"]
    wanted_back += ["StudyTime", "NumberOfStudyRelatedInstances"]
    assert [sent.get(keyword) for keyword in wanted_back] == ["", "", "", "", "", None]
    assert "NumberOfStudyRelatedInstances" in sent


@pytest.mark.parametrize("date", ["20260101-", "-20260131", "20260101-20260101"])
def test_a_range_of_dates_may_be_open_at_one_end(date: str) -> None:
    assert search_query(InformaticsSettings(), study_date=date).StudyDate == date


@pytest.mark.parametrize(
    ("wanted", "message"),
    [
        ({}, "at least one of"),
        ({"patient_id": "  ", "patient_name": "**", "modality": "*"}, "at least one of"),
        ({"patient_name": "Müller^Zz"}, "plain ASCII only"),
        ({"patient_id": "ZZ\nMRN"}, "plain ASCII only"),
        ({"patient_id": "ZZ-1\\ZZ-2"}, "can't hold a backslash"),
        ({"accession_number": "Z" * 17}, "at most 16 characters"),
        ({"study_date": "2026-01-01"}, "YYYYMMDD"),
        ({"study_date": "20260230"}, "YYYYMMDD"),
        ({"study_date": "-"}, "needs a first or a last day"),
        ({"study_date": "20260201-20260101"}, "after the last one"),
        ({"study_date": "20260101-20260102-20260103"}, "YYYYMMDD"),
    ],
)
def test_what_can_not_be_searched_for_is_refused_without_repeating_it(
    wanted: dict[str, str], message: str
) -> None:
    with pytest.raises(InvalidQueryError, match=message) as refused:
        # A port nothing listens on: refused before anything is dialled.
        search(settings(free_port()), **wanted)
    for value in wanted.values():
        if len(value.strip("*- ")) > 2:
            assert value not in str(refused.value)


def test_no_more_than_the_most_are_answered(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(archive_query, "MOST_STUDIES", 2)
    days = ("20260101", "20260103", "20260102")
    matches = [match(f"3.{number}", StudyDate=day) for number, day in enumerate(days)]
    with answering(*matches) as (number, _):
        found = search(settings(number), patient_id="ZZ")
    assert found.more
    assert [study.study_date for study in found.studies] == ["20260103", "20260102"]


def test_only_as_many_as_are_answered_are_held_while_they_come(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An archive may answer with far more than it should."""
    monkeypatch.setattr(archive_query, "MOST_STUDIES", 3)
    sent: list[weakref.ref] = []
    held: list[int] = []

    class Answering:
        def send_c_find(self, identifier: Dataset, sop_class: str):
            for number in range(50):
                found = match(f"3.{number}", StudyDate=f"202601{number % 28 + 1:02}")
                sent.append(weakref.ref(found))
                yield query(Status=0xFF00), found
                del found
                held.append(sum(each() is not None for each in sent))
            yield query(Status=0x0000), None

    @contextlib.contextmanager
    def association(*args: object) -> Iterator[Answering]:
        yield Answering()

    monkeypatch.setattr(find, "open_association", association)
    found = search(settings(free_port()), patient_id="ZZ")
    assert found.more and [study.study_uid for study in found.studies] == ["3.27", "3.26", "3.25"]
    assert len(sent) == 50 and max(held) <= 2


def test_one_that_can_not_be_named_takes_no_place(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(archive_query, "MOST_STUDIES", 1)
    matches = [match("", StudyDate="20260301"), match("3.1", StudyDate="20260101")]
    matches.append(match("3.2", StudyDate="20260201"))
    with answering(*matches) as (number, _):
        found = search(settings(number), patient_id="ZZ")
    assert [study.study_uid for study in found.studies] == ["3.2"]
    assert found.more and found.unreadable


def test_a_study_that_can_not_be_named_is_left_out(port: int) -> None:
    with answering(match("3.1"), match("")) as (number, _):
        found = search(settings(number), patient_id="ZZ")
    assert [study.study_uid for study in found.studies] == ["3.1"]
    assert found.unreadable


def test_the_counts_and_modalities_of_an_answer(port: int) -> None:
    answer = match("3.1", NumberOfStudyRelatedInstances="12", IssuerOfPatientID="SITE-A")
    answer.ModalitiesInStudy = ["CT", "SR"]
    with answering(answer) as (number, _):
        [study] = search(settings(number), patient_id="ZZ").studies
    assert (study.instances, study.modalities) == (12, ["CT", "SR"])
    assert study.issuer_of_patient_id == "SITE-A"


@pytest.mark.parametrize(
    ("final", "message"),
    [(0xA700, "0xA700: it is out of resources"), (0xC001, "0xC001: it could not do it")],
)
def test_a_search_that_fails_is_not_nothing_found(final: int, message: str) -> None:
    with answering(match("3.1"), final=final) as (number, _), pytest.raises(DicomError) as failed:
        search(settings(number), patient_id="ZZMRN")
    assert message in str(failed.value)
    assert "ZZMRN" not in str(failed.value)


def test_a_search_that_is_not_answered_in_time() -> None:
    with answering(wait=2) as (number, _), pytest.raises(DicomError, match="1 seconds of"):
        search(settings(number).model_copy(update={"timeout": 1}), patient_id="ZZ")


def test_a_system_that_is_not_there() -> None:
    with pytest.raises(DicomError, match="no association with ARCHIVE"):
        search(settings(free_port()), patient_id="ZZ")


# -- where a retrieved study goes


def test_the_only_ae_title_of_the_profile_is_where(port: int) -> None:
    assert move_destination(InformaticsSettings()) == "SOLITUDE"


def test_of_several_one_is_named(port: int) -> None:
    ae_titles.put_ae_title("SECOND", {"profile": "default", "allow_any_caller": True})
    with pytest.raises(DicomConflictError, match=r"several AE titles .* \(SECOND, SOLITUDE\)"):
        move_destination(InformaticsSettings())
    assert move_destination(InformaticsSettings(move_destination="SECOND")) == "SECOND"


def test_each_profile_has_its_own_destination(port: int) -> None:
    assert move_destination(InformaticsSettings(), standin.PACS) == "ARCHIVE"
    with pytest.raises(DicomConflictError, match="not an AE title .* serves the profile default"):
        move_destination(InformaticsSettings(move_destination="ARCHIVE"))


def test_a_profile_no_ae_title_serves(port: int) -> None:
    profiles.create_profile("work")
    with pytest.raises(DicomConflictError, match="no AE title of this server serves .* work"):
        move_destination(InformaticsSettings(), "work")


def test_an_ae_title_that_lets_nobody_call_is_no_destination(port: int) -> None:
    ae_titles.remove_callers("SOLITUDE", [{"ae_title": "ARCHIVE"}])
    with pytest.raises(DicomConflictError, match="lets nobody call it"):
        move_destination(InformaticsSettings())


# -- retrieving


def test_a_retrieved_study_arrives_in_the_profiles_archive(archive: InformaticsSettings) -> None:
    assert standin.received() == []
    done = retrieve(archive, standin.CT)
    assert done == archive_query.Retrieved("SOLITUDE", sent=2, failed=0, warning=0, problem="")
    assert standin.received() == ["2.1.1.1", "2.1.1.2"]


def test_a_study_the_archive_does_not_have(archive: InformaticsSettings) -> None:
    done = retrieve(archive, "9.9")
    assert (done.sent, done.failed) == (0, 0)
    assert done.problem == "The archive sent nothing: it may not have this study."


def test_a_destination_the_archive_does_not_know(port: int) -> None:
    ae_titles.remove_destinations("ARCHIVE", ["SOLITUDE"])
    listener = start_scp(load_scp_settings())
    try:
        with pytest.raises(DicomError, match="0xA801: it does not know the move destination"):
            retrieve(InformaticsSettings.load(), standin.CT)
    finally:
        listener.stop()
    assert standin.received() == []


def test_an_archive_not_allowed_to_send_here(port: int) -> None:
    ae_titles.remove_callers("SOLITUDE", [{"ae_title": "ARCHIVE"}])
    ae_titles.add_callers("SOLITUDE", [{"ae_title": "SOMEONE_ELSE"}])
    listener = start_scp(load_scp_settings())
    try:
        with pytest.raises(DicomError, match="or could not connect to it"):
            retrieve(InformaticsSettings.load(), standin.CT)
    finally:
        listener.stop()
    assert standin.received() == []


@pytest.mark.parametrize("uid", ["", "1.*", "2.1\\2.2", "not-a-uid", "../2.1"])
def test_only_a_study_uid_names_what_to_retrieve(uid: str) -> None:
    with pytest.raises(InvalidQueryError, match="Study Instance UID"):
        retrieve(settings(free_port()), uid)


@pytest.mark.parametrize(
    ("outcome", "problem"),
    [
        (Outcome(0xB000, completed=1, failed=2), "could not send all of it"),
        (Outcome(0xA702, failed=3), "could not send all of it"),
        (Outcome(0xB000, completed=2, warning=1), "0xB000: it reports warnings"),
        (Outcome(0xA700, completed=1), "0xA700: it is out of resources"),
        (Outcome(None, completed=1), "gave no final answer"),
    ],
)
def test_a_retrieval_that_partly_works_is_told_with_its_counts(
    port: int, monkeypatch: pytest.MonkeyPatch, outcome: Outcome, problem: str
) -> None:
    monkeypatch.setattr(move, "c_move", lambda *given: outcome)
    done = retrieve(InformaticsSettings.load(), standin.CT)
    assert (done.sent, done.failed, done.warning) == (
        outcome.completed,
        outcome.failed,
        outcome.warning,
    )
    assert problem in done.problem


def test_nothing_is_dialled_without_a_destination(port: int) -> None:
    ae_titles.remove_callers("SOLITUDE", [{"ae_title": "ARCHIVE"}])
    # Nothing listens: a call would fail differently.
    with pytest.raises(DicomConflictError):
        retrieve(InformaticsSettings.load(), standin.CT)
