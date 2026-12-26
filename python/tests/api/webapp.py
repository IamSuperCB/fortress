"""Building and calling the web app in tests."""

from fastapi import FastAPI
from fastapi.testclient import TestClient

from iamsupercb import paths
from iamsupercb.fastapi.app import create_app
from iamsupercb.fastapi.auth.principal import Principal
from iamsupercb.fastapi.auth.settings import AuthSettings
from iamsupercb.fastapi.settings import FastapiSettings

PASSWORD = "correct-horse-battery"
AUTH = "/api/core/auth"


def auth_settings(**values: object) -> AuthSettings:
    """Sign-in settings with a fixed secret."""
    return AuthSettings(jwt_secret_key="s" * 64, **values)


def make_app(app: str = "solitude", host: str = "127.0.0.1", **auth: object) -> FastAPI:
    """One app's web app."""
    paths.use_app(app)
    return create_app(FastapiSettings(host=host), auth_settings(**auth))


def client_of(app: FastAPI, base_url: str = "http://localhost") -> TestClient:
    """A browser."""
    return TestClient(app, base_url=base_url, follow_redirects=False)


def password_sign_in(client: TestClient) -> dict:
    """Tokens from the right password."""
    response = client.post(f"{AUTH}/methods/os_user/token", json={"password": PASSWORD})
    assert response.status_code == 200, response.text
    return response.json()


def bearer(tokens: dict) -> dict[str, str]:
    """The header that carries the access token."""
    return {"Authorization": f"Bearer {tokens['access_token']}"}


def signed_in(app: FastAPI, principal: Principal | None = None) -> TestClient:
    """A browser with a session, by password unless someone else is named."""
    client = client_of(app)
    if principal is None:
        token = password_sign_in(client)["access_token"]
    else:
        token = app.state.idp.tokens.issue_pair(principal).access_token
    client.headers["Authorization"] = f"Bearer {token}"
    return client
