"""Signing in, staying signed in and signing out."""

import time
from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from api.webapp import (
    AUTH,
    PASSWORD,
    auth_settings,
    bearer,
    client_of,
    make_app,
    password_sign_in,
)
from iamsupercb import paths
from iamsupercb.fastapi.app import create_app
from iamsupercb.fastapi.auth.methods import ed25519, os_user
from iamsupercb.fastapi.auth.stores import ExpiringStore
from iamsupercb.fastapi.settings import FastapiSettings


def post(client: TestClient, route: str, **body: object):
    """Call an auth route."""
    return client.post(f"{AUTH}/{route}", json=body)


def test_methods(client: TestClient) -> None:
    """The sign-in page is told what it can offer."""
    response = client.get(f"{AUTH}/methods")
    assert response.headers["cache-control"] == "no-store"
    assert response.json() == [
        {"id": "os_user", "enabled": True, "available": True, "username": "tester", "reason": None},
        {
            "id": "ed25519",
            "enabled": True,
            "available": False,
            "username": None,
            "reason": "No key is registered.",
        },
        {"id": "msal", "enabled": False, "available": False, "username": None, "reason": None},
    ]


def test_a_method_that_is_off_keeps_the_account_name_to_itself() -> None:
    """Nobody needs it."""
    methods = client_of(make_app(os_user_enabled=False)).get(f"{AUTH}/methods").json()
    assert methods[0]["username"] is None


def test_password_sign_in(client: TestClient, passwords: list) -> None:
    """The right password gives tokens that say who is signed in."""
    response = post(client, "methods/os_user/token", password=PASSWORD)
    tokens = response.json()
    assert response.headers["cache-control"] == "no-store"
    assert (tokens["token_type"], tokens["expires_in"]) == ("bearer", 1800)
    who = client.get(f"{AUTH}/principal", headers=bearer(tokens))
    assert who.json() == {"subject": "os:tester", "method": "os_user", "display": "tester"}
    assert passwords == [{"username": "tester", "service": "login", "resetcreds": False}]


def test_wrong_passwords_lock_the_account(client: TestClient, passwords: list) -> None:
    """After five, even the right one has to wait."""
    for _ in range(5):
        response = post(client, "methods/os_user/token", password="wrong")
        assert (response.status_code, response.json()) == (401, {"detail": "Wrong password."})
    response = post(client, "methods/os_user/token", password=PASSWORD)
    assert response.status_code == 429
    assert len(passwords) == 5


def test_password_sign_in_that_cannot_work(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, passwords: list
) -> None:
    """A system without PAM says so."""
    monkeypatch.setattr(os_user, "_missing", lambda: "The PAM library is not installed.")
    assert post(client, "methods/os_user/token", password=PASSWORD).status_code == 503
    assert passwords == []


@pytest.mark.parametrize(
    ("switch", "method", "route"),
    [
        ("os_user_enabled", "post", "methods/os_user/token"),
        ("ed25519_enabled", "post", "methods/ed25519/challenge"),
        ("ed25519_enabled", "post", "methods/ed25519/token"),
        ("msal_enabled", "get", "methods/msal/login"),
        ("msal_enabled", "get", "methods/msal/callback"),
    ],
)
def test_a_method_that_is_off_is_not_there(switch: str, method: str, route: str) -> None:
    """Its routes answer as if they did not exist, whatever is sent."""
    client = client_of(make_app(**{switch: False}))
    response = client.request(method, f"{AUTH}/{route}", json={} if method == "post" else None)
    assert response.status_code == 404


@pytest.mark.parametrize("header", [None, "Bearer nonsense", "Basic dXNlcjpwYXNz", "Bearer "])
def test_no_session(client: TestClient, header: str | None) -> None:
    """A protected route asks for a sign-in."""
    headers = {"Authorization": header} if header else {}
    response = client.get(f"{AUTH}/principal", headers=headers)
    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"
    assert response.json() == {"detail": "Sign in required."}


def test_a_refresh_token_is_not_an_access_token(client: TestClient) -> None:
    """Each does its own job."""
    tokens = password_sign_in(client)
    wrong_way = {"Authorization": f"Bearer {tokens['refresh_token']}"}
    assert client.get(f"{AUTH}/principal", headers=wrong_way).status_code == 401
    assert post(client, "tokens/refresh", refresh_token=tokens["access_token"]).status_code == 401


def test_one_apps_tokens_mean_nothing_to_the_other() -> None:
    """Even signed with the same secret."""
    tokens = password_sign_in(client_of(make_app("solitude")))
    other = client_of(make_app("multitude"))
    assert other.get(f"{AUTH}/principal", headers=bearer(tokens)).status_code == 401
    assert post(other, "tokens/refresh", refresh_token=tokens["refresh_token"]).status_code == 401


