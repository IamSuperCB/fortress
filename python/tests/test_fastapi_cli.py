"""The `serve` and `fastapi` commands."""

import json
import logging
import socket
import stat
from collections.abc import Iterator
from pathlib import Path

import pytest
from typer.testing import CliRunner

from iamsupercb import config, paths
from iamsupercb.errors import StorageError
from iamsupercb.fastapi.auth.methods import ed25519
from iamsupercb.fastapi.server import Server
from solitude.cli import app


@pytest.fixture(autouse=True)
def restore_level() -> Iterator[None]:
    """Put the library's log level back after a command sets it."""
    library = logging.getLogger("iamsupercb")
    before = library.level
    yield
    library.setLevel(before)


def run(*args: str) -> str:
    """A command that must succeed."""
    result = CliRunner().invoke(app, list(args))
    assert result.exit_code == 0, result.stderr or result.exception
    return result.stdout


def refused(*args: str) -> str:
    """A command that must fail with one line."""
    result = CliRunner().invoke(app, list(args))
    assert result.exit_code == 1, result.output
    assert result.stderr.strip().count("\n") == 0, result.stderr
    return result.stderr


def registry() -> ed25519.KeyRegistry:
    """Solitude's registered keys."""
    paths.use_app("solitude")
    return ed25519.KeyRegistry()


def test_settings() -> None:
    """They are shown, with secrets hidden."""
    assert json.loads(run("fastapi", "settings"))["port"] == 8000
    shown = json.loads(run("fastapi", "auth", "settings"))
    stored = config.load_config("fastapi_auth", paths.CORE)
    assert shown["os_user_enabled"] is True
    assert stored["jwt_secret_key"] not in json.dumps(shown)


def test_generate_a_key(tmp_path: Path) -> None:
    """The private half goes to a file only its owner reads; the public half is registered."""
    out = tmp_path / "key.pem"
    output = run("fastapi", "auth", "keys", "generate", "--out", str(out), "--label", "laptop")
    assert stat.S_IMODE(out.stat().st_mode) == 0o600
    assert "PRIVATE KEY" in out.read_text()
    assert "PRIVATE KEY" not in output
    key_id = next(iter(registry().entries()))
    assert run("fastapi", "auth", "keys", "list") == f"{key_id}  laptop\n"
    assert key_id in output


def test_generate_does_not_overwrite(tmp_path: Path) -> None:
    """An existing file is kept, and no key is registered."""
    out = tmp_path / "key.pem"
    out.write_text("keep me")
    assert "exists already" in refused("fastapi", "auth", "keys", "generate", "--out", str(out))
    assert out.read_text() == "keep me"
    assert registry().entries() == {}


def test_no_stray_private_key(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A key that could not be registered is not left behind."""

    def fail(self: object, *args: object) -> str:
        raise StorageError("the keys could not be changed")

    monkeypatch.setattr(ed25519.KeyRegistry, "add", fail)
    out = tmp_path / "key.pem"
    refused("fastapi", "auth", "keys", "generate", "--out", str(out))
    assert not out.exists()


def test_add_and_remove_a_key(tmp_path: Path) -> None:
    """A public key made elsewhere can sign in until it is removed."""
    _, public = ed25519.generate_keypair()
    file = tmp_path / "key.pub"
    file.write_text(public)
    key_id = run("fastapi", "auth", "keys", "add", str(file)).split()[-1]
    assert run("fastapi", "auth", "keys", "list") == f"{key_id}\n"
    assert registry().entries()[key_id]["public_key"] == public
    run("fastapi", "auth", "keys", "remove", key_id)
    assert run("fastapi", "auth", "keys", "list") == ""
    assert "no key" in refused("fastapi", "auth", "keys", "remove", key_id)
    assert "can't be read" in refused("fastapi", "auth", "keys", "add", str(tmp_path / "none"))


@pytest.mark.parametrize("missing", ["tls_certfile", "tls_keyfile"])
def test_serve_needs_its_tls_files(tmp_path: Path, missing: str) -> None:
    """A path that leads nowhere is named."""
    present = tmp_path / "present.pem"
    present.write_text("x")
    paths.use_app("solitude")
    values = {"tls_certfile": str(present), "tls_keyfile": str(present), missing: "gone.pem"}
    config.save_config("fastapi", values, paths.CORE)
    assert refused("serve") == f"{missing} not found: gone.pem\n"


def test_serve_with_a_tls_file_that_can_not_be_reached(tmp_path: Path) -> None:
    """One line, not a traceback."""
    closed = tmp_path / "closed"
    closed.mkdir()
    file = closed / "server.pem"
    file.write_text("x")
    paths.use_app("solitude")
    values = {"tls_certfile": str(file), "tls_keyfile": str(file)}
    config.save_config("fastapi", values, paths.CORE)
    closed.chmod(0)
    try:
        said = refused("serve")
    finally:
        closed.chmod(0o700)
    assert said == f"tls_certfile not found: {file}\n"


def test_serve_refuses_bad_tls_files(tmp_path: Path) -> None:
    """One line, not a traceback."""
    bad = tmp_path / "bad.pem"
    bad.write_text("not a certificate")
    paths.use_app("solitude")
    values = {"tls_certfile": str(bad), "tls_keyfile": str(bad), "port": free_port()}
    config.save_config("fastapi", values, paths.CORE)
    result = CliRunner().invoke(app, ["serve"])
    assert result.exit_code == 1
    assert result.stderr.splitlines()[-1] == "the TLS certificate or key can't be loaded"


def free_port() -> int:
    """A port nobody is listening on."""
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def test_serve_refuses_a_busy_port() -> None:
    """Another server is already there."""
    with socket.socket() as busy:
        busy.bind(("127.0.0.1", 0))
        busy.listen()
        paths.use_app("solitude")
        config.save_config("fastapi", {"port": busy.getsockname()[1]}, paths.CORE)
        result = CliRunner().invoke(app, ["serve"])
    assert result.exit_code == 1
    assert "is not available" in result.stderr


@pytest.mark.parametrize("started", [True, False])
def test_serve_warns_and_reports_how_it_went(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture, started: bool
) -> None:
    """An open server without TLS or any way in is warned about; one that never starts exits 3."""

    def pretend(self: Server) -> None:
        self.started = started

    monkeypatch.setattr(Server, "run", pretend)
    paths.use_app("solitude")
    config.save_config("fastapi", {"host": "0.0.0.0", "port": free_port()}, paths.CORE)
    off = {"jwt_secret_key": "s" * 64, "os_user_enabled": False, "ed25519_enabled": False}
    config.save_config("fastapi_auth", off, paths.CORE)
    result = CliRunner().invoke(app, ["serve"])
    assert result.exit_code == (0 if started else 3)
    assert "travel in clear text" in caplog.text
    assert "no sign-in method is usable" in caplog.text
