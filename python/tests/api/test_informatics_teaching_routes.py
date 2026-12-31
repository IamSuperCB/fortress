"""`.../informatics/teaching`: the profile's teaching files, changed by their authors."""

import logging

import pytest
from fastapi.testclient import TestClient

from api.informatics import INFORMATICS
from api.sectra import PASSWORD_USER, SECTRA, browser, opened
from api.webapp import signed_in
from iamsupercb import profiles
from iamsupercb.fastapi.limits import MAX_ERRORS

TEACHING = f"{INFORMATICS}/teaching"
CASE = {"title": "Ring lesion", "patient_id": "P1"}


@pytest.fixture
def client() -> TestClient:
    return browser()


def made(client: TestClient, name: str = "Neuro") -> dict:
    response = client.post(TEACHING, json={"name": name})
    assert response.status_code == 201, response.text
    return response.json()


def added(client: TestClient, file_id: str, **case: object) -> dict:
    response = client.post(f"{TEACHING}/{file_id}/cases", json={**CASE, **case})
    assert response.status_code == 201, response.text
    return response.json()


def library(client: TestClient) -> dict:
    response = client.get(TEACHING)
    assert response.status_code == 200, response.text
    return response.json()


def test_the_choices_of_the_pick_lists_are_given(client: TestClient) -> None:
    options = client.get(f"{TEACHING}/options").json()
    assert set(options) == {
        "modality",
        "body_region",
        "subspecialty",
        "difficulty",
        "confirmed_by",
    }
    assert "MR" in options["modality"] and "Head" in options["body_region"]


def test_a_teaching_file_is_created_filled_changed_emptied_and_deleted(client) -> None:
    assert library(client) == {"files": [], "unreadable": 0}
    neuro = made(client)
    assert (neuro["name"], neuro["author"], neuro["mine"], neuro["cases"]) == (
        "Neuro",
        "tester",
        True,
        [],
    )
    assert "owner" not in neuro  # the sign-in identity stays on the server
    case = added(client, neuro["id"], modality="MR", tags=["ring"])
    assert (case["title"], case["modality"], case["tags"], case["diagnosis"]) == (
        "Ring lesion",
        "MR",
        ["ring"],
        None,
    )
    assert library(client)["files"] == [{**neuro, "cases": [case]}]
    changed = client.put(
        f"{TEACHING}/{neuro['id']}/cases/{case['id']}", json={**CASE, "diagnosis": "Abscess"}
    )
    assert changed.status_code == 200, changed.text
    assert (changed.json()["diagnosis"], changed.json()["modality"]) == ("Abscess", None)
    removed = client.delete(f"{TEACHING}/{neuro['id']}/cases/{case['id']}")
    assert (removed.status_code, removed.content) == (204, b"")
    assert library(client)["files"] == [neuro]
    assert client.delete(f"{TEACHING}/{neuro['id']}").status_code == 204
    assert library(client)["files"] == []


def test_refusals_say_why_in_words(client: TestClient) -> None:
    neuro = made(client)
    cases = f"{TEACHING}/{neuro['id']}/cases"
    taken = client.post(TEACHING, json={"name": "neuro"})
    assert (taken.status_code, "already" in taken.json()["detail"]) == (409, True)
    for response, field in (
        (client.post(TEACHING, json={"name": " "}), "name"),
        (client.post(cases, json={"title": "No identifier"}), "accession_number"),
        (client.post(cases, json={**CASE, "modality": "Elbow"}), "modality"),
        (client.post(cases, json={**CASE, "patient_id": "a b"}), "patient_id"),
    ):
        assert response.status_code == 422, response.text
        assert field in response.json()["detail"]
    for response in (
        client.delete(f"{TEACHING}/{'0' * 32}"),
        client.post(f"{TEACHING}/not-an-id/cases", json=CASE),
        client.put(f"{cases}/nothing", json=CASE),
        client.delete(f"{cases}/nothing"),
    ):
        assert response.status_code == 404, response.text


@pytest.mark.parametrize("extra", [{"user_id": "ann"}, {"diagnsis": "x"}, {"id": "x"}])
def test_a_field_a_case_does_not_have_is_refused_not_dropped(client, extra: dict) -> None:
    neuro = made(client)
    response = client.post(f"{TEACHING}/{neuro['id']}/cases", json={**CASE, **extra})
    assert response.status_code == 422
    assert library(client)["files"][0]["cases"] == []


def test_another_user_reads_everything_and_changes_nothing(client: TestClient) -> None:
    neuro = made(client)
    case = added(client, neuro["id"])
    other = signed_in(client.app, PASSWORD_USER)
    assert library(other)["files"] == [{**neuro, "mine": False, "cases": [case]}]
    for response in (
        other.delete(f"{TEACHING}/{neuro['id']}"),
        other.post(f"{TEACHING}/{neuro['id']}/cases", json=CASE),
        other.put(f"{TEACHING}/{neuro['id']}/cases/{case['id']}", json=CASE),
        other.delete(f"{TEACHING}/{neuro['id']}/cases/{case['id']}"),
    ):
        assert response.status_code == 403, response.text
    assert library(client)["files"] == [{**neuro, "cases": [case]}]


def test_each_profile_keeps_its_own(client: TestClient) -> None:
    profiles.create_profile("work")
    in_work = "/api/profiles/work/informatics/teaching"
    assert client.post(in_work, json={"name": "At work"}).status_code == 201
    assert library(client)["files"] == []
    assert [file["name"] for file in client.get(in_work).json()["files"]] == ["At work"]


def test_a_stored_case_launches_as_it_is(client: TestClient) -> None:
    case = added(client, made(client)["id"], mrn_integration_id="MRN")
    fields = {name: case[name] for name in ("patient_id", "mrn_integration_id")}
    url = client.post(f"{SECTRA}/launch", json=fields).json()["url"]
    parameters = opened(url)
    assert (parameters["pat_id"], parameters["mrn_integration_id"]) == ("P1", "MRN")
    assert parameters["user_id"] == "tester"


def test_the_log_names_who_and_which_but_no_name_title_or_identifier(client, caplog) -> None:
    with caplog.at_level(logging.INFO):
        neuro = made(client, "Smith teaching")
        case = added(
            client, neuro["id"], title="Smith's lesion", patient_id="P-SECRET-1", diagnosis="Gout"
        )
        client.put(f"{TEACHING}/{neuro['id']}/cases/{case['id']}", json=CASE)
        client.delete(f"{TEACHING}/{neuro['id']}/cases/{case['id']}")
        client.delete(f"{TEACHING}/{neuro['id']}")
    ours = "\n".join(r.getMessage() for r in caplog.records if r.name.startswith("iamsupercb"))
    for text in (neuro["id"], case["id"], "os:tester", "created", "changed", "removed"):
        assert text in ours
    for text in ("Smith", "P-SECRET-1", "Gout"):
        assert text not in ours


def test_a_list_of_the_wrong_things_is_one_problem_not_thousands(client: TestClient) -> None:
    neuro = made(client)
    response = client.post(
        f"{TEACHING}/{neuro['id']}/cases", json={**CASE, "tags": list(range(5000))}
    )
    assert response.status_code == 422
    assert [error["type"] for error in response.json()["detail"]] == ["too_long"]


def test_a_refusal_lists_only_so_many_problems(client: TestClient) -> None:
    response = client.post(TEACHING, json={"name": "Neuro", **{f"k{n}": 1 for n in range(1000)}})
    assert response.status_code == 422
    assert len(response.json()["detail"]) == MAX_ERRORS
