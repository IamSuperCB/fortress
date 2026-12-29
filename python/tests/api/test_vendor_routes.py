"""`/api/profiles/{profile}/vendors`: opt-in per profile, and Sectra's settings and status."""

import pytest
from fastapi import FastAPI
from vendors.launcher_helpers import KEY_B64

from api.sectra import KEY_HOLDER, SECTRA, SET_UP, browser, enable
from api.webapp import make_app, signed_in
from iamsupercb import config, paths, profiles
from iamsupercb.dicom.scu import echo

VENDORS = "/api/profiles/default/vendors"
ROUTES = [
    ("get", f"{SECTRA}/settings"),
    ("get", f"{SECTRA}/status"),
    ("post", f"{SECTRA}/launch"),
    ("get", f"{SECTRA}/worklists"),
    ("post", f"{SECTRA}/worklists"),
    ("delete", f"{SECTRA}/worklists/x"),
    ("get", f"{SECTRA}/teaching"),
    ("get", f"{SECTRA}/teaching/options"),
    ("post", f"{SECTRA}/teaching"),
    ("delete", f"{SECTRA}/teaching/x"),
]


@pytest.mark.parametrize(("method", "address"), ROUTES)
def test_vendors_are_off_until_the_profile_says_so(app: FastAPI, method: str, address: str) -> None:
    owner = signed_in(app)
    assert owner.get(VENDORS).json() == {"enabled": [], "owner": True}
    body = {"name": "x", "patient_id": "P1"} if method == "post" else None
    response = owner.request(method.upper(), address, json=body)
    if response.status_code != 422:  # a body that is wrong for the route is refused first
        assert response.status_code == 404, response.text
        assert "not enabled" in response.json()["detail"]
    assert config.config_names() == []


def test_a_profile_that_has_it_on_says_so(app: FastAPI) -> None:
    owner = signed_in(app)
    enable()
    assert owner.get(VENDORS).json() == {"enabled": ["sectra"], "owner": True}
    assert owner.get(f"{SECTRA}/settings").status_code == 200


def test_who_is_the_owner_of_a_shared_app() -> None:
    app = make_app("multitude")
    assert signed_in(app).get(VENDORS).json() == {"enabled": [], "owner": True}
    assert signed_in(app, KEY_HOLDER).get(VENDORS).json() == {"enabled": [], "owner": False}


def test_the_settings_are_the_connection_and_nothing_of_the_launch() -> None:
    response = browser().get(f"{SECTRA}/settings")
    assert response.json() == {
        "vendor": "sectra",
        "host": "localhost",
        "port": 104,
        "ae_title": "SOLITUDE_SECTRA",
        "remote_ae": "SECTRA",
        "timeout": 30,
        "move_destination": "",
        "issuer_of_patient_id": "",
    }
    assert response.headers["cache-control"] == "no-store"
    assert KEY_B64 not in response.text


@pytest.mark.parametrize(("code", "reachable"), [(0, True), (None, False), (0xC000, False)])
def test_status_says_whether_it_answered(monkeypatch, code: int | None, reachable: bool) -> None:
    monkeypatch.setattr(echo, "c_echo", lambda settings, remote: code)
    body = browser().get(f"{SECTRA}/status").json()
    assert (body["vendor"], body["reachable"], body["status_code"]) == ("sectra", reachable, code)
    assert "SECTRA" in body["detail"]


def test_a_system_that_is_not_there_is_an_answer_not_an_error() -> None:
    owner = browser()
    enable(host="127.0.0.1", port=1, timeout=2)
    response = owner.get(f"{SECTRA}/status")
    assert response.status_code == 200
    assert response.json()["reachable"] is False


@pytest.mark.parametrize("address", [f"{SECTRA}/settings", f"{SECTRA}/status"])
@pytest.mark.parametrize(
    ("document", "value", "field"),
    [
        ("vendor_sectra", {"port": "not-a-port"}, "port"),
        ("vendor_sectra", {"launch_shared_secret": "leak-me"}, "launch_shared_secret"),
        ("vendors", {"enabled": ["leak-me"]}, "enabled"),
    ],
)
def test_a_document_that_cannot_be_used_is_named_without_its_values(
    address: str, document: str, value: dict, field: str, data_home
) -> None:
    owner = browser()
    config.save_config(document, value)
    response = owner.get(address)
    assert response.status_code == 422
    assert document in response.json()["detail"] and field in response.json()["detail"]
    for unsaid in ("not-a-port", "leak-me", str(data_home)):
        assert unsaid not in response.text


def test_the_list_of_a_damaged_document_names_it(app: FastAPI) -> None:
    owner = signed_in(app)
    paths.config_dir().mkdir(parents=True, exist_ok=True)
    (paths.config_dir() / "vendors.json").write_text("not json")
    response = owner.get(VENDORS)
    assert response.status_code == 422
    assert "vendors is not JSON" in response.json()["detail"]


def test_each_profile_has_its_own_vendors_and_settings(app: FastAPI) -> None:
    owner = signed_in(app)
    profiles.create_profile("Work")
    enable("Work", **{**SET_UP, "host": "work-pacs"})
    work = "/api/profiles/work/vendors"
    assert owner.get(work).json()["enabled"] == ["sectra"]
    assert owner.get(f"{work}/sectra/settings").json()["host"] == "work-pacs"
    assert owner.get(f"{SECTRA}/settings").status_code == 404


@pytest.mark.parametrize(("profile", "code"), [("nobody", 404), ("no.such", 422)])
def test_an_unknown_profile(app: FastAPI, profile: str, code: int) -> None:
    owner = signed_in(app)
    assert owner.get(f"/api/profiles/{profile}/vendors").status_code == code
    assert owner.get(f"/api/profiles/{profile}/vendors/sectra/settings").status_code == code
