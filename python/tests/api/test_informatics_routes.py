"""`/api/profiles/{profile}/informatics`: every profile's, with the archive's settings and status."""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from api.informatics import INFORMATICS
from api.sectra import KEY_HOLDER, SECTRA, enable
from api.webapp import make_app, signed_in
from iamsupercb import config, paths, profiles
from iamsupercb.dicom.scu import echo


def test_the_settings_are_the_archives_connection(app: FastAPI) -> None:
    response = signed_in(app).get(f"{INFORMATICS}/settings")
    assert response.json() == {
        "host": "localhost",
        "port": 104,
        "ae_title": "SOLITUDE_INFO",
        "remote_ae": "ARCHIVE",
        "timeout": 30,
        "move_destination": "",
        "issuer_of_patient_id": "",
    }
    assert response.headers["cache-control"] == "no-store"


@pytest.mark.parametrize(("code", "reachable"), [(0, True), (None, False), (0xC000, False)])
def test_status_says_whether_it_answered(
    app: FastAPI, monkeypatch, code: int | None, reachable: bool
) -> None:
    monkeypatch.setattr(echo, "c_echo", lambda settings, remote: code)
    body = signed_in(app).get(f"{INFORMATICS}/status").json()
    assert (body["reachable"], body["status_code"]) == (reachable, code)
    assert "ARCHIVE" in body["detail"]


def test_a_profile_needs_no_vendor_for_any_of_it(app: FastAPI) -> None:
    owner = signed_in(app)
    for part in ("settings", "worklists", "teaching", "teaching/options"):
        assert owner.get(f"{INFORMATICS}/{part}").status_code == 200, part
    assert "vendors" not in config.config_names()


def test_everyone_signed_in_may_read_the_settings_of_a_shared_app() -> None:
    app = make_app("multitude")
    assert signed_in(app, KEY_HOLDER).get(f"{INFORMATICS}/settings").status_code == 200


@pytest.mark.parametrize("part", ["settings", "status", "worklists", "teaching/options"])
def test_nothing_of_it_without_a_session(client: TestClient, part: str) -> None:
    assert client.get(f"{INFORMATICS}/{part}").status_code == 401


def test_each_profile_has_its_own_archive(app: FastAPI) -> None:
    owner = signed_in(app)
    profiles.create_profile("Work")
    config.save_config("informatics", {"host": "work-archive"}, "work")
    work = "/api/profiles/work/informatics"
    assert owner.get(f"{work}/settings").json()["host"] == "work-archive"
    assert owner.get(f"{INFORMATICS}/settings").json()["host"] == "localhost"


@pytest.mark.parametrize(("profile", "code"), [("nobody", 404), ("no.such", 422)])
@pytest.mark.parametrize("part", ["settings", "worklists", "teaching/options"])
def test_an_unknown_profile(app: FastAPI, profile: str, code: int, part: str) -> None:
    owner = signed_in(app)
    assert owner.get(f"/api/profiles/{profile}/informatics/{part}").status_code == code


@pytest.mark.parametrize(
    ("value", "field"),
    [({"port": "not-a-port"}, "port"), ({"move_destination": "leak/me"}, "move_destination")],
)
def test_a_document_that_cannot_be_used_is_named_without_its_values(
    app: FastAPI, value: dict, field: str, data_home
) -> None:
    owner = signed_in(app)
    config.save_config("informatics", value)
    response = owner.get(f"{INFORMATICS}/settings")
    assert response.status_code == 422
    assert "informatics" in response.json()["detail"] and field in response.json()["detail"]
    for unsaid in ("not-a-port", "leak/me", str(data_home)):
        assert unsaid not in response.text


def test_what_was_kept_under_sectra_is_served_from_its_new_place(app: FastAPI) -> None:
    owner = signed_in(app)
    made = owner.post(f"{INFORMATICS}/worklists", json={"name": "Monday"})
    assert made.status_code == 201
    ephemeral = paths.ephemeral_dir()
    (ephemeral / "sectra").mkdir()
    (ephemeral / "informatics" / "worklists").rename(ephemeral / "sectra" / "worklists")
    assert [each["name"] for each in owner.get(f"{INFORMATICS}/worklists").json()] == ["Monday"]
    assert not (ephemeral / "sectra" / "worklists").exists()


@pytest.mark.parametrize("part", ["worklists", "teaching", "teaching/options"])
def test_the_addresses_under_sectra_are_gone(app: FastAPI, part: str) -> None:
    owner = signed_in(app)
    enable()
    assert owner.get(f"{SECTRA}/{part}").status_code == 404
    assert owner.post(f"{SECTRA}/studies/search", json={}).status_code == 404
