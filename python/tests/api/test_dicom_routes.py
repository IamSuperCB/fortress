"""The DICOM routes, and the listener the web server hosts."""

import logging
import socket
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from dicom.network import associate, free_port
from dicom.test_tls import certificate
from fastapi import FastAPI
from fastapi.testclient import TestClient

from api.webapp import client_of, make_app, signed_in
from iamsupercb import paths, profiles
from iamsupercb.dicom.scp import ae_titles, service
from iamsupercb.dicom.scp.service import REFRESH_SECONDS, ScpService
from iamsupercb.fastapi import scp_host
from iamsupercb.fastapi.auth.principal import Principal

DICOM = "/api/core/dicom/scp"
TITLES = f"{DICOM}/ae-titles"
ONE = f"{TITLES}/SOLITUDE"


@pytest.fixture(autouse=True)
def log_level() -> Iterator[None]:
    """Put the library's level back."""
    library = logging.getLogger("iamsupercb")
    before = library.level
    yield
    library.setLevel(before)


@pytest.fixture
def port(app: FastAPI) -> int:
    """A free port, set as the listener's before anything starts."""
    number = free_port()
    ae_titles.change_settings(port=number, timeout=5)
    return number


@pytest.fixture
def owner(app: FastAPI, port: int) -> Iterator[TestClient]:
    """A signed-in browser on a running server, which hosts the listener."""
    with signed_in(app) as client:
        yield client


def listening(port: int) -> bool:
    """Whether something accepts connections there."""
    with socket.socket() as probe:
        return probe.connect_ex(("127.0.0.1", port)) == 0


def until(condition: Callable[[], Any]) -> None:
    """Wait for another thread to catch up."""
    deadline = time.monotonic() + 5
    while not condition():
        assert time.monotonic() < deadline, "it did not happen"
        time.sleep(0.02)


def answered(response: Any, code: int = 200) -> Any:
    """The body of a response with the status expected."""
    assert response.status_code == code, response.text
    return response.json() if response.content else None


def detail(response: Any, code: int) -> str:
    """Why a request was refused."""
    return str(answered(response, code)["detail"])


def test_the_settings(owner: TestClient, port: int) -> None:
    """Without the AE titles, and only whether each TLS file is set."""
    found = answered(owner.get(f"{DICOM}/settings"))
    assert (found["enabled"], found["port"], found["min_free_mb"]) == (False, port, 1024)
    assert [found[f"tls_{name}_set"] for name in ("certfile", "keyfile", "cafile")] == [False] * 3
    assert "ae_titles" not in found and "tls_certfile" not in found


def test_a_change_applies_at_once_and_says_if_it_restarts(owner: TestClient, port: int) -> None:
    """The listener follows before the answer is sent."""
    changed = answered(owner.patch(f"{DICOM}/settings", json={"enabled": True}))
    assert (changed["settings"]["enabled"], changed["restarts_listener"]) == (True, False)
    assert listening(port)
    status = answered(owner.get(DICOM))
    assert (status["state"], status["port"], status["tls"]) == ("running", port, False)
    assert status["ae_titles"][0]["problem"] == "no caller is allowed, so it refuses everyone"
    assert not answered(owner.patch(f"{DICOM}/settings", json={"min_free_mb": 0}))[
        "restarts_listener"
    ]
    other = free_port()
    assert answered(owner.patch(f"{DICOM}/settings", json={"port": other}))["restarts_listener"]
    assert listening(other) and not listening(port)


@pytest.mark.parametrize(
    ("body", "message"),
    [
        ({}, "Nothing to change."),
        ({"port": 0}, "not valid: port"),
        ({"port": None}, "not valid: port"),
        ({"host": "a\nFORGED"}, "not valid: host"),
        ({"tls_certfile": "/etc/x.pem"}, "tls_certfile"),
        ({"ae_titles": {}}, "ae_titles"),
    ],
)
def test_settings_that_can_not_be(
    owner: TestClient, port: int, body: dict[str, Any], message: str
) -> None:
    """422, and nothing changes. TLS files are set from the command line only."""
    assert message in detail(owner.patch(f"{DICOM}/settings", json=body), 422)
    assert answered(owner.get(f"{DICOM}/settings"))["port"] == port


