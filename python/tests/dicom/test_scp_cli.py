"""The `dicom scp` commands, and the listener run in the foreground."""

import json
import logging
import os
import signal
import subprocess
import sys
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest

from dicom.network import associate, free_port, refusal
from dicom.test_scu import Result
from dicom.test_tls import certificate
from iamsupercb import paths, profiles
from iamsupercb.dicom.scp import ae_titles
from iamsupercb.dicom.scp.settings import LOCK_NAME, load_scp_settings

QUESTION = "Stop the solitude DICOM SCP? [Y/n]"


@pytest.fixture(autouse=True)
def app(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """`solitude`, with its log level put back afterwards."""
    library = logging.getLogger("iamsupercb")
    before = library.level
    paths.use_app("solitude")
    monkeypatch.delenv("IAMSUPERCB_PROFILE", raising=False)
    yield
    library.setLevel(before)


def scp(*args: str) -> Result:
    """A `dicom scp` command."""
    return Result("dicom", "scp", *args)


def done(*args: str) -> str:
    """What a command that worked printed."""
    found = scp(*args)
    assert found.code == 0, found.err
    return found.out


def refused(*args: str) -> str:
    """The one line of a command that did not work."""
    found = scp(*args)
    assert (found.code, found.out) == (1, ""), (found.out, found.err)
    assert len(found.err.splitlines()) == 1, found.err
    return found.err


def test_settings_are_shown() -> None:
    """The whole document, made the first time."""
    shown = json.loads(done("settings"))
    assert (shown["enabled"], shown["port"]) == (False, 11112)
    assert list(shown["ae_titles"]) == ["SOLITUDE"]


def test_settings_are_changed() -> None:
    """And what that means for a listener that runs."""
    assert "opens its port again" in done("settings", "set", "--port", "11199", "--host", "::1")
    assert "applies to the next association" in done("settings", "set", "--min-free-mb", "0")
    assert "nothing changed" in done("settings", "set", "--min-free-mb", "0")
    done(
        "settings",
        "set",
        "--timeout",
        "7",
        "--max-pdu-length",
        "0",
        "--maximum-associations",
        "3",
        "--repo-type",
        "filesystem",
        "--transfer-syntax",
        "RLELossless",
        "--no-tls-require-client-cert",
    )
    found = load_scp_settings()
    assert (found.port, found.host, found.min_free_mb, found.timeout) == (11199, "::1", 0, 7)
    assert (found.max_pdu_length, found.maximum_associations, found.repo_type) == (
        0,
        3,
        "filesystem",
    )
    assert found.transfer_syntaxes == ["1.2.840.10008.1.2.5"]
    assert found.tls_require_client_cert is False
    done("settings", "set", "--transfer-syntax", "")
    assert load_scp_settings().transfer_syntaxes == []


@pytest.mark.parametrize(
    ("options", "message"),
    [
        ([], "nothing to change"),
        (["--port", "0"], "port"),
        (["--repo-type", "other"], "repo_type"),
        (["--tls-certfile", "nowhere.pem"], "tls_certfile not found: nowhere.pem"),
    ],
)
def test_settings_that_can_not_be(options: list[str], message: str) -> None:
    """One line, and nothing is written."""
    before = load_scp_settings()
    assert message in refused("settings", "set", *options)
    assert load_scp_settings() == before


def test_tls_files_are_stored_in_full(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A server may run from anywhere."""
    certificate(tmp_path, "server")
    monkeypatch.chdir(tmp_path)
    done("settings", "set", "--tls-certfile", "server.pem", "--tls-keyfile", "server.key")
    found = load_scp_settings()
    assert (found.tls_certfile, found.tls_keyfile) == (
        str(tmp_path / "server.pem"),
        str(tmp_path / "server.key"),
    )


def test_tls_is_turned_off_by_the_certificate_alone(tmp_path: Path) -> None:
    """The key and the authority go with it."""
    certificate(tmp_path, "server")
    pem, key = str(tmp_path / "server.pem"), str(tmp_path / "server.key")
    done("settings", "set", "--tls-certfile", pem, "--tls-keyfile", key, "--tls-cafile", pem)
    done("settings", "set", "--tls-certfile", "")
    found = load_scp_settings()
    assert (found.tls_certfile, found.tls_keyfile, found.tls_cafile) == ("", "", "")


def test_a_tls_file_that_can_not_be_reached(tmp_path: Path) -> None:
    """One line, not a traceback."""
    closed = tmp_path / "closed"
    closed.mkdir()
    (closed / "server.pem").write_text("x")
    closed.chmod(0)
    try:
        said = refused("settings", "set", "--tls-certfile", str(closed / "server.pem"))
    finally:
        closed.chmod(0o700)
    assert "tls_certfile not found" in said


def test_a_lock_that_can_not_be_taken() -> None:
    """One line, without the file's path, and nothing is changed."""
    done("enable")
    lock = paths.core_dirs().ephemeral / LOCK_NAME
    lock.chmod(0)
    try:
        said = refused("disable")
    finally:
        lock.chmod(0o600)
    assert said == "the SCP settings can't be locked: Permission denied\n"
    assert load_scp_settings().enabled


def test_enable_and_disable() -> None:
    """Saying who is locked out."""
    found = scp("enable")
    assert found.code == 0 and "the DICOM SCP is on" in found.out
    assert "no caller is allowed to use SOLITUDE" in found.err
    assert load_scp_settings().enabled
    done("ae", "callers", "add", "SOLITUDE", "CT1")
    assert scp("enable").err == ""
    assert done("disable") == "the DICOM SCP is off\n"
    assert not load_scp_settings().enabled


def test_ae_titles() -> None:
    """Listed, added and removed."""
    profiles.create_profile("Work")
    assert done("ae", "list") == (
        "SOLITUDE  profile=default  no caller, so it refuses everyone  destinations=0\n"
    )
    found = scp("ae", "add", "ARCHIVE", "work", "--transfer-syntax", "RLELossless")
    assert (found.code, found.out) == (0, "added ARCHIVE for profile Work\n")
    assert "no caller is allowed to use" in found.err
    assert load_scp_settings().ae_titles["ARCHIVE"].transfer_syntaxes == ["1.2.840.10008.1.2.5"]
    assert "there is an AE title 'ARCHIVE' already" in refused("ae", "add", "ARCHIVE")
    assert "there is no profile named gone" in refused("ae", "add", "OTHER", "gone")
    assert "without" in refused("ae", "add", "A/B")
    assert done("ae", "remove", "ARCHIVE") == (
        "removed ARCHIVE: what it received stays in profile Work\n"
    )
    assert "there is no AE title 'ARCHIVE'" in refused("ae", "remove", "ARCHIVE")


def test_callers() -> None:
    """Listed, added and removed, or everyone."""
    listed = ("ae", "callers", "list", "SOLITUDE")
    assert done(*listed) == "no caller, so it refuses everyone\n"
    done("ae", "callers", "add", "SOLITUDE", "CT1", "CT2", "--host", "10.0.0.0/24")
    done("ae", "callers", "add", "SOLITUDE", "MR1")
    assert done(*listed) == "CT1  10.0.0.0/24\nCT2  10.0.0.0/24\nMR1  any host\n"
    assert "callers=3" in done("ae", "list")
    assert "remove them first" in refused("ae", "callers", "add", "SOLITUDE", "--allow-any")
    assert "lists no such caller" in refused("ae", "callers", "remove", "SOLITUDE", "CT9")
    assert done("ae", "callers", "remove", "SOLITUDE", "CT1", "CT2", "MR1") == (
        "SOLITUDE: no caller, so it refuses everyone\n"
    )
    assert "may now use" in done("ae", "callers", "add", "SOLITUDE", "--allow-any")
    assert done(*listed) == "any caller\n"
    assert "turn that off first" in refused("ae", "callers", "add", "SOLITUDE", "CT1")
    done("ae", "callers", "remove", "SOLITUDE", "--allow-any")
    assert done(*listed) == "no caller, so it refuses everyone\n"


@pytest.mark.parametrize("action", ["add", "remove"])
@pytest.mark.parametrize(
    "given", [[], ["CT1", "--allow-any"], ["--allow-any", "--host", "10.0.0.1"]]
)
def test_callers_or_everyone(action: str, given: list[str]) -> None:
    """One or the other."""
    assert "name the callers, or give --allow-any alone" in refused(
        "ae", "callers", action, "SOLITUDE", *given
    )


def test_destinations() -> None:
    """Listed, added and removed."""
    listed = ("ae", "destinations", "list", "SOLITUDE")
    assert done(*listed) == ""
    done("ae", "destinations", "add", "SOLITUDE", "WS", "10.0.0.7", "11112")
    done("ae", "destinations", "add", "SOLITUDE", "SAFE", "pacs.example", "2762", "--tls")
    assert done(*listed) == "WS  10.0.0.7:11112\nSAFE  pacs.example:2762  tls\n"
    assert "has that destination already" in refused(
        "ae", "destinations", "add", "SOLITUDE", "WS", "10.0.0.8", "104"
    )
    done("ae", "destinations", "remove", "SOLITUDE", "WS", "SAFE")
    assert "has no such destination" in refused("ae", "destinations", "remove", "SOLITUDE", "WS")


@pytest.mark.parametrize("group", ["callers", "destinations"])
def test_listing_an_ae_title_that_is_not_there(group: str) -> None:
    """One line."""
    assert "there is no AE title 'NONE'" in refused("ae", group, "list", "NONE")


def test_serve_needs_it_on_and_an_ae_title() -> None:
    """It says what to do, and listens nowhere."""
    assert "the DICOM SCP is off: see `solitude dicom scp enable`" in refused("serve")
    ae_titles.set_enabled(True)
    ae_titles.remove_ae_title("SOLITUDE")
    assert "has no AE title" in refused("serve")


def test_serve_on_a_port_that_is_taken(caplog: pytest.LogCaptureFixture) -> None:
    """Exit 1, with the reason."""
    import socket

    with socket.create_server(("127.0.0.1", 0)) as taken:
        ae_titles.change_settings(port=taken.getsockname()[1], enabled=True)
        found = scp("serve")
    assert found.code == 1
    assert "did not start: can't listen on 127.0.0.1:" in caplog.text


class Serving:
    """`solitude dicom scp serve` in its own process."""

    def __init__(self, tmp_path: Path) -> None:
        self.port = free_port()
        ae_titles.change_settings(port=self.port, enabled=True, timeout=5)
        ae_titles.add_callers("SOLITUDE", [{"ae_title": "CT1"}])
        self.output = tmp_path / "serve.log"
        with self.output.open("w") as log:
            self.process = subprocess.Popen(
                [sys.executable, "-m", "solitude", "dicom", "scp", "serve"],
                stdin=subprocess.PIPE,
                stdout=log,
                stderr=subprocess.STDOUT,
                env=dict(os.environ),
                text=True,
                start_new_session=True,
            )
        self.wait_for(lambda: self.answers())

    def answers(self, called: str = "SOLITUDE") -> bool:
        """Whether an association with an AE title is accepted."""
        association = associate(self.port, called=called)
        if not association.is_established:
            return False
        association.release()
        return True

    def wait_for(self, condition: Callable[[], Any], seconds: float = 10) -> None:
        """Give the process a while to get somewhere."""
        deadline = time.monotonic() + seconds
        while not condition():
            assert self.process.poll() is None, self.output.read_text()
            assert time.monotonic() < deadline, self.output.read_text()
            time.sleep(0.05)

    def type(self, line: str) -> None:
        """Answer what it asked."""
        assert self.process.stdin
        self.process.stdin.write(f"{line}\n")
        self.process.stdin.flush()

    def stopped(self) -> tuple[int, str]:
        """How it ended, and everything it wrote."""
        return self.process.wait(timeout=10), self.output.read_text()


@pytest.fixture
def serving(tmp_path: Path) -> Iterator[Serving]:
    """A live listener, stopped afterwards whatever happens."""
    live = Serving(tmp_path)
    try:
        yield live
    finally:
        if live.process.poll() is None:
            live.process.kill()
            live.process.wait()


def test_serve_follows_the_document_and_asks_before_stopping(serving: Serving) -> None:
    """A change arrives within three seconds; Ctrl+C asks."""
    done("ae", "add", "SECOND")
    done("ae", "callers", "add", "SECOND", "CT1")
    # Three seconds, and something for a busy machine.
    serving.wait_for(lambda: serving.answers("SECOND"), seconds=4.5)

    serving.process.send_signal(signal.SIGINT)
    serving.wait_for(lambda: QUESTION in serving.output.read_text())
    serving.type("n")
    time.sleep(0.5)
    assert serving.answers()

    serving.process.send_signal(signal.SIGINT)
    serving.wait_for(lambda: serving.output.read_text().count(QUESTION) == 2)
    serving.type("y")
    code, output = serving.stopped()
    assert code == 0, output
    assert "Traceback" not in output


def test_serve_obeys_sigterm_at_once(serving: Serving) -> None:
    """No question, and what was open is ended."""
    held = associate(serving.port, called="SOLITUDE")
    assert held.is_established
    serving.process.send_signal(signal.SIGTERM)
    code, output = serving.stopped()
    assert code == 0, output
    assert QUESTION not in output and "Traceback" not in output
    assert "aborted: stored 0 instance(s)" in output
    held.join(timeout=5)
    assert held.is_aborted


def test_serve_says_who_is_locked_out(serving: Serving) -> None:
    """It runs, and names the AE title that refuses everyone."""
    done("ae", "add", "SHUT")
    serving.wait_for(lambda: "Calling AE title" in _why(serving.port, "SHUT"), seconds=4.5)


def _why(port: int, called: str) -> str:
    """Why an association was refused, or nothing."""
    association = associate(port, called=called)
    if association.is_established:
        association.release()
        return ""
    return refusal(association)