def test_a_refresh_token_works_once_even_after_a_restart(client: TestClient) -> None:
    """The used ids are on disk."""
    old = password_sign_in(client)["refresh_token"]
    response = post(client, "tokens/refresh", refresh_token=old)
    new = response.json()
    assert client.get(f"{AUTH}/principal", headers=bearer(new)).status_code == 200
    restarted = client_of(make_app())
    response = post(restarted, "tokens/refresh", refresh_token=old)
    assert (response.status_code, response.json()) == (401, {"detail": "Your session has ended."})
    # Coming back, it ended the sign-in, and that is on disk too.
    again = client_of(make_app())
    assert post(again, "tokens/refresh", refresh_token=new["refresh_token"]).status_code == 401


def test_logout_ends_the_session(client: TestClient) -> None:
    """The refresh token is dead, and saying so again is no error."""
    token = password_sign_in(client)["refresh_token"]
    assert post(client, "tokens/logout", refresh_token=token).status_code == 204
    assert post(client, "tokens/refresh", refresh_token=token).status_code == 401
    assert post(client, "tokens/logout", refresh_token=token).status_code == 204
    assert post(client, "tokens/logout", refresh_token="nonsense").status_code == 204


def test_signing_out_ends_tokens_made_from_the_one_given(client: TestClient) -> None:
    """Someone who renewed with a copy of it is out as well."""
    mine = password_sign_in(client)["refresh_token"]
    theirs = post(client, "tokens/refresh", refresh_token=mine).json()["refresh_token"]
    assert post(client, "tokens/logout", refresh_token=mine).status_code == 204
    assert post(client, "tokens/refresh", refresh_token=theirs).status_code == 401


def test_the_setting_that_limits_a_sign_in(monkeypatch: pytest.MonkeyPatch) -> None:
    """In minutes, 30 days unless set."""
    assert auth_settings().session_expire_minutes == 30 * 24 * 60
    app = make_app(session_expire_minutes=1)
    client = client_of(app)
    tokens = password_sign_in(client)
    assert tokens["expires_in"] <= 60
    later = time.time() + 61
    monkeypatch.setattr(app.state.idp.tokens, "_clock", lambda: later)
    refused = post(client, "tokens/refresh", refresh_token=tokens["refresh_token"])
    assert refused.status_code == 401


def test_switching_a_method_off_ends_its_sessions(client: TestClient) -> None:
    """Nobody renews a session they could no longer start."""
    token = password_sign_in(client)["refresh_token"]
    off = client_of(make_app(os_user_enabled=False))
    assert post(off, "tokens/refresh", refresh_token=token).status_code == 401


def register_key(app: FastAPI) -> tuple[bytes, str]:
    """A new key, registered."""
    private, public = ed25519.generate_keypair()
    return private, app.state.idp.keys.add(public, "laptop")


def signed_challenge(client: TestClient, private: bytes, key_id: str) -> dict[str, str]:
    """A challenge and its signature, as a client makes them."""
    challenge = post(client, "methods/ed25519/challenge", key_id=key_id).json()
    message = ed25519.canonical_challenge(challenge["issuer"], key_id, challenge["nonce"])
    return {
        "challenge_id": challenge["challenge_id"],
        "signature": ed25519.sign_challenge(private, message),
    }


def test_key_sign_in(app: FastAPI, client: TestClient) -> None:
    """A signed challenge gives tokens, once."""
    private, key_id = register_key(app)
    assert client.get(f"{AUTH}/methods").json()[1]["available"] is True
    signed = signed_challenge(client, private, key_id)
    tokens = post(client, "methods/ed25519/token", **signed).json()
    who = client.get(f"{AUTH}/principal", headers=bearer(tokens)).json()
    assert who == {"subject": f"ed25519:{key_id}", "method": "ed25519", "display": "laptop"}
    again = post(client, "methods/ed25519/token", **signed)
    assert (again.status_code, again.json()) == (401, {"detail": "Sign-in failed."})


def test_a_challenge_is_used_up_by_a_bad_signature(app: FastAPI, client: TestClient) -> None:
    """There is one try per challenge."""
    private, key_id = register_key(app)
    other, _ = ed25519.generate_keypair()
    good = signed_challenge(client, private, key_id)
    for signature in (ed25519.sign_challenge(other, b"x"), "not base64"):
        bad = {"challenge_id": good["challenge_id"], "signature": signature}
        assert post(client, "methods/ed25519/token", **bad).status_code == 401
    assert post(client, "methods/ed25519/token", **good).status_code == 401


