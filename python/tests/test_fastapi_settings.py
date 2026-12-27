"""The server's and the sign-in's settings."""

import json
import stat

import pytest

from iamsupercb import config, documents, paths
from iamsupercb.errors import ConfigInvalidError
from iamsupercb.fastapi.auth.settings import load_auth_settings
from iamsupercb.fastapi.settings import (
    is_loopback,
    load_fastapi_settings,
    peek_fastapi_settings,
)


@pytest.mark.parametrize(("app", "port"), [("solitude", 8000), ("multitude", 8001)])
def test_defaults(app: str, port: int) -> None:
    """A new server listens to this machine only, on the app's own port."""
    paths.use_app(app)
    settings = load_fastapi_settings()
    assert (settings.host, settings.port, settings.log_level) == ("127.0.0.1", port, "info")
    assert (settings.tls_certfile, settings.tls_keyfile, settings.spa_dist_dir) == ("", "", "")


def test_the_environment_is_read_once(app_root, monkeypatch: pytest.MonkeyPatch) -> None:
    """After that the document decides."""
    monkeypatch.setenv("IAMSUPERCB_FASTAPI_HOST", "0.0.0.0")
    monkeypatch.setenv("IAMSUPERCB_FASTAPI_PORT", "9000")
    assert peek_fastapi_settings().port == 9000
    assert config.config_names(paths.CORE) == []
    assert load_fastapi_settings().port == 9000
    monkeypatch.setenv("IAMSUPERCB_FASTAPI_PORT", "9001")
    assert load_fastapi_settings().port == 9000
    assert peek_fastapi_settings().host == "0.0.0.0"


def test_a_saved_document_is_loaded(app_root) -> None:
    """What the file says is what the server does."""
    value = {"port": 8123, "tls_certfile": "c", "tls_keyfile": "k"}
    config.save_config("fastapi", value, paths.CORE)
    assert load_fastapi_settings().port == 8123


@pytest.mark.parametrize(
    ("value", "message"),
    [
        ({"tls_certfile": "c.pem"}, "go together"),
        ({"tls_keyfile": "k.pem"}, "go together"),
        ({"hots": "x"}, "hots"),
        ({"port": 70000}, "port"),
        ({"log_level": "loud"}, "log_level"),
    ],
)
def test_a_document_that_does_not_fit(app_root, value: dict, message: str) -> None:
    """The message names the field."""
    config.save_config("fastapi", value, paths.CORE)
    with pytest.raises(ConfigInvalidError, match=message):
        load_fastapi_settings()


@pytest.mark.parametrize(
    ("host", "loopback"),
    [
        ("127.0.0.1", True),
        ("127.8.8.8", True),
        ("::1", True),
        ("LocalHost", True),
        ("0.0.0.0", False),
        ("::", False),
        ("192.168.1.5", False),
        ("box.example", False),
    ],
)
def test_loopback(host: str, loopback: bool) -> None:
    """Only this machine's own addresses count."""
    assert is_loopback(host) is loopback


def test_a_new_signing_secret(app_root, monkeypatch: pytest.MonkeyPatch) -> None:
    """It is random, long, kept to its owner, never shown and never taken from the environment."""
    monkeypatch.setenv("IAMSUPERCB_FASTAPI_AUTH_JWT_SECRET_KEY", "a" * 64)
    secret = load_auth_settings().jwt_secret_key.get_secret_value()
    assert secret != "a" * 64 and len(secret) >= 64
    assert load_auth_settings().jwt_secret_key.get_secret_value() == secret
    path = config.config_path("fastapi_auth", paths.CORE)
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    shown = json.dumps(documents.shown_document("fastapi_auth", paths.CORE))
    assert secret not in shown


def test_sign_in_choices_from_the_environment(app_root, monkeypatch: pytest.MonkeyPatch) -> None:
    """Lists can be written with commas."""
    for name, value in {
        "OS_USER_ENABLED": "false",
        "MSAL_ENABLED": "true",
        "MSAL_CLIENT_ID": "client",
        "MSAL_TENANT_ID": "tenant",
        "MSAL_CLIENT_SECRET": "microsoft-secret",
        "MSAL_ALLOWED_USERS": "a@example.com, b@example.com",
    }.items():
        monkeypatch.setenv(f"IAMSUPERCB_FASTAPI_AUTH_{name}", value)
    settings = load_auth_settings()
    assert (settings.os_user_enabled, settings.msal_enabled) == (False, True)
    assert settings.msal_allowed_users == ["a@example.com", "b@example.com"]
    assert settings.msal_client_secret.get_secret_value() == "microsoft-secret"
    assert "microsoft-secret" not in json.dumps(
        documents.shown_document("fastapi_auth", paths.CORE)
    )


@pytest.mark.parametrize(
    ("value", "message"),
    [
        ({"msal_enabled": True}, "msal_enabled needs"),
        ({"msal_tenant_id": "a/b"}, "msal_tenant_id"),
        ({"jwt_secret_key": "short-one"}, "jwt_secret_key"),
        ({"jwt_algorithm": "none"}, "jwt_algorithm"),
    ],
)
def test_a_sign_in_document_that_does_not_fit(app_root, value: dict, message: str) -> None:
    """The message names the field and never the value."""
    config.save_config("fastapi_auth", {"jwt_secret_key": "s" * 64, **value}, paths.CORE)
    with pytest.raises(ConfigInvalidError, match=message) as failure:
        load_auth_settings()
    assert "short-one" not in str(failure.value)


def test_a_list_as_json_from_the_environment(app_root, monkeypatch: pytest.MonkeyPatch) -> None:
    """A JSON array works, a broken one is named and a bad value is not repeated."""
    monkeypatch.setenv("IAMSUPERCB_FASTAPI_AUTH_MSAL_SCOPES", '["User.Read"]')
    assert load_auth_settings().msal_scopes == ["User.Read"]
    config.config_path("fastapi_auth", paths.CORE).unlink()
    monkeypatch.setenv("IAMSUPERCB_FASTAPI_AUTH_MSAL_SCOPES", "[broken")
    with pytest.raises(ConfigInvalidError, match="MSAL_SCOPES is not a JSON list"):
        load_auth_settings()
    monkeypatch.delenv("IAMSUPERCB_FASTAPI_AUTH_MSAL_SCOPES")
    monkeypatch.setenv("IAMSUPERCB_FASTAPI_PORT", "not-a-port")
    with pytest.raises(ConfigInvalidError, match="environment settings are invalid") as failure:
        load_fastapi_settings()
    assert "not-a-port" not in str(failure.value)
