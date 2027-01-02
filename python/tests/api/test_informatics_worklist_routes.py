"""`.../informatics/worklists`: each signed-in user's own lists, in the profile."""

import logging

import pytest
from fastapi.testclient import TestClient

from api.informatics import INFORMATICS
from api.sectra import MICROSOFT_USER, PASSWORD_USER, SECTRA, browser, opened
from api.webapp import signed_in
from iamsupercb import paths, profiles

WORKLISTS = f"{INFORMATICS}/worklists"


@pytest.fixture
def client() -> TestClient:
    return browser()


def made(client: TestClient, name: str = "Monday") -> dict:
    response = client.post(WORKLISTS, json={"name": name})
    assert response.status_code == 201, response.text
    return response.json()


def added(client: TestClient, worklist_id: str, **study: str) -> dict:
    response = client.post(f"{WORKLISTS}/{worklist_id}/studies", json=study)
    assert response.status_code == 201, response.text
    return response.json()


def test_a_worklist_is_created_filled_emptied_and_deleted(client: TestClient) -> None:
    assert client.get(WORKLISTS).json() == []
    monday = made(client)
    assert (monday["name"], monday["studies"]) == ("Monday", [])
    study = added(client, monday["id"], patient_id="P1", mrn_integration_id="MRN")
    assert study == {
        "id": study["id"],
        "patient_id": "P1",
        "mrn_integration_id": "MRN",
        "accession_number": None,
        "acc_no_integration_id": None,
        "user_id": None,
    }
    assert client.get(WORKLISTS).json() == [{**monday, "studies": [study]}]
    removed = client.delete(f"{WORKLISTS}/{monday['id']}/studies/{study['id']}")
    assert (removed.status_code, removed.content) == (204, b"")
    assert client.get(WORKLISTS).json() == [monday]
    assert client.delete(f"{WORKLISTS}/{monday['id']}").status_code == 204
    assert client.get(WORKLISTS).json() == []


def test_no_answer_is_to_be_cached(client: TestClient) -> None:
    monday = made(client)
    responses = [
        client.get(WORKLISTS),
        client.post(WORKLISTS, json={"name": "Friday"}),
        client.post(f"{WORKLISTS}/{monday['id']}/studies", json={"patient_id": "P1"}),
    ]
    assert [r.headers.get("cache-control") for r in responses] == ["no-store"] * 3


def test_refusals_say_why_in_words(client: TestClient) -> None:
    monday = made(client)
    studies = f"{WORKLISTS}/{monday['id']}/studies"
    cases = [
        (client.post(WORKLISTS, json={"name": "monday"}), 409, "already have"),
        (client.post(WORKLISTS, json={"name": "  "}), 422, "name"),
        (client.post(studies, json={}), 422, "patient_id"),
        (client.post(studies, json={"patient_id": "a&b"}), 422, "must not contain"),
        (client.post(f"{WORKLISTS}/nope/studies", json={"patient_id": "P1"}), 404, "worklist"),
        (client.delete(f"{WORKLISTS}/nope"), 404, "worklist"),
        (client.delete(f"{studies}/nope"), 404, "study"),
    ]
    for response, status, words in cases:
        assert response.status_code == status, response.text
        assert words in response.json()["detail"]
    assert client.post(studies, json={"accession": "A1"}).status_code == 422


def test_another_user_sees_nothing_of_it(client: TestClient) -> None:
    monday = made(client)
    study = added(client, monday["id"], patient_id="P1")
    other = signed_in(client.app, PASSWORD_USER)
    path = f"{WORKLISTS}/{monday['id']}"
    assert other.get(WORKLISTS).json() == []
    assert other.delete(path).status_code == 404
    assert other.post(f"{path}/studies", json={"patient_id": "P2"}).status_code == 404
    assert other.delete(f"{path}/studies/{study['id']}").status_code == 404
    assert made(other, "Monday")["id"] != monday["id"]  # the name is free to them
    assert client.get(WORKLISTS).json() == [{**monday, "studies": [study]}]


def test_each_profile_keeps_its_own(client: TestClient) -> None:
    profiles.create_profile("work")
    in_work = "/api/profiles/work/informatics/worklists"
    assert client.post(in_work, json={"name": "Work list"}).status_code == 201
    assert client.get(WORKLISTS).json() == []
    assert [w["name"] for w in client.get(in_work).json()] == ["Work list"]


def test_a_stored_study_launches_as_it_is(client: TestClient) -> None:
    """The page posts a study's fields to the launch route: blanks are filled there."""
    study = added(client, made(client)["id"], patient_id="P1")
    fields = {name: value for name, value in study.items() if value and name != "id"}
    url = client.post(f"{SECTRA}/launch", json=fields).json()["url"]
    parameters = opened(url)
    assert (parameters["pat_id"], parameters["mrn_integration_id"]) == ("P1", "MRN_GRP")
    assert parameters["user_id"] == "tester"


def test_the_log_names_who_and_which_but_no_name_or_identifier(client, caplog) -> None:
    with caplog.at_level(logging.INFO):
        monday = made(client, "Smith follow-ups")
        study = added(client, monday["id"], patient_id="P-SECRET-1", accession_number="ACC-7")
        client.delete(f"{WORKLISTS}/{monday['id']}/studies/{study['id']}")
        client.delete(f"{WORKLISTS}/{monday['id']}")
    ours = "\n".join(r.getMessage() for r in caplog.records if r.name.startswith("iamsupercb"))
    for text in (monday["id"], study["id"], "os:tester", "created", "removed", "deleted"):
        assert text in ours
    for text in ("Smith", "P-SECRET-1", "ACC-7"):
        assert text not in ours


def test_a_study_added_to_a_list_may_only_name_yourself() -> None:
    client = browser(MICROSOFT_USER, "multitude")
    studies = f"{WORKLISTS}/{made(client)['id']}/studies"
    refused = client.post(studies, json={"patient_id": "P1", "user_id": "u1"})
    assert refused.status_code == 403
    for body in ({}, {"user_id": "ann@corp.test"}):
        assert client.post(studies, json={"patient_id": "P1", **body}).status_code == 201
    kept = client.get(WORKLISTS).json()[0]["studies"]
    assert [study["user_id"] for study in kept] == [None, "ann@corp.test"]


def test_a_damaged_file_is_the_servers_fault_and_is_logged(client: TestClient, caplog) -> None:
    worklist_id = made(client, "Monday")["id"]
    (path,) = (paths.ephemeral_dir() / "informatics" / "worklists").glob("*.json")
    path.write_text('{"worklists": [{"name": "SECRET-ID"}', encoding="utf-8")
    for response in (
        client.get(WORKLISTS),
        client.post(WORKLISTS, json={"name": "Friday"}),
        client.delete(f"{WORKLISTS}/{worklist_id}"),
    ):
        assert (response.status_code, response.json()) == (
            500,
            {"detail": "The server can't use its data."},
        )
    errors = [r.getMessage() for r in caplog.records if r.levelname == "ERROR"]
    assert len(errors) == 3 and all(f"{path.name} is damaged" in each for each in errors)
    assert "SECRET-ID" not in caplog.text