def test_a_signature_for_another_app_is_refused(app: FastAPI, client: TestClient) -> None:
    """The app's name is part of what is signed."""
    private, key_id = register_key(app)
    challenge = post(client, "methods/ed25519/challenge", key_id=key_id).json()
    message = ed25519.canonical_challenge("iamsupercb:multitude", key_id, challenge["nonce"])
    response = post(
        client,
        "methods/ed25519/token",
        challenge_id=challenge["challenge_id"],
        signature=ed25519.sign_challenge(private, message),
    )
    assert response.status_code == 401


def test_an_unknown_key_gets_a_challenge_like_any_other(client: TestClient) -> None:
    """Asking finds no key ids, and signing gets nowhere."""
    private, _ = ed25519.generate_keypair()
    signed = signed_challenge(client, private, "nobody")
    assert post(client, "methods/ed25519/token", **signed).status_code == 401
    assert post(client, "methods/ed25519/challenge", key_id="../x").status_code == 422


def test_removing_a_key_ends_its_session(app: FastAPI, client: TestClient) -> None:
    """A lost key is out at the next refresh."""
    private, key_id = register_key(app)
    tokens = post(client, "methods/ed25519/token", **signed_challenge(client, private, key_id))
    app.state.idp.keys.remove(key_id)
    response = post(client, "tokens/refresh", refresh_token=tokens.json()["refresh_token"])
    assert response.status_code == 401


class Microsoft:
    """Stands in for Microsoft's client."""

    def __init__(self, **claims: str) -> None:
        self.claims = {"tid": "tenant", "oid": "1234", "preferred_username": "Ann@Example.com"}
        self.claims.update(claims)

    def initiate_auth_code_flow(self, scopes: list, **options: str) -> dict[str, str]:
        address = "https://login.example/authorize?state=abc"
        return {"auth_uri": address, "state": "abc", **options}

    def acquire_token_by_auth_code_flow(self, flow: dict, response: dict) -> dict:
        if response.get("code") != "granted":
            raise ValueError("refused")
        return {"id_token_claims": self.claims}


MSAL = {
    "msal_enabled": True,
    "msal_client_id": "client",
    "msal_tenant_id": "tenant",
    "msal_client_secret": "secret",
    "msal_allowed_users": ["1234"],
}
CALLBACK = f"{AUTH}/methods/msal/callback?state=abc&code=granted"


def microsoft_app(**claims: str) -> FastAPI:
    """An app whose Microsoft is pretend."""
    app = make_app(**MSAL)
    app.state.idp.microsoft.client_factory = lambda settings: Microsoft(**claims)
    return app


def test_microsoft_sign_in() -> None:
    """Off to Microsoft, back with a one-time code, and the code gives tokens once."""
    client = client_of(microsoft_app())
    away = client.get(f"{AUTH}/methods/msal/login")
    assert (away.status_code, away.headers["location"]) == (
        303,
        "https://login.example/authorize?state=abc",
    )
    cookie = away.headers["set-cookie"].lower()
    assert cookie.startswith("iamsupercb_msal_solitude=")
    for part in ("httponly", "samesite=lax", "path=/api/core/auth/methods/msal", "max-age=600"):
        assert part in cookie
    assert "secure" not in cookie

    back = client.get(CALLBACK)
    location = urlsplit(back.headers["location"])
    assert (back.status_code, location.path) == (303, "/")
    assert back.headers["cache-control"] == "no-store"
    cookies = back.headers.get_list("set-cookie")
    assert any(cookie.startswith('iamsupercb_msal_solitude=""') for cookie in cookies)
    bound = next(c.lower() for c in cookies if c.startswith("iamsupercb_code_solitude="))
    for part in ("httponly", "samesite=strict", "path=/api/core/auth/tokens", "max-age=60"):
        assert part in bound
    code = parse_qs(location.query)["code"][0]

    tokens = post(client, "tokens/exchange", code=code).json()
    who = client.get(f"{AUTH}/principal", headers=bearer(tokens)).json()
    assert who == {"subject": "msal:1234", "method": "msal", "display": "Ann@Example.com"}
    assert post(client, "tokens/exchange", code=code).status_code == 401
    assert client.get(CALLBACK).headers["location"] == "/?auth_error=failed"
    response = post(client, "tokens/refresh", refresh_token=tokens["refresh_token"])
    assert response.status_code == 200


