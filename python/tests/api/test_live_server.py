"""The real `serve` command, in its own process."""

import json
import os
import signal
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from collections.abc import Iterator
from pathlib import Path

import pytest

QUESTION = "Stop the solitude server? [Y/n]"


class Running:
    """A server this test started."""

    def __init__(self, tmp_path: Path) -> None:
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            self.port = probe.getsockname()[1]
        self.output = tmp_path / "server.log"
        dist = tmp_path / "dist"
        dist.mkdir()
        (dist / "index.html").write_text("<!doctype html><title>the UI</title>")
        with self.output.open("w") as log:
            self.process = subprocess.Popen(
                [sys.executable, "-m", "solitude", "serve"],
                stdin=subprocess.PIPE,
                stdout=log,
                stderr=subprocess.STDOUT,
                env=os.environ
                | {
                    "IAMSUPERCB_FASTAPI_PORT": str(self.port),
                    "IAMSUPERCB_FASTAPI_SPA_DIST_DIR": str(dist),
                },
                text=True,
                start_new_session=True,
            )
        self.wait_for(lambda: self.get("/api/core/health")[0] == 200)

    def wait_for(self, done) -> None:
        """Give the server a while to get somewhere."""
        for _ in range(200):
            try:
                if done():
                    return
            except OSError:
                pass
            assert self.process.poll() is None, self.output.read_text()
            time.sleep(0.05)
        raise AssertionError(self.output.read_text())

    def get(self, path: str, data: object = None) -> tuple[int, str]:
        """Call the server, without any proxy the environment names."""
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        request = urllib.request.Request(
            f"http://127.0.0.1:{self.port}{path}",
            data=data,
            headers={"content-type": "application/json"} if data else {},
        )
        try:
            with opener.open(request, timeout=5) as response:
                return response.status, response.read().decode()
        except urllib.error.HTTPError as error:
            return error.code, error.read().decode()

    def stopped(self) -> tuple[int, str]:
        """How it ended, and everything it wrote."""
        return self.process.wait(timeout=10), self.output.read_text()


@pytest.fixture
def running(tmp_path: Path) -> Iterator[Running]:
    """A live server, stopped afterwards whatever happens."""
    server = Running(tmp_path)
    try:
        yield server
    finally:
        if server.process.poll() is None:
            server.process.kill()
            server.process.wait()


def test_a_live_server(running: Running) -> None:
    """It answers, limits bodies sent in pieces, logs no query, and obeys SIGTERM at once."""
    assert json.loads(running.get("/api/core/health")[1])["app"] == "solitude"
    running.get("/api/core/auth/methods/msal/callback?code=do-not-log")
    assert "the UI" in running.get("/?code=do-not-log")[1]

    pieces = (b" " * 1024 * 1024 for _ in range(12))  # no length is declared
    try:
        status = running.get("/api/core/auth/methods/os_user/token", pieces)[0]
    except OSError:
        status = 413  # the server answered and closed while we were still sending
    assert status == 413

    running.process.send_signal(signal.SIGTERM)
    code, output = running.stopped()
    assert code == 0, output
    assert "GET /api/core/auth/methods/msal/callback HTTP/1.1" in output
    assert "do-not-log" not in output
    assert QUESTION not in output
    assert "Traceback" not in output


def test_ctrl_c_asks_before_stopping(running: Running) -> None:
    """No keeps it running; yes stops it cleanly."""
    for answer in ("n\n", "y\n"):
        asked = running.output.read_text().count(QUESTION)
        running.process.send_signal(signal.SIGINT)
        running.wait_for(lambda n=asked: running.output.read_text().count(QUESTION) > n)
        running.process.stdin.write(answer)
        running.process.stdin.flush()
        if answer == "n\n":
            assert running.get("/api/core/health")[0] == 200
    code, output = running.stopped()
    assert code == 0, output
    assert "Traceback" not in output


def test_requests_are_answered_while_it_asks(running: Running) -> None:
    """The question waits for as long as it takes."""
    running.process.send_signal(signal.SIGINT)
    running.wait_for(lambda: QUESTION in running.output.read_text())
    assert running.get("/api/core/health")[0] == 200
    running.process.send_signal(signal.SIGINT)  # asked twice: stop
    code, output = running.stopped()
    assert code == 0, output
    assert "Traceback" not in output


def test_a_dicom_command_reaches_a_live_server(running: Running) -> None:
    """Commands in other processes, and the listener follows within three seconds."""
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]

    def command(*args: str) -> None:
        subprocess.run(
            [sys.executable, "-m", "solitude", "dicom", "scp", *args],
            env=dict(os.environ),
            check=True,
            capture_output=True,
            timeout=30,
        )

    def listening() -> bool:
        with socket.socket() as probe:
            return probe.connect_ex(("127.0.0.1", port)) == 0

    command("settings", "set", "--port", str(port))
    command("enable")
    changed = time.monotonic()
    running.wait_for(listening)
    # Three seconds, and something for a busy machine.
    assert time.monotonic() - changed < 4.5

    command("disable")
    running.wait_for(lambda: not listening())
    running.process.send_signal(signal.SIGTERM)
    code, output = running.stopped()
    assert code == 0, output
