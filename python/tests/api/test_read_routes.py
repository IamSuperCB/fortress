"""Who may call each route, and what the read-only ones never say."""

import re
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from vendors.launcher_helpers import KEY_B64

from api.webapp import AUTH, make_app, signed_in
from iamsupercb import config, osinfo, paths, profiles
from iamsupercb.fastapi.auth.methods import os_user
from iamsupercb.fastapi.auth.principal import Principal

#: The only routes that need no session.
OPEN = re.compile(
    r"^/api/(core/(health|auth/methods(/.*)?|auth/tokens/(exchange|refresh|logout))"
    r"|profiles/\{profile\}/vendors/sectra/unseal)$"
)
#: Every route, by address and methods, and who may call it in a shared app. A notes location is
#: listed twice: the core, and a registered folder. A new route has to be put in one of the two.
OWNERS = {
    "/api/core/settings": "GET",
    "/api/core/paths": "GET",
    "/api/core/config": "GET",
    "/api/core/config/{name}": "GET",
    "/api/core/notes/external:work/files": "GET",
    "/api/core/notes/external:work/note": "DELETE GET POST PUT",
    "/api/core/notes/external:work/visibility": "POST",
    "/api/core/notes/external:work/checkout": "POST",
    "/api/core/notes/external:work/checkin": "POST",
    "/api/core/notes/external:work/image": "GET POST",
    "/api/core/dicom/scp": "GET",
    "/api/core/dicom/scp/settings": "GET PATCH",
    "/api/core/dicom/scp/ae-titles": "GET POST",
    "/api/core/dicom/scp/ae-titles/{ae_title}": "DELETE GET PUT",
    "/api/core/dicom/scp/ae-titles/{ae_title}/callers": "DELETE POST",
    "/api/core/dicom/scp/ae-titles/{ae_title}/allow-any-caller": "PUT",
    "/api/core/dicom/scp/ae-titles/{ae_title}/destinations": "DELETE POST",
    "/api/profiles/{profile}/paths": "GET",
    "/api/profiles/{profile}/config": "GET",
    "/api/profiles/{profile}/config/{name}": "GET",
    "/api/profiles/{profile}/informatics/studies/search": "POST",
    "/api/profiles/{profile}/informatics/studies/retrieve": "POST",
    "/api/profiles/{profile}/dicom/archive/studies/search": "POST",
    "/api/profiles/{profile}/dicom/archive/studies/{study_uid}": "DELETE GET",
    "/api/profiles/{profile}/dicom/archive/studies/{study_uid}/series/{series_uid}": "DELETE GET",
    "/api/profiles/{profile}/dicom/archive/studies/{study_uid}/zip": "GET",
    "/api/profiles/{profile}/dicom/archive/studies/{study_uid}/series/{series_uid}/zip": "GET",
    "/api/profiles/{profile}/dicom/archive/instances/{instance_uid}": "DELETE GET",
    "/api/profiles/{profile}/dicom/archive/instances/{instance_uid}/tags": "GET",
    "/api/profiles/{profile}/dicom/archive/instances/{instance_uid}/image": "GET",
    "/api/profiles/{profile}/dicom/archive/instances/{instance_uid}/file": "GET",
    "/api/profiles/{profile}/dicom/archive/transfer": "POST",
}
#: What everyone signed in may call, as themselves, and what needs no session.
EVERYONES = {
    "/api/core/health": "GET",
    "/api/core/auth/methods": "GET",
    "/api/core/auth/methods/os_user/token": "POST",
    "/api/core/auth/methods/ed25519/challenge": "POST",
    "/api/core/auth/methods/ed25519/token": "POST",
    "/api/core/auth/methods/msal/login": "GET",
    "/api/core/auth/methods/msal/callback": "GET",
    "/api/core/auth/tokens/exchange": "POST",
    "/api/core/auth/tokens/refresh": "POST",
    "/api/core/auth/tokens/logout": "POST",
    "/api/core/auth/principal": "GET",
    "/api/core/osinfo": "GET",
    "/api/core/notes": "GET",
    "/api/core/notes/core/files": "GET",
    "/api/core/notes/core/note": "DELETE GET POST PUT",
    "/api/core/notes/core/visibility": "POST",
    "/api/core/notes/core/checkout": "POST",
    "/api/core/notes/core/checkin": "POST",
    "/api/core/notes/core/image": "GET POST",
    "/api/profiles": "GET",
    "/api/profiles/{profile}/notes/files": "GET",
    "/api/profiles/{profile}/notes/note": "DELETE GET POST PUT",
    "/api/profiles/{profile}/notes/visibility": "POST",
    "/api/profiles/{profile}/notes/checkout": "POST",
    "/api/profiles/{profile}/notes/checkin": "POST",
    "/api/profiles/{profile}/notes/image": "GET POST",
    "/api/profiles/{profile}/informatics/settings": "GET",
    "/api/profiles/{profile}/informatics/status": "GET",
    "/api/profiles/{profile}/informatics/worklists": "GET POST",
    "/api/profiles/{profile}/informatics/worklists/{worklist_id}": "DELETE",
    "/api/profiles/{profile}/informatics/worklists/{worklist_id}/studies": "POST",
    "/api/profiles/{profile}/informatics/worklists/{worklist_id}/studies/{study_id}": "DELETE",
    "/api/profiles/{profile}/informatics/teaching": "GET POST",
    "/api/profiles/{profile}/informatics/teaching/options": "GET",
    "/api/profiles/{profile}/informatics/teaching/{file_id}": "DELETE",
    "/api/profiles/{profile}/informatics/teaching/{file_id}/cases": "POST",
    "/api/profiles/{profile}/informatics/teaching/{file_id}/cases/{case_id}": "DELETE PUT",
    "/api/profiles/{profile}/home": "GET",
    "/api/profiles/{profile}/home/{vendor}": "GET",
    "/api/profiles/{profile}/home/{vendor}/rooms/{room_id}": "PUT",
    "/api/profiles/{profile}/home/{vendor}/zones/{zone_id}": "PUT",
    "/api/profiles/{profile}/home/{vendor}/lights/{light_id}": "PUT",
    "/api/profiles/{profile}/home/{vendor}/scenes/{scene_id}/recall": "POST",
    "/api/profiles/{profile}/home/{vendor}/fans/{fan_id}": "PUT",
    "/api/profiles/{profile}/home/{vendor}/shades/{shade_id}": "PUT",
    "/api/profiles/{profile}/home/{vendor}/shades/{shade_id}/stop": "POST",
    "/api/profiles/{profile}/vendors": "GET",
    "/api/profiles/{profile}/vendors/lutron/caseta/settings": "GET",
    "/api/profiles/{profile}/vendors/lutron/caseta/status": "GET",
    "/api/profiles/{profile}/vendors/philips/hue/settings": "GET",
    "/api/profiles/{profile}/vendors/philips/hue/status": "GET",
    "/api/profiles/{profile}/vendors/sectra/settings": "GET",
    "/api/profiles/{profile}/vendors/sectra/status": "GET",
    "/api/profiles/{profile}/vendors/sectra/launch": "POST",
    "/api/profiles/{profile}/vendors/sectra/validate": "POST",
    "/api/profiles/{profile}/vendors/sectra/unseal": "GET",
}
NOT_YOURS = {"detail": "Only the server's own account can see this."}
#: Written into documents and settings, and never to be read back.
SECRETS = ["pw-in-a-field", "pw-in-a-url", "pw-as-a-key", "pw-nested", "microsoft-secret", "s" * 64]
HUE_KEY = "hue-key-in-a-document"
CASETA_KEY = "caseta-key-in-a-document"
SECRETS += [KEY_B64, HUE_KEY, CASETA_KEY]