@pytest.mark.parametrize("name", ["transfer_syntaxes", "repo_type", "enabled", "min_free_mb"])
def test_a_null_does_not_reset_a_setting(owner: TestClient, name: str) -> None:
    """`null` would read as unset: every transfer syntax accepted, for one."""
    chosen = {"transfer_syntaxes": ["1.2.840.10008.1.2.1"], "min_free_mb": 5}
    answered(owner.patch(f"{DICOM}/settings", json=chosen))
    before = answered(owner.get(f"{DICOM}/settings"))
    refused = owner.patch(f"{DICOM}/settings", json={name: None})
    assert f"not valid: {name}" in detail(refused, 422)
    assert answered(owner.get(f"{DICOM}/settings")) == before


def test_ae_titles(owner: TestClient) -> None:
    """Listed, added, given another profile and removed."""
    profiles.create_profile("Work")
    [first] = answered(owner.get(TITLES))["ae_titles"]
    assert (first["ae_title"], first["profile"], first["allowed_callers"]) == (
        "SOLITUDE",
        "default",
        [],
    )
    made = answered(owner.post(TITLES, json={"ae_title": "ARCHIVE", "profile": "work"}), 201)
    assert (made["ae_title"], made["profile"]) == ("ARCHIVE", "Work")
    assert answered(owner.get(f"{TITLES}/ARCHIVE")) == made
    changed = answered(owner.put(f"{TITLES}/ARCHIVE", json={"profile": "default"}))
    assert changed["profile"] == "default"
    assert answered(owner.delete(f"{TITLES}/ARCHIVE"), 204) is None
    assert "no AE title" in detail(owner.get(f"{TITLES}/ARCHIVE"), 404)
    assert "no AE title" in detail(owner.delete(f"{TITLES}/ARCHIVE"), 404)


@pytest.mark.parametrize(
    ("body", "code", "message"),
    [
        ({"ae_title": "SOLITUDE", "profile": "default"}, 409, "already"),
        ({"ae_title": "NEW", "profile": "gone"}, 404, "No such profile."),
        ({"ae_title": "A/B", "profile": "default"}, 422, "without"),
        ({"ae_title": "..", "profile": "default"}, 422, "can't be . or .."),
        ({"ae_title": "NEW", "profile": "../x"}, 422, "profile"),
        ({"ae_title": "NEW"}, 422, "profile"),
        ({"ae_title": "NEW", "profile": "default", "extra": 1}, 422, "extra"),
    ],
)
def test_an_ae_title_that_can_not_be_added(
    owner: TestClient, body: dict[str, Any], code: int, message: str
) -> None:
    """With its status."""
    assert message in detail(owner.post(TITLES, json=body), code)


@pytest.mark.parametrize(
    ("address", "body", "code"),
    [
        (ONE, {"profile": "gone"}, 404),
        (f"{TITLES}/NONE", {"profile": "default"}, 404),
        (ONE, {"profile": "a b"}, 422),
    ],
)
def test_a_profile_that_can_not_be_served(
    owner: TestClient, address: str, body: dict[str, str], code: int
) -> None:
    """404 if there is none."""
    answered(owner.put(address, json=body), code)


def test_callers(owner: TestClient, port: int) -> None:
    """Allowed and removed, and the listener takes them at once."""
    answered(owner.patch(f"{DICOM}/settings", json={"enabled": True}))
    assert associate(port, called="SOLITUDE").is_rejected
    found = answered(owner.post(f"{ONE}/callers", json={"ae_title": "CT1", "host": "127.0.0.1"}))
    assert found["allowed_callers"] == [{"ae_title": "CT1", "host": "127.0.0.1"}]
    association = associate(port, called="SOLITUDE")
    assert association.is_established
    association.release()
    assert "lists no such caller" in detail(owner.delete(f"{ONE}/callers?caller=CT9"), 404)
    found = answered(owner.delete(f"{ONE}/callers?caller=CT1&host=127.0.0.1"))
    assert found["allowed_callers"] == []
    answered(owner.delete(f"{ONE}/callers"), 422)
    for host in ("name.example", "fe80::1%a\nWARNING forged"):
        answered(owner.post(f"{ONE}/callers", json={"ae_title": "CT1", "host": host}), 422)
    answered(owner.post(f"{TITLES}/NONE/callers", json={"ae_title": "CT1"}), 404)