@pytest.mark.parametrize(
    ("claim", "admitted"),
    [
        ("oid", True),
        ("upn", True),
        ("preferred_username", False),
        ("email", False),
        ("name", False),
    ],
)
def test_which_claims_can_name_someone_on_the_list(claim: str, admitted: bool) -> None:
    """A `preferred_username` can be renamed or passed to someone else, and an `email` is not
    checked by Microsoft."""
    app = microsoft_app(**{claim: "ann.listed"})
    app.state.idp.settings.msal_allowed_users[:] = ["Ann.Listed"]
    client = client_of(app)
    client.get(f"{AUTH}/methods/msal/login")
    location = client.get(CALLBACK).headers["location"]
    assert location.startswith("/?code=") if admitted else location == "/?auth_error=forbidden"


@pytest.mark.parametrize(
    "listed", [["1234", "ann@corp.test"], ["ann@corp.test", "1234"]], ids=["oid-first", "upn-first"]
)
def test_someone_listed_by_both_claims_is_admitted_by_name(listed: list[str]) -> None:
    """The name is what PACS can be told, so that is what they launch as."""
    app = microsoft_app(upn="ann@corp.test")
    app.state.idp.settings.msal_allowed_users[:] = listed
    client = client_of(app)
    client.get(f"{AUTH}/methods/msal/login")
    code = parse_qs(urlsplit(client.get(CALLBACK).headers["location"]).query)["code"][0]
    tokens = post(client, "tokens/exchange", code=code).json()
    assert app.state.idp.authenticate(tokens["access_token"]).admitted_as == "ann@corp.test"


@pytest.mark.parametrize(("oid", "logged"), [("9999", "9999"), ("x\nFORGED", "unknown")])
def test_a_refusal_says_which_object_id_to_list(
    oid: str, logged: str, caplog: pytest.LogCaptureFixture
) -> None:
    """Whoever runs the app can't know it otherwise."""
    client = client_of(microsoft_app(oid=oid))
    client.get(f"{AUTH}/methods/msal/login")
    client.get(CALLBACK)
    assert f"the account with object ID {logged} is not on msal_allowed_users" in caplog.text


def test_leaving_the_allowed_list_ends_a_microsoft_session() -> None:
    """At the next renewal."""
    app = microsoft_app()
    client = client_of(app)
    client.get(f"{AUTH}/methods/msal/login")
    code = parse_qs(urlsplit(client.get(CALLBACK).headers["location"]).query)["code"][0]
    token = post(client, "tokens/exchange", code=code).json()["refresh_token"]
    app.state.idp.settings.msal_allowed_users.clear()
    assert post(client, "tokens/refresh", refresh_token=token).status_code == 401


def test_a_code_sent_to_someone_else_is_useless() -> None:
    """Whoever opens another person's `/?code=` address is not signed in as that person."""
    app = microsoft_app()
    sender = client_of(app)
    sender.get(f"{AUTH}/methods/msal/login")
    code = parse_qs(urlsplit(sender.get(CALLBACK).headers["location"]).query)["code"][0]
    other = client_of(app)
    response = post(other, "tokens/exchange", code=code)
    assert (response.status_code, response.json()) == (
        401,
        {"detail": "That sign-in code is not valid."},
    )
    # The try used it up.
    assert post(sender, "tokens/exchange", code=code).status_code == 401


def test_another_browser_cannot_finish_a_sign_in() -> None:
    """Someone sent the callback address is not signed in as whoever started it."""
    app = microsoft_app()
    client_of(app).get(f"{AUTH}/methods/msal/login")
    other = client_of(app)
    other.cookies.set("iamsupercb_msal_solitude", "guess", path="/api/core/auth/methods/msal")
    assert other.get(CALLBACK).headers["location"] == "/?auth_error=failed"


@pytest.mark.parametrize(
    ("claims", "error"),
    [
        ({"tid": "another"}, "forbidden"),
        ({"oid": "9999"}, "forbidden"),
        ({"oid": ""}, "failed"),
    ],
)
def test_microsoft_users_who_are_not_let_in(claims: dict, error: str) -> None:
    """The directory and the allowed list both have to agree."""
    client = client_of(microsoft_app(**claims))
    client.get(f"{AUTH}/methods/msal/login")
    assert client.get(CALLBACK).headers["location"] == f"/?auth_error={error}"


def test_microsoft_refusing_is_a_failed_sign_in() -> None:
    """Whatever the reason."""
    client = client_of(microsoft_app())
    client.get(f"{AUTH}/methods/msal/login")
    response = client.get(f"{AUTH}/methods/msal/callback?state=abc&error=access_denied")
    assert response.headers["location"] == "/?auth_error=failed"