KEY_HOLDER = Principal("ed25519:abc", "ed25519", "laptop")
MICROSOFT_USER = Principal("msal:1234", "msal", "Ann")


def fill_documents() -> None:
    """A secret of every shape in core and profile documents, and a server path."""
    secrets = {
        "password": "pw-in-a-field",
        "url": "smtp://me:pw-in-a-url@mail.example",
        "api_key": "pw-as-a-key",
        "nested": [{"token": "pw-nested"}],
        "tls_cafile": str(paths.app_root() / "ca.pem"),
    }
    config.save_config("mine", secrets, paths.CORE)
    config.save_config("mine", secrets)
    # So that the routes which check a connection answer, with nothing listening where they look.
    config.save_config("informatics", {"port": 1, "timeout": 2})
    config.save_config("vendors", {"enabled": ["sectra", "philips", "lutron"]})
    bridge = {"host": "127.0.0.1", "port": 1, "timeout": 2, "certificate_sha256": "a" * 64}
    config.save_config("vendor_philips_hue", {**bridge, "application_key": HUE_KEY})
    hub = {"host": "127.0.0.1", "port": 1, "timeout": 2, "certificate": "c", "hub_ca": "c"}
    config.save_config("vendor_lutron_caseta", {**hub, "private_key": CASETA_KEY})
    config.save_config("vendor_sectra", {"port": 1, "timeout": 2, "launch_shared_secret": KEY_B64})