def test_allowing_any_caller(owner: TestClient) -> None:
    """Not while callers are listed, and no callers while it is."""
    allow = f"{ONE}/allow-any-caller"
    answered(owner.post(f"{ONE}/callers", json={"ae_title": "CT1"}))
    assert "remove them first" in detail(owner.put(allow, json={"allow": True}), 409)
    answered(owner.delete(f"{ONE}/callers?caller=CT1"))
    assert answered(owner.put(allow, json={"allow": True}))["allow_any_caller"] is True
    assert "turn that off first" in detail(
        owner.post(f"{ONE}/callers", json={"ae_title": "CT1"}), 409
    )
    assert answered(owner.put(allow, json={"allow": False}))["allow_any_caller"] is False
    answered(owner.put(allow, json={}), 422)


def test_destinations(owner: TestClient) -> None:
    """Added and removed."""
    where = f"{ONE}/destinations"
    body = {"ae_title": "WS", "host": "10.0.0.7", "port": 11112, "tls": True}
    [found] = answered(owner.post(where, json=body))["move_destinations"]
    assert found == body | {"transfer_syntaxes": []}
    assert "already" in detail(owner.post(where, json=body), 409)
    answered(owner.post(where, json=body | {"port": 0}), 422)
    assert answered(owner.delete(f"{where}?destination=WS"))["move_destinations"] == []
    assert "no such destination" in detail(owner.delete(f"{where}?destination=WS"), 404)


@pytest.mark.parametrize(
    ("address", "body"),
    [
        (TITLES, {"ae_title": "NEW", "profile": "default"}),
        (f"{ONE}/destinations", {"ae_title": "WS", "host": "10.0.0.7", "port": 104}),
    ],
)
def test_a_bad_transfer_syntax_is_not_sent_back(
    owner: TestClient, address: str, body: dict[str, Any]
) -> None:
    """What was sent may be anything, such as something pasted in the wrong box."""
    response = owner.post(address, json=body | {"transfer_syntaxes": ["hunter2-pasted"]})
    assert response.status_code == 422
    assert "not a transfer syntax" in response.text
    assert "hunter2-pasted" not in response.text


def test_who_changed_what_is_logged(owner: TestClient, caplog: pytest.LogCaptureFixture) -> None:
    """Once for each change that changes something."""
    caplog.set_level(logging.INFO, "iamsupercb")
    for _ in range(2):
        answered(owner.patch(f"{DICOM}/settings", json={"min_free_mb": 5}))
    answered(owner.post(TITLES, json={"ae_title": "ARCHIVE", "profile": "default"}), 201)
    assert caplog.text.count("settings changed (min_free_mb=5) by 'tester' (os_user)") == 1
    assert "DICOM SCP AE title 'ARCHIVE' added (profile 'default') by 'tester' (os_user)" in (
        caplog.text
    )


def routes(app: FastAPI) -> list[tuple[str, str]]:
    """Every DICOM route, as a method and an address."""
    return [
        (method.upper(), path.replace("{ae_title}", "MULTITUDE"))
        for path, methods in app.openapi()["paths"].items()
        if path.startswith("/api/core/dicom/")
        for method in methods
    ]


@pytest.mark.parametrize(
    "principal",
    [Principal("ed25519:abc", "ed25519", "laptop"), Principal("msal:1", "msal", "Ann")],
)
def test_only_the_servers_account_in_a_shared_app(principal: Principal) -> None:
    """403 on every route, though the session is a good one."""
    app = make_app("multitude")
    client = signed_in(app, principal)
    found = routes(app)
    assert len(found) == 13
    for method, address in found:
        assert "server's own account" in detail(client.request(method, address), 403), address
    assert signed_in(app).get(DICOM).status_code == 200


