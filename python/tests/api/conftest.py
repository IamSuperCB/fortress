"""An app to call, and a system that accepts one password."""

import sys
import types

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from api.webapp import PASSWORD, client_of, make_app
from iamsupercb.fastapi.auth.methods import os_user


@pytest.fixture(autouse=True)
def passwords(monkeypatch: pytest.MonkeyPatch) -> list[dict]:
    """Stand in for the system's password check, so no test tries a real account."""
    calls: list[dict] = []

    def authenticate(username: str, password: str, **options: object) -> bool:
        calls.append({"username": username, **options})
        return password == PASSWORD

    monkeypatch.setitem(sys.modules, "pam", types.SimpleNamespace(authenticate=authenticate))
    monkeypatch.setattr(os_user, "_missing", lambda: None)
    monkeypatch.setattr(os_user, "server_account", lambda: "tester")
    return calls


@pytest.fixture
def app() -> FastAPI:
    """Solitude's web app."""
    return make_app()


@pytest.fixture
def client(app: FastAPI) -> TestClient:
    """A browser talking to solitude."""
    return client_of(app)