def listed(table: dict[str, str]) -> set[tuple[str, str]]:
    """A table as `(method, address)`, one for each."""
    return {(method, path) for path, methods in table.items() for method in methods.split()}


def filled(path: str) -> str:
    """An address with something in each gap."""
    return (
        path.replace("{profile}", "default")
        .replace("{vendor}", "philips")
        .translate(str.maketrans("", "", "{}"))
    )


def readable(app: FastAPI) -> list[str]:
    """Every address that can be read, with a real name in each gap."""
    found = []
    for path, methods in app.openapi()["paths"].items():
        # A note or picture needs a name, a part of an archive its UID, and a sealed query must
        # be given: `test_note_routes`, `test_dicom_archive_routes` and `test_sectra_launch_routes`
        # cover those.
        named = path.endswith(("/note", "/image", "/unseal")) or "_uid}" in path
        if "get" in methods and "/msal/" not in path and not named:
            path = path.replace("{profile}", "default").replace("{location}", "core")
            path = path.replace("{ae_title}", app.title.upper()).replace("{vendor}", "philips")
            if "{name}" in path:
                core = path.startswith("/api/core/")
                names = config.config_names(paths.CORE if core else "default")
                found += [path.replace("{name}", name) for name in names]
            else:
                found.append(path)
    return found


def test_only_health_and_sign_in_need_no_session(app: FastAPI, client: TestClient) -> None:
    """Every other route refuses, whether or not what it names exists."""
    closed = []
    for path, methods in app.openapi()["paths"].items():
        if OPEN.match(path):
            continue
        address = path.replace("{profile}", "nobody").replace("{name}", "nothing")
        for method in methods:
            response = client.request(method.upper(), address)
            assert response.status_code == 401, address
            assert response.headers["www-authenticate"] == "Bearer"
            closed.append(path)
    assert len(closed) == 91


def test_no_response_holds_a_secret(data_home: Path) -> None:
    """Not in documents, not in settings, whoever asks."""
    app = make_app(msal_client_secret="microsoft-secret")
    fill_documents()
    config.save_config(
        "fastapi_auth",
        {"jwt_secret_key": "s" * 64, "msal_client_secret": "microsoft-secret"},
        paths.CORE,
    )
    owner = signed_in(app)
    addresses = readable(app)
    assert {"/api/core/config/fastapi_auth", "/api/profiles/default/config/mine"} <= set(addresses)
    for address in addresses:
        response = owner.get(address)
        assert response.status_code == 200, (address, response.text)
        assert not [secret for secret in SECRETS if secret in response.text], address


