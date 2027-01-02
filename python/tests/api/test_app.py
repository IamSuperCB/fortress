"""What holds for every request."""

from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from api.webapp import AUTH, PASSWORD, bearer, client_of, make_app, password_sign_in
from iamsupercb import __version__, paths
from iamsupercb.fastapi.app import _NO_TELEMETRY
from iamsupercb.fastapi.limits import MAX_BODY_BYTES


def test_health(client: TestClient) -> None:
    """The server says which app and version it is."""
    response = client.get("/api/core/health")
    assert response.json() == {"status": "ok", "version": __version__, "app": "solitude"}


@pytest.mark.parametrize(("host", "status"), [("127.0.0.1", 200), ("0.0.0.0", 404)])
def test_the_docs_pages_are_for_this_machine_only(host: str, status: int) -> None:
    """The description of the API is always there, for the web UI."""
    client = client_of(make_app(host=host))
    assert client.get("/docs").status_code == status
    assert client.get("/redoc").status_code == status
    assert client.get("/openapi.json").status_code == 200


@pytest.mark.parametrize("name", ["localhost", "127.0.0.1", "[::1]"])
def test_a_local_server_answers_to_local_names(app: FastAPI, name: str) -> None:
    """Each way of naming this machine works."""
    assert client_of(app, f"http://{name}:8000").get("/api/core/health").status_code == 200


def test_a_local_server_refuses_another_name(app: FastAPI) -> None:
    """A page that rebinds its own name to this machine gets nothing."""
    response = client_of(app, "http://www.evil.example:8000").get("/api/core/health")
    assert response.status_code == 400
    assert "location" not in response.headers


def test_a_server_open_to_others_answers_to_any_name() -> None:
    """Its names can't be guessed."""
    client = client_of(make_app(host="0.0.0.0"), "http://box.example")
    assert client.get("/api/core/health").status_code == 200


def test_a_body_over_the_limit_is_refused(client: TestClient, passwords: list) -> None:
    """Nothing that large reaches a route."""
    response = client.post(
        f"{AUTH}/methods/os_user/token",
        content=b" " * (MAX_BODY_BYTES + 1),
        headers={"content-type": "application/json"},
    )
    assert response.status_code == 413
    assert passwords == []


def test_only_a_note_or_a_picture_may_be_large(client: TestClient, passwords: list) -> None:
    """A megabyte is over the limit of every other route."""
    response = client.post(
        f"{AUTH}/methods/os_user/token",
        content=b" " * (1024 * 1024),
        headers={"content-type": "application/json"},
    )
    assert response.status_code == 413
    assert passwords == []


@pytest.mark.parametrize(
    "body",
    [{"password": ["hunter2"]}, {"password": "hunter2" * 200}, {"secret": "hunter2"}, ["hunter2"]],
)
def test_a_bad_request_is_not_repeated_back(client: TestClient, body: object) -> None:
    """A validation error names the field and never the value."""
    response = client.post(f"{AUTH}/methods/os_user/token", json=body)
    assert response.status_code == 422
    assert "hunter2" not in response.text
    assert response.json()["detail"][0].keys() == {"loc", "msg", "type"}


@pytest.mark.parametrize("content_type", ["text/plain", "application/x-www-form-urlencoded", ""])
def test_another_site_cannot_post_a_password(
    client: TestClient, passwords: list, content_type: str
) -> None:
    """Only a JSON request is read, and a browser won't send one across sites unasked."""
    response = client.post(
        f"{AUTH}/methods/os_user/token",
        content=f'{{"password": "{PASSWORD}"}}',
        headers={"content-type": content_type} if content_type else {},
    )
    assert response.status_code == 422
    assert PASSWORD not in response.text
    assert passwords == []


def test_damaged_data_is_an_error_without_detail(client: TestClient, data_home: Path) -> None:
    """The log says what is wrong; the answer doesn't say where the data is."""
    tokens = password_sign_in(client)
    spent = paths.ephemeral_dir(paths.CORE) / "spent_tokens.json"
    spent.parent.mkdir(parents=True, exist_ok=True)
    spent.write_text("not json")
    response = client.post(
        f"{AUTH}/tokens/refresh", json={"refresh_token": tokens["refresh_token"]}
    )
    assert response.status_code == 500
    assert response.json() == {"detail": "The server can't use its data."}
    # Signing in and being signed in go on working.
    assert client.get(f"{AUTH}/principal", headers=bearer(tokens)).status_code == 200


def test_nothing_is_sent_to_telemetry(app: FastAPI) -> None:
    """Request addresses stay on this machine, whatever the environment says."""
    assert all(app._telemetry[name] is False for name in _NO_TELEMETRY)