def test_any_session_in_an_app_for_one(app: FastAPI) -> None:
    """`solitude` has one user, however they signed in."""
    client = signed_in(app, Principal("ed25519:abc", "ed25519", "laptop"))
    assert client.get(f"{DICOM}/settings").status_code == 200


def test_no_answer_holds_a_server_path(owner: TestClient, tmp_path: Path) -> None:
    """Not from the settings, the status of a listener with TLS, or one that failed."""
    certificate(tmp_path, "server")
    ae_titles.change_settings(
        enabled=True,
        tls_certfile=str(tmp_path / "server.pem"),
        tls_keyfile=str(tmp_path / "server.key"),
        tls_cafile=str(tmp_path / "server.pem"),
    )
    owner.app.state.scp.refresh()

    def everything() -> str:
        said = [owner.get(address).text for address in (DICOM, f"{DICOM}/settings", TITLES, ONE)]
        said.append(owner.patch(f"{DICOM}/settings", json={"port": free_port()}).text)
        return "".join(said)

    said = everything()
    assert '"state":"running"' in said and '"tls_certfile_set":true' in said
    (tmp_path / "server.pem").write_text("broken")
    owner.app.state.scp.refresh()
    said += everything()
    assert '"state":"failed"' in said
    for private in (str(tmp_path), str(paths.app_root())):
        assert private not in said


def test_a_document_that_can_not_be_read(owner: TestClient) -> None:
    """500 without detail, and the status says why, naming no path."""
    (paths.core_dirs().config / "dicom_scp.json").write_text("{")
    assert detail(owner.get(f"{DICOM}/settings"), 500) == "The server can't use its data."
    owner.app.state.scp.refresh()
    status = answered(owner.get(DICOM))
    assert status["state"] == "failed"
    assert status["detail"] == "config document dicom_scp is not JSON (line 1)"


def test_the_server_starts_and_stops_the_listener(app: FastAPI, port: int) -> None:
    """With the server, and not before."""
    ae_titles.set_enabled(True)
    assert not listening(port)
    with client_of(app):
        assert listening(port)
    assert not listening(port)


def test_a_command_reaches_the_running_server(
    app: FastAPI, port: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    """By the document alone, at the next look."""
    assert REFRESH_SECONDS <= 3
    monkeypatch.setattr(scp_host, "REFRESH_SECONDS", 0.05)
    with client_of(app):
        assert not listening(port)
        ae_titles.set_enabled(True)
        until(lambda: listening(port))
        ae_titles.set_enabled(False)
        until(lambda: not listening(port))


def test_a_listener_that_fails_leaves_the_server_up(
    app: FastAPI,
    port: int,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Logged once, however often it is looked at, and nothing of the error is quoted."""
    looked: list[bool] = []

    def broken(self: ScpService, force: bool = False) -> None:
        looked.append(force)
        raise RuntimeError("SECRET")

    monkeypatch.setattr(ScpService, "refresh", broken)
    monkeypatch.setattr(scp_host, "REFRESH_SECONDS", 0.02)
    with client_of(app) as client:
        until(lambda: len(looked) > 3)
        assert client.get("/api/core/health").status_code == 200
    assert caplog.text.count("could not be brought up to date (RuntimeError)") == 1
    assert "SECRET" not in caplog.text


def test_a_change_without_a_hosted_listener_starts_none(app: FastAPI, port: int) -> None:
    """An app that is built but not running binds nothing."""
    answered(signed_in(app).patch(f"{DICOM}/settings", json={"enabled": True}))
    assert not listening(port)


def test_a_document_that_can_not_be_completed_does_not_stop_the_server(
    app: FastAPI, port: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    """What it says is served all the same."""
    ae_titles.set_enabled(True)

    def unwritable() -> None:
        raise PermissionError(13, "Permission denied")

    monkeypatch.setattr(service, "ensure_document", unwritable)
    with client_of(app):
        assert listening(port)