def test_answers_are_not_cached(app: FastAPI) -> None:
    """Nothing read here stays in a browser or a proxy."""
    fill_documents()
    owner = signed_in(app)
    for address in readable(app):
        if address != "/api/core/health":
            assert owner.get(address).headers["cache-control"] == "no-store", address


def test_what_the_process_loaded(app: FastAPI) -> None:
    """The settings the server started with, not what the document says now."""
    owner = signed_in(app)
    config.save_config("fastapi", {"port": 9999}, paths.CORE)
    shown = owner.get("/api/core/settings").json()
    assert shown.keys() == {"fastapi", "fastapi_auth"}
    assert shown["fastapi"]["port"] == 8000
    assert shown["fastapi_auth"]["jwt_secret_key"] == "<redacted>"
    assert shown["fastapi_auth"]["access_expire_minutes"] == 30


def test_the_system_and_the_folders(app: FastAPI, data_home: Path) -> None:
    """What the server runs on and where it keeps things."""
    owner = signed_in(app)
    assert owner.get("/api/core/osinfo").json()["username"] == osinfo.current().username
    root = data_home / "iamsupercb" / "solitude"
    assert owner.get("/api/core/paths").json() == {
        "app_root": str(root),
        "config_dir": str(root / "core" / "config"),
        "ephemeral_dir": str(root / "core" / "ephemeral"),
    }


def test_profiles_and_their_documents(app: FastAPI, data_home: Path) -> None:
    """A profile is found whatever the case of its name, and holds its own documents."""
    profiles.create_profile("Work")
    config.save_config("mine", {"host": "example"}, "Work")
    owner = signed_in(app)
    assert owner.get("/api/profiles").json() == {"names": ["default", "Work"]}
    folder = data_home / "iamsupercb" / "solitude" / "profiles" / "Work"
    assert owner.get("/api/profiles/work/paths").json() == {
        "config_dir": str(folder / "config"),
        "ephemeral_dir": str(folder / "ephemeral"),
    }
    assert owner.get("/api/profiles/work/config").json() == {"names": ["mine"]}
    assert owner.get("/api/profiles/work/config/MINE").json() == {"host": "example"}
    assert owner.get("/api/profiles/default/config").json() == {"names": []}


@pytest.mark.parametrize(
    ("address", "status", "detail"),
    [
        ("/api/core/config/a.json", 422, "Invalid document name."),
        ("/api/core/config/a%20b", 422, "Invalid document name."),
        ("/api/core/config/none", 404, "No such document."),
        ("/api/core/config/broken", 422, "That document can't be read."),
        ("/api/core/config/surrogate", 422, "That document can't be read."),
        ("/api/core/config/huge", 422, "That document can't be read."),
        ("/api/core/config/fastapi", 422, "That document can't be read."),
        ("/api/profiles/default/config/none", 404, "No such document."),
        ("/api/profiles/a.b/config", 422, "Invalid profile name."),
        ("/api/profiles/a%20b/paths", 422, "Invalid profile name."),
        ("/api/profiles/nobody/paths", 404, "No such profile."),
        ("/api/profiles/nobody/config/mine", 404, "No such profile."),
    ],
)
def test_what_cannot_be_read(app: FastAPI, address: str, status: int, detail: str) -> None:
    """A short answer, with no path and nothing from the document."""
    owner = signed_in(app)
    (paths.config_dir(paths.CORE) / "broken.json").write_text('{"password": "pw-in-a-field"')
    config.save_config("fastapi", {"port": "pw-in-a-field"}, paths.CORE)
    (paths.config_dir(paths.CORE) / "surrogate.json").write_text('{"a": "\\ud800"}')
    (paths.config_dir(paths.CORE) / "huge.json").write_text('{"a": ' + "9" * 5000 + "}")
    response = owner.get(address)
    assert (response.status_code, response.json()) == (status, {"detail": detail})