def test_the_apps_publish_their_routes(client: TestClient) -> None:
    """The routes built so far, and no more."""
    assert sorted(client.get("/openapi.json").json()["paths"]) == [
        "/api/core/auth/methods",
        "/api/core/auth/methods/ed25519/challenge",
        "/api/core/auth/methods/ed25519/token",
        "/api/core/auth/methods/msal/callback",
        "/api/core/auth/methods/msal/login",
        "/api/core/auth/methods/os_user/token",
        "/api/core/auth/principal",
        "/api/core/auth/tokens/exchange",
        "/api/core/auth/tokens/logout",
        "/api/core/auth/tokens/refresh",
        "/api/core/config",
        "/api/core/config/{name}",
        "/api/core/dicom/scp",
        "/api/core/dicom/scp/ae-titles",
        "/api/core/dicom/scp/ae-titles/{ae_title}",
        "/api/core/dicom/scp/ae-titles/{ae_title}/allow-any-caller",
        "/api/core/dicom/scp/ae-titles/{ae_title}/callers",
        "/api/core/dicom/scp/ae-titles/{ae_title}/destinations",
        "/api/core/dicom/scp/settings",
        "/api/core/health",
        "/api/core/notes",
        "/api/core/notes/{location}/checkin",
        "/api/core/notes/{location}/checkout",
        "/api/core/notes/{location}/files",
        "/api/core/notes/{location}/image",
        "/api/core/notes/{location}/note",
        "/api/core/notes/{location}/visibility",
        "/api/core/osinfo",
        "/api/core/paths",
        "/api/core/settings",
        "/api/profiles",
        "/api/profiles/{profile}/config",
        "/api/profiles/{profile}/config/{name}",
        "/api/profiles/{profile}/dicom/archive/instances/{instance_uid}",
        "/api/profiles/{profile}/dicom/archive/instances/{instance_uid}/file",
        "/api/profiles/{profile}/dicom/archive/instances/{instance_uid}/image",
        "/api/profiles/{profile}/dicom/archive/instances/{instance_uid}/tags",
        "/api/profiles/{profile}/dicom/archive/studies/search",
        "/api/profiles/{profile}/dicom/archive/studies/{study_uid}",
        "/api/profiles/{profile}/dicom/archive/studies/{study_uid}/series/{series_uid}",
        "/api/profiles/{profile}/dicom/archive/studies/{study_uid}/series/{series_uid}/zip",
        "/api/profiles/{profile}/dicom/archive/studies/{study_uid}/zip",
        "/api/profiles/{profile}/dicom/archive/transfer",
        "/api/profiles/{profile}/home",
        "/api/profiles/{profile}/home/{vendor}",
        "/api/profiles/{profile}/home/{vendor}/fans/{fan_id}",
        "/api/profiles/{profile}/home/{vendor}/lights/{light_id}",
        "/api/profiles/{profile}/home/{vendor}/rooms/{room_id}",
        "/api/profiles/{profile}/home/{vendor}/scenes/{scene_id}/recall",
        "/api/profiles/{profile}/home/{vendor}/shades/{shade_id}",
        "/api/profiles/{profile}/home/{vendor}/shades/{shade_id}/stop",
        "/api/profiles/{profile}/home/{vendor}/zones/{zone_id}",
        "/api/profiles/{profile}/informatics/settings",
        "/api/profiles/{profile}/informatics/status",
        "/api/profiles/{profile}/informatics/studies/retrieve",
        "/api/profiles/{profile}/informatics/studies/search",
        "/api/profiles/{profile}/informatics/teaching",
        "/api/profiles/{profile}/informatics/teaching/options",
        "/api/profiles/{profile}/informatics/teaching/{file_id}",
        "/api/profiles/{profile}/informatics/teaching/{file_id}/cases",
        "/api/profiles/{profile}/informatics/teaching/{file_id}/cases/{case_id}",
        "/api/profiles/{profile}/informatics/worklists",
        "/api/profiles/{profile}/informatics/worklists/{worklist_id}",
        "/api/profiles/{profile}/informatics/worklists/{worklist_id}/studies",
        "/api/profiles/{profile}/informatics/worklists/{worklist_id}/studies/{study_id}",
        "/api/profiles/{profile}/notes/checkin",
        "/api/profiles/{profile}/notes/checkout",
        "/api/profiles/{profile}/notes/files",
        "/api/profiles/{profile}/notes/image",
        "/api/profiles/{profile}/notes/note",
        "/api/profiles/{profile}/notes/visibility",
        "/api/profiles/{profile}/paths",
        "/api/profiles/{profile}/vendors",
        "/api/profiles/{profile}/vendors/lutron/caseta/settings",
        "/api/profiles/{profile}/vendors/lutron/caseta/status",
        "/api/profiles/{profile}/vendors/philips/hue/settings",
        "/api/profiles/{profile}/vendors/philips/hue/status",
        "/api/profiles/{profile}/vendors/sectra/launch",
        "/api/profiles/{profile}/vendors/sectra/settings",
        "/api/profiles/{profile}/vendors/sectra/status",
        "/api/profiles/{profile}/vendors/sectra/unseal",
        "/api/profiles/{profile}/vendors/sectra/validate",
    ]
