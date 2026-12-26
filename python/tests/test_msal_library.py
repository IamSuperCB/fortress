"""The real MSAL library against a pretend Microsoft, without a network."""

import base64
import json
import time
from urllib.parse import parse_qs, urlsplit

import msal
import pytest

from iamsupercb.fastapi.auth.methods.msal import MicrosoftSignIn, MsalError, build_client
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


@pytest.mark.filterwarnings("error::UserWarning")
def test_a_sign_in_through_the_library() -> None:
    """The answer comes back in the address, and none of Microsoft's tokens are kept."""
    microsoft = Microsoft()
    clients: list[msal.ConfidentialClientApplication] = []

    def factory(settings: AuthSettings) -> msal.ConfidentialClientApplication:
        clients.append(build_client(settings, http_client=microsoft))
        return clients[-1]

    settings = AuthSettings(
        jwt_secret_key="s" * 64,
        msal_enabled=True,
        msal_client_id="client",
        msal_tenant_id=TENANT,
        msal_client_secret="secret",
        msal_allowed_users=["ann@example.com"],
    )
    sign_in = MicrosoftSignIn(settings, client_factory=factory)
    address, browser = sign_in.start(REDIRECT)
    query = {name: values[0] for name, values in parse_qs(urlsplit(address).query).items()}
    assert address.startswith(f"{BASE}/oauth2/v2.0/authorize")
    assert (query["response_mode"], query["redirect_uri"]) == ("query", REDIRECT)
    assert "offline_access" not in query["scope"]
    assert query["code_challenge_method"] == "S256"
    microsoft.nonce = query["nonce"]

    who = sign_in.complete({"state": query["state"], "code": "granted"}, browser)
    assert (who.subject, who.display, who.admitted_as) == ("msal:1234", "Ann", "ann@example.com")
    assert microsoft.sent[0]["code_verifier"]
    assert "offline_access" not in str(microsoft.sent[0].get("scope"))
    cache = clients[0].token_cache
    for kind in ("AccessToken", "RefreshToken", "IdToken", "Account"):
        assert list(cache.search(kind)) == []

    with pytest.raises(MsalError):
        sign_in.complete({"state": query["state"], "code": "granted"}, browser)
