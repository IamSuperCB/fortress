"""Signals and the access log."""

import asyncio
import io
import logging
import os
import signal
import sys
from collections.abc import Callable
from pathlib import Path

import pytest
import uvicorn

from iamsupercb import lifecycle
from iamsupercb.fastapi import server


def make() -> server.Server:
    """A server that is not running."""
    return server.Server(uvicorn.Config(app=lambda: None, log_config=None), "the test server")


def questions(monkeypatch: pytest.MonkeyPatch) -> list[Callable[[bool], None]]:
    """The questions that were asked, each to be answered by calling it."""
    asked: list[Callable[[bool], None]] = []

    def ask(loop: object, label: str, decided: Callable[[bool], None]) -> None:
        assert label == "the test server"
        asked.append(decided)

    monkeypatch.setattr(server, "ask_to_exit", ask)
    return asked


def signals(running: server.Server, *numbers: signal.Signals) -> None:
    """Deliver signals while the server's event loop runs, letting it go on after each."""

    async def deliver() -> None:
        for number in numbers:
            running.handle_exit(number, None)
            await asyncio.sleep(0.01)

    asyncio.run(deliver())


@pytest.mark.parametrize("answer", [True, False])
def test_ctrl_c_asks(monkeypatch: pytest.MonkeyPatch, answer: bool) -> None:
    """The answer decides."""
    asked = questions(monkeypatch)
    running = make()
    signals(running, signal.SIGINT)
    [decided] = asked
    assert running.should_exit is False
    decided(answer)
    assert running.should_exit is answer
    assert running.force_exit is False


def test_ctrl_c_asks_again_after_a_no(monkeypatch: pytest.MonkeyPatch) -> None:
    """Each time one is wanted."""
    asked = questions(monkeypatch)
    running = make()
    signals(running, signal.SIGINT)
    asked[0](False)
    signals(running, signal.SIGINT)
    assert (len(asked), running.should_exit) == (2, False)


@pytest.mark.parametrize("second", [signal.SIGINT, signal.SIGTERM])
def test_a_signal_while_asking_means_yes(
    monkeypatch: pytest.MonkeyPatch, second: signal.Signals
) -> None:
    """A no that comes after it changes nothing."""
    asked = questions(monkeypatch)
    running = make()
    signals(running, signal.SIGINT, second)
    assert running.should_exit is True
    assert running.force_exit is False
    asked[0](False)
    assert running.should_exit is True


def test_sigterm_does_not_ask(monkeypatch: pytest.MonkeyPatch) -> None:
    """A service manager can't answer."""
    asked = questions(monkeypatch)
    running = make()
    signals(running, signal.SIGTERM)
    assert (running.should_exit, asked) == (True, [])


def test_ctrl_c_while_stopping_forces_it(monkeypatch: pytest.MonkeyPatch) -> None:
    """For a connection that won't close."""
    asked = questions(monkeypatch)
    running = make()
    running.should_exit = True
    signals(running, signal.SIGINT)
    assert (running.force_exit, asked) == (True, [])


def asked_of(
    monkeypatch: pytest.MonkeyPatch, fileno: Callable[[], int], typed: bytes | None = None
) -> list[bool]:
    """What the question comes to, with this as standard input."""
    stdin = io.StringIO()
    stdin.fileno = fileno  # type: ignore[method-assign]
    monkeypatch.setattr(sys, "stdin", stdin)
    decided: list[bool] = []

    async def ask() -> None:
        lifecycle.ask_to_exit(asyncio.get_running_loop(), "the test server", decided.append)
        await asyncio.sleep(0.02)

    asyncio.run(ask())
    return decided


@pytest.mark.parametrize(
    ("typed", "stop"),
    [(b"n\n", False), (b"NO\n", False), (b"y\n", True), (b"\n", True), (b"", True)],
)
def test_the_answer_is_read_by_the_event_loop(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture, typed: bytes, stop: bool
) -> None:
    """Anything but no is yes, and so is the end of the input."""
    read, write = os.pipe()
    os.write(write, typed)
    os.close(write)
    try:
        assert asked_of(monkeypatch, lambda: read) == [stop]
    finally:
        os.close(read)
    assert capsys.readouterr().out == "Stop the test server? [Y/n] "


def test_a_server_in_the_background_is_not_asked(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
) -> None:
    """Reading the terminal then would stop it when someone next types in that shell."""
    monkeypatch.setattr(os, "tcgetpgrp", lambda number: os.getpgrp() + 1)
    read, write = os.pipe()
    try:
        assert asked_of(monkeypatch, lambda: read) == [True]
    finally:
        os.close(read)
        os.close(write)
    assert capsys.readouterr().out == ""


@pytest.mark.parametrize("name", [os.devnull, "answers.txt"])
def test_an_input_nobody_can_answer_through(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, name: str
) -> None:
    """As when a service is started without a terminal: yes."""
    path = tmp_path / name  # a full path, such as `/dev/null`, stands as it is
    if name != os.devnull:
        path.write_text("n\n")
    with path.open() as found:
        assert asked_of(monkeypatch, found.fileno) == [True]


@pytest.mark.parametrize(
    ("arguments", "expected"),
    [
        (
            ("127.0.0.1:5", "GET", "/a/callback?code=hidden&x=1", "1.1", 303),
            '127.0.0.1:5 - "GET /a/callback HTTP/1.1" 303',
        ),
        (("127.0.0.1:5", "GET", "/plain", "1.1", 200), '127.0.0.1:5 - "GET /plain HTTP/1.1" 200'),
    ],
)
def test_the_access_log_drops_the_query(arguments: tuple, expected: str) -> None:
    """A code in an address is not written down."""
    record = logging.LogRecord(
        "uvicorn.access", logging.INFO, "", 0, '%s - "%s %s HTTP/%s" %d', arguments, None
    )
    server._WithoutQuery().filter(record)
    assert record.getMessage() == expected


@pytest.mark.parametrize(("chosen", "used"), [("trace", "debug"), ("warning", "warning")])
def test_uvicorn_is_never_set_to_trace(app_root, chosen: str, used: str) -> None:
    """Its trace writes whole requests."""
    config = server.server_config(lambda: None, server.FastapiSettings(log_level=chosen))
    assert config.log_level == used
