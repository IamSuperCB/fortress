"""Searching Sectra and retrieving from it over the web, with the server's own listener standing
in for Sectra."""

import logging
from collections.abc import Iterator

import pytest
from dicom.network import free_port
from fastapi.testclient import TestClient
from vendors import standin

from api.sectra import KEY_HOLDER, SECTRA
from api.webapp import make_app, signed_in
from iamsupercb import config
from iamsupercb.dicom.scp import ae_titles

SEARCH = f"{SECTRA}/studies/search"
RETRIEVE = f"{SECTRA}/studies/retrieve"
#: What must never reach the log.
IDENTIFIERS = ("ZZMRN", "Zzpatient", "ZZACC")


@pytest.fixture(autouse=True)
def log_level() -> Iterator[None]:
    """Put the library's level back."""
    library = logging.getLogger("iamsupercb")
    before = library.level
    yield
    library.setLevel(before)


def set_up(app: str = "solitude") -> TestClient:
    """A signed-in browser of an app with Sectra on and the stand-in configured. Its server, and
    so the listener, runs only inside `with`."""
    web = make_app(app)
    number = free_port()
    standin.configure(number)
    config.save_config("vendors", {"enabled": ["sectra"]})
    return signed_in(web)


@pytest.fixture
def owner() -> Iterator[TestClient]:
    """The server's account, on a running server."""
    with set_up() as client:
        yield client


def test_a_search_answers_with_the_studies(owner: TestClient) -> None:
    response = owner.post(SEARCH, json={"patient_name": "Zzpatient*"})
    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == "no-store"
    found = response.json()
    assert (found["more"], found["unreadable"]) == (False, False)
    assert [study["study_uid"] for study in found["studies"]] == [standin.MR, standin.CT]
    assert found["studies"][1] == {
        "study_uid": standin.CT,
        "patient_id": "ZZMRN-1",
        "issuer_of_patient_id": "",
        "patient_name": "Zzpatient^Jane",
        "accession_number": "ZZACC-1",
        "study_date": "20260102",
        "study_time": "090000",
        "description": "Made-up chest",
        "modalities": ["CT"],
        "instances": None,
    }
    assert owner.post(SEARCH, json={"patient_id": "nobody"}).json()["studies"] == []


def test_a_retrieved_study_is_in_the_profiles_archive(
    owner: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO, logger="iamsupercb")
    archive = "/api/profiles/default/dicom/archive/studies/search"
    assert owner.post(archive, json={}).json()["total"] == 0
    response = owner.post(RETRIEVE, json={"study_uid": standin.CT})
    assert response.status_code == 200, response.text
    assert response.json() == {
        "destination": "SOLITUDE",
        "sent": 2,
        "failed": 0,
        "warning": 0,
        "problem": "",
    }
    [study] = owner.post(archive, json={}).json()["studies"]
    assert (study["study_uid"], study["instances"]) == (standin.CT, 2)
    assert "a study retrieved for" in caplog.text
    assert not [each for each in IDENTIFIERS if each in caplog.text]


def test_a_search_logs_who_and_how_many_and_nothing_of_what(
    owner: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO, logger="iamsupercb")
    owner.post(SEARCH, json={"patient_id": "ZZMRN-1", "accession_number": "ZZACC-1"})
    assert "searched by os:tester: 1 studies" in caplog.text
    assert not [each for each in IDENTIFIERS if each in caplog.text]


@pytest.mark.parametrize(
    ("body", "message"),
    [
        ({}, "at least one of"),
        ({"study_date": "yesterday"}, "YYYYMMDD"),
        ({"patient_name": "Zzé"}, "plain ASCII only"),
    ],
)
def test_what_can_not_be_searched_for(owner: TestClient, body: dict, message: str) -> None:
    response = owner.post(SEARCH, json=body)
    assert response.status_code == 422
    assert message in response.json()["detail"]


@pytest.mark.parametrize(
    ("address", "body"), [(SEARCH, {"name": "x"}), (RETRIEVE, {}), (RETRIEVE, {"study": "1"})]
)
def test_a_body_that_is_not_the_one_asked_for(owner: TestClient, address: str, body: dict) -> None:
    assert owner.post(address, json=body).status_code == 422


def test_only_one_study_can_be_named(owner: TestClient) -> None:
    response = owner.post(RETRIEVE, json={"study_uid": "2.*"})
    assert response.status_code == 422
    assert "Study Instance UID" in response.json()["detail"]


def test_a_study_sectra_does_not_have(owner: TestClient) -> None:
    body = owner.post(RETRIEVE, json={"study_uid": "9.9"}).json()
    assert (body["sent"], body["problem"]) == (
        0,
        "Sectra sent nothing: it may not have this study.",
    )


def test_sectra_that_does_not_know_the_destination(owner: TestClient) -> None:
    ae_titles.remove_destinations("SECTRA", ["SOLITUDE"])
    owner.app.state.scp.tend()
    response = owner.post(RETRIEVE, json={"study_uid": standin.CT})
    assert response.status_code == 502
    assert "does not know the move destination" in response.json()["detail"]


def test_sectra_that_is_not_there(owner: TestClient) -> None:
    config.save_config("vendor_sectra", {"host": "127.0.0.1", "port": free_port(), "timeout": 2})
    for address, body in ((SEARCH, {"patient_id": "ZZ"}), (RETRIEVE, {"study_uid": standin.CT})):
        response = owner.post(address, json=body)
        assert response.status_code == 502, address
        assert "no association with SECTRA" in response.json()["detail"]


def test_an_ae_title_to_receive_under_is_needed(owner: TestClient) -> None:
    ae_titles.remove_ae_title("SOLITUDE")
    response = owner.post(RETRIEVE, json={"study_uid": standin.CT})
    assert response.status_code == 409
    assert "no AE title of this server serves the profile default" in response.json()["detail"]


def test_retrieving_needs_the_listener_and_searching_does_not() -> None:
    client = set_up()  # no `with`: nothing is started
    response = client.post(RETRIEVE, json={"study_uid": standin.CT})
    assert response.status_code == 409
    assert "DICOM listener is not running" in response.json()["detail"]
    # Sectra, which is not the listener here, is simply not there.
    assert client.post(SEARCH, json={"patient_id": "ZZ"}).status_code == 502


def test_a_listener_turned_off_is_noticed_at_once(owner: TestClient) -> None:
    ae_titles.set_enabled(False)
    response = owner.post(RETRIEVE, json={"study_uid": standin.CT})
    assert response.status_code == 409


@pytest.mark.parametrize(("address", "body"), [(SEARCH, {"patient_id": "ZZ"}), (RETRIEVE, {})])
def test_only_the_servers_account_may_ask(address: str, body: dict) -> None:
    web = make_app("multitude")
    config.save_config("vendors", {"enabled": ["sectra"]})
    response = signed_in(web, KEY_HOLDER).post(address, json=body)
    assert response.status_code == 403
    assert response.json() == {"detail": "Only the server's own account can see this."}


def test_a_profile_without_sectra_has_neither() -> None:
    client = signed_in(make_app())
    for address in (SEARCH, RETRIEVE):
        assert client.post(address, json={}).status_code == 404