def test_microsoft_out_of_reach_is_a_failed_sign_in() -> None:
    """Starting fails the same way."""
    app = make_app(**MSAL)

    def unreachable(settings: object) -> None:
        raise OSError("no network")

    app.state.idp.microsoft.client_factory = unreachable
    response = client_of(app).get(f"{AUTH}/methods/msal/login")
    assert response.headers["location"] == "/?auth_error=failed"
    assert "set-cookie" not in response.headers


def test_sign_in_moves_to_localhost_first() -> None:
    """The cookie has to be set on the host name Microsoft sends the browser back to."""
    client = client_of(microsoft_app(), "http://127.0.0.1:8000")
    response = client.get(f"{AUTH}/methods/msal/login")
    assert response.headers["location"] == "http://localhost:8000/api/core/auth/methods/msal/login"
    assert "set-cookie" not in response.headers


@pytest.mark.parametrize(
    ("server", "auth", "expected"),
    [
        ({"host": "0.0.0.0"}, {}, "http://localhost:8000"),
        ({"host": "fe80::1"}, {}, "http://[fe80::1]:8000"),
        ({"tls_certfile": "c", "tls_keyfile": "k"}, {}, "https://localhost:8000"),
        ({}, {"msal_redirect_uri": "https://app.example/back"}, "https://app.example/back"),
    ],
)
def test_where_microsoft_sends_the_browser_back(server: dict, auth: dict, expected: str) -> None:
    """Built from the server's address unless it is set, and the cookie follows its scheme."""
    paths.use_app("solitude")
    app = create_app(FastapiSettings(**server), auth_settings(**MSAL, **auth))
    app.state.idp.microsoft.client_factory = lambda settings: Microsoft()
    sent: list[str] = []
    start = app.state.idp.microsoft.start
    app.state.idp.microsoft.start = lambda uri, by: (sent.append(uri), start(uri, by))[1]
    host = server.get("host", "127.0.0.1")
    name = "localhost" if host in ("127.0.0.1", "0.0.0.0") else f"[{host}]"
    response = client_of(app, f"http://{name}:8000").get(f"{AUTH}/methods/msal/login")
    if not auth:
        expected += f"{AUTH}/methods/msal/callback"
    assert sent == [expected]
    assert ("secure" in response.headers["set-cookie"].lower()) == expected.startswith("https")


def from_address(app: FastAPI, address: str) -> TestClient:
    """A browser on another machine."""
    return TestClient(app, base_url="http://localhost", follow_redirects=False, client=(address, 1))


def test_wrong_passwords_from_one_address_do_not_lock_another_out(passwords: list) -> None:
    """Anyone who reaches the server could otherwise keep its owner out."""
    app = make_app()
    stranger, owner = from_address(app, "192.0.2.7"), client_of(app)
    for _ in range(5):
        post(stranger, "methods/os_user/token", password="wrong")
    assert post(stranger, "methods/os_user/token", password=PASSWORD).status_code == 429
    assert post(owner, "methods/os_user/token", password=PASSWORD).status_code == 200


def test_a_flood_of_challenges_ends_only_the_senders_own() -> None:
    """The ones others are about to sign stay."""
    app = make_app()
    app.state.idp._challenges = ExpiringStore(capacity=3)
    private, key_id = register_key(app)
    owner, stranger = client_of(app), from_address(app, "192.0.2.7")
    signed = signed_challenge(owner, private, key_id)
    for _ in range(10):
        post(stranger, "methods/ed25519/challenge", key_id=key_id)
    assert post(owner, "methods/ed25519/token", **signed).status_code == 200


def test_a_flood_of_microsoft_sign_ins_ends_only_the_senders_own() -> None:
    """Anyone can start one."""

    class Counting(Microsoft):
        started = 0

        def initiate_auth_code_flow(self, scopes: list, **options: str) -> dict[str, str]:
            self.started += 1
            state = str(self.started)
            return {"auth_uri": f"https://login.example/authorize?state={state}", "state": state}

    app = make_app(**MSAL)
    microsoft = Counting()
    app.state.idp.microsoft.client_factory = lambda settings: microsoft
    app.state.idp.microsoft._flows = ExpiringStore(capacity=3)
    owner, stranger = client_of(app), from_address(app, "192.0.2.7")
    owner.get(f"{AUTH}/methods/msal/login")
    for _ in range(10):
        stranger.get(f"{AUTH}/methods/msal/login")
    back = owner.get(f"{AUTH}/methods/msal/callback?state=1&code=granted")
    assert back.headers["location"].startswith("/?code=")