@pytest.mark.parametrize("who", [KEY_HOLDER, MICROSOFT_USER])
def test_only_the_owner_of_a_shared_app(who: Principal) -> None:
    """In multitude, a key or a Microsoft user is not the server's account. Every route is in one
    table, and those of the owner's refuse anyone else before looking for anything."""
    app = make_app("multitude")
    fill_documents()  # so that nothing is looked for anywhere but here
    found = {
        (method.upper(), path.replace("{location}", location))
        for path, methods in app.openapi()["paths"].items()
        for location in (("core", "external:work") if "{location}" in path else ("",))
        for method in methods
    }
    owners, everyones = listed(OWNERS), listed(EVERYONES)
    assert not owners & everyones
    assert not found - owners - everyones, "say who may call these: OWNERS or EVERYONES"
    assert not (owners | everyones) - found, "these are listed and there is no such route"
    client = signed_in(app, who)
    refused = set()
    for method, path in found:
        response = client.request(method, filled(path))
        if response.status_code == 403 and response.json() == NOT_YOURS:
            refused.add((method, path))
    assert refused == owners
    # Refused before the profile is looked for, so nothing is said about whether it is there.
    assert client.get("/api/profiles/nobody/paths").json() == NOT_YOURS


@pytest.mark.parametrize("who", [None, KEY_HOLDER, MICROSOFT_USER])
def test_a_single_user_app_is_open_to_whoever_signs_in(who: Principal | None) -> None:
    """All of them are its one user."""
    app = make_app("solitude")
    fill_documents()
    client = signed_in(app, who)
    for address in readable(app):
        assert client.get(address).status_code == 200, address


def test_the_owner_of_a_shared_app_sees_it_all() -> None:
    """The password of the server's account is the proof."""
    app = make_app("multitude")
    fill_documents()
    owner = signed_in(app)
    for address in readable(app):
        assert owner.get(address).status_code == 200, address


def test_another_user_of_a_shared_app_sees_no_path_or_secret(data_home: Path) -> None:
    """Whatever they ask for."""
    app = make_app("multitude")
    fill_documents()
    other = signed_in(app, MICROSOFT_USER)
    theirs = [filled(path) for method, path in listed(OWNERS) if method == "GET"]
    seen = {address: other.get(address) for address in [*readable(app), *theirs]}
    for address, response in seen.items():
        assert str(data_home) not in response.text, address
        assert not [secret for secret in SECRETS if secret in response.text], address
    allowed = sorted(address for address, response in seen.items() if response.status_code == 200)
    assert allowed == [
        f"{AUTH}/methods",
        f"{AUTH}/principal",
        "/api/core/health",
        "/api/core/notes",
        "/api/core/notes/core/files",
        "/api/core/osinfo",
        "/api/profiles",
        "/api/profiles/default/home",
        "/api/profiles/default/home/philips",
        "/api/profiles/default/informatics/settings",
        "/api/profiles/default/informatics/status",
        "/api/profiles/default/informatics/teaching",
        "/api/profiles/default/informatics/teaching/options",
        "/api/profiles/default/informatics/worklists",
        "/api/profiles/default/notes/files",
        "/api/profiles/default/vendors",
        "/api/profiles/default/vendors/lutron/caseta/settings",
        "/api/profiles/default/vendors/lutron/caseta/status",
        "/api/profiles/default/vendors/philips/hue/settings",
        "/api/profiles/default/vendors/philips/hue/status",
        "/api/profiles/default/vendors/sectra/settings",
        "/api/profiles/default/vendors/sectra/status",
    ]


def test_an_account_without_a_name_owns_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    """There is nobody to be."""
    app = make_app("multitude")
    client = signed_in(app, Principal("os:tester", "os_user", "tester"))
    assert client.get("/api/core/paths").status_code == 200
    monkeypatch.setattr(os_user, "server_account", lambda: None)
    assert client.get("/api/core/paths").status_code == 403


def test_the_documents_are_listed_by_name_only(app: FastAPI) -> None:
    """The list is names, as the command line shows them."""
    fill_documents()
    listed = signed_in(app).get("/api/core/config").json()
    assert listed == {"names": ["mine"]}
