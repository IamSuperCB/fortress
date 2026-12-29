"""The real MSAL library against a pretend Microsoft, without a network."""

import base64
import json
import threading
import time
from urllib.parse import parse_qs, urlsplit

import msal
import pytest
import requests

from iamsupercb.fastapi.auth.methods.msal import (
    TIMEOUT_SECONDS,
    MicrosoftSignIn,
    MsalError,
    build_client,
)
from iamsupercb.fastapi.auth.settings import AuthSettings

TENANT = "11111111-2222-3333-4444-555555555555"
BASE = f"https://login.microsoftonline.com/{TENANT}"
REDIRECT = "http://localhost:8000/api/core/auth/methods/msal/callback"


def _part(value: dict) -> str:
    """One part of an unsigned token."""
    return base64.urlsafe_b64encode(json.dumps(value).encode()).decode().rstrip("=")


class Answer:
    """An HTTP response."""

    def __init__(self, body: dict) -> None:
        self.status_code = 200
        self.text = json.dumps(body)
        self.headers: dict = {}

    def raise_for_status(self) -> None:
        """It always succeeded."""


class Microsoft:
    """The two addresses the library calls."""

    def __init__(self) -> None:
        self.nonce = ""
        self.sent: list[dict] = []

    def get(self, url: str, **options: object) -> Answer:
        """The directory's description."""
        return Answer(
            {
                "authorization_endpoint": f"{BASE}/oauth2/v2.0/authorize",
                "token_endpoint": f"{BASE}/oauth2/v2.0/token",
                "issuer": f"{BASE}/v2.0",
            }
        )

    def post(self, url: str, data: dict | None = None, **options: object) -> Answer:
        """Tokens for a code."""
        self.sent.append(dict(data or {}))
        now = int(time.time())
        claims = {
            "iss": f"{BASE}/v2.0",
            "aud": "client",
            "sub": "s",
            "oid": "1234",
            "tid": TENANT,
            "name": "Ann",
            "preferred_username": "ann@example.com",
            "nonce": self.nonce,
            "iat": now,
            "exp": now + 600,
        }
        return Answer(
            {
                "token_type": "Bearer",
                "expires_in": 3600,
                "scope": "openid profile",
                "access_token": "microsoft-access",
                "refresh_token": "microsoft-refresh",
                "id_token": f"{_part({'alg': 'none'})}.{_part(claims)}.x",
                "client_info": _part({"uid": "u", "utid": "t"}),
            }
        )

    def close(self) -> None:
        """Nothing is open."""


def settings() -> AuthSettings:
    """Microsoft sign-in, for one user."""
    return AuthSettings(
        jwt_secret_key="s" * 64,
        msal_enabled=True,
        msal_client_id="client",
        msal_tenant_id=TENANT,
        msal_client_secret="secret",
        msal_allowed_users=["1234"],
    )


@pytest.mark.filterwarnings("error::UserWarning")
def test_a_sign_in_through_the_library() -> None:
    """The answer comes back in the address, and none of Microsoft's tokens are kept."""
    microsoft = Microsoft()
    clients: list[msal.ConfidentialClientApplication] = []

    def factory(settings: AuthSettings) -> msal.ConfidentialClientApplication:
        clients.append(build_client(settings, http_client=microsoft))
        return clients[-1]

    sign_in = MicrosoftSignIn(settings(), client_factory=factory)
    address, browser = sign_in.start(REDIRECT)
    query = {name: values[0] for name, values in parse_qs(urlsplit(address).query).items()}
    assert address.startswith(f"{BASE}/oauth2/v2.0/authorize")
    assert (query["response_mode"], query["redirect_uri"]) == ("query", REDIRECT)
    assert "offline_access" not in query["scope"]
    assert query["code_challenge_method"] == "S256"
    microsoft.nonce = query["nonce"]

    who = sign_in.complete({"state": query["state"], "code": "granted"}, browser)
    assert (who.subject, who.display, who.admitted_as) == ("msal:1234", "Ann", "1234")
    assert microsoft.sent[0]["code_verifier"]
    assert "offline_access" not in str(microsoft.sent[0].get("scope"))
    cache = clients[0].token_cache
    for kind in ("AccessToken", "RefreshToken", "IdToken", "Account"):
        assert list(cache.search(kind)) == []

    with pytest.raises(MsalError):
        sign_in.complete({"state": query["state"], "code": "granted"}, browser)


@pytest.mark.parametrize(
    ("sent", "logged"),
    [
        ("access_denied", "access_denied"),
        ("x\nWARNING iamsupercb: signed in: msal:1", "an error that is not a code"),
        ("x" * 65, "an error that is not a code"),
    ],
)
def test_what_a_refusal_in_the_callback_logs(
    sent: str, logged: str, caplog: pytest.LogCaptureFixture
) -> None:
    """The library passes on the address's `error`, which anyone can write."""
    sign_in = MicrosoftSignIn(
        settings(), client_factory=lambda found: build_client(found, http_client=Microsoft())
    )
    address, browser = sign_in.start(REDIRECT)
    [state] = parse_qs(urlsplit(address).query)["state"]
    with pytest.raises(MsalError):
        sign_in.complete({"state": state, "error": sent}, browser)
    assert [record.getMessage() for record in caplog.records] == [
        f"Microsoft sign-in failed: {logged}"
    ]


def test_a_request_to_microsoft_is_not_waited_for_without_end(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The library sets no limit of its own."""
    waits: list[object] = []

    def request(session: object, method: str, url: str, **options: object) -> None:
        waits.append(options.get("timeout"))
        raise requests.ConnectionError("no network")

    monkeypatch.setattr(requests.Session, "request", request)
    with pytest.raises((ValueError, requests.ConnectionError)):
        build_client(settings())
    assert set(waits) == {TIMEOUT_SECONDS}


def test_a_stalled_microsoft_holds_up_one_caller_only(caplog: pytest.LogCaptureFixture) -> None:
    """Whoever else asks while it is being connected to is refused at once."""
    asked, answer = threading.Event(), threading.Event()

    def stalled(found: AuthSettings) -> msal.ConfidentialClientApplication:
        asked.set()
        answer.wait(5)
        return build_client(found, http_client=Microsoft())

    sign_in = MicrosoftSignIn(settings(), client_factory=stalled)
    started: list[tuple[str, str]] = []
    first = threading.Thread(target=lambda: started.append(sign_in.start(REDIRECT)))
    first.start()
    assert asked.wait(5)
    began = time.monotonic()
    with pytest.raises(MsalError):
        sign_in.start(REDIRECT)
    assert time.monotonic() - began < 1
    assert "could not start: still connecting" in caplog.text
    answer.set()
    first.join(timeout=10)
    assert len(started) == 1
    assert sign_in.start(REDIRECT)


def test_a_connection_that_failed_is_tried_again() -> None:
    """Nothing is left held from the attempt."""
    attempts: list[int] = []

    def flaky(found: AuthSettings) -> msal.ConfidentialClientApplication:
        attempts.append(1)
        if len(attempts) == 1:
            raise requests.ConnectionError("no network")
        return build_client(found, http_client=Microsoft())

    sign_in = MicrosoftSignIn(settings(), client_factory=flaky)
    with pytest.raises(MsalError):
        sign_in.start(REDIRECT)
    assert sign_in.start(REDIRECT)
    assert len(attempts) == 2
