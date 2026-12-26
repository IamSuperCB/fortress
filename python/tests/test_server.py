"""Signals and the access log."""

import logging
import signal

import pytest
import uvicorn

from iamsupercb.fastapi import server


def make() -> server.Server:
    """A server that is not running."""
    return server.Server(uvicorn.Config(app=lambda: None, log_config=None), "the test server")


def answers(monkeypatch: pytest.MonkeyPatch, answer: object) -> list[str]:
    """Answer the question, or run something while it is open."""
    asked: list[str] = []

    def confirm(label: str) -> bool:
        asked.append(label)
        return answer() if callable(answer) else answer

    monkeypatch.setattr(server, "confirm_exit", confirm)
    return asked


@pytest.mark.parametrize("answer", [True, False])
def test_ctrl_c_asks(monkeypatch: pytest.MonkeyPatch, answer: bool) -> None:
    """The answer decides."""
    asked = answers(monkeypatch, answer)
    running = make()
    running.handle_exit(signal.SIGINT, None)
    assert asked == ["the test server"]
    assert running.should_exit is answer
    assert running.force_exit is False


@pytest.mark.parametrize("second", [signal.SIGINT, signal.SIGTERM])
def test_a_signal_while_asking_means_yes(
    monkeypatch: pytest.MonkeyPatch, second: signal.Signals
) -> None:
    """It ends the open question."""
    running = make()
    answers(monkeypatch, lambda: running.handle_exit(second, None))
    running.handle_exit(signal.SIGINT, None)
    assert running.should_exit is True
    assert running.force_exit is False


def test_sigterm_does_not_ask(monkeypatch: pytest.MonkeyPatch) -> None:
    """A service manager can't answer."""
    asked = answers(monkeypatch, False)
    running = make()
    running.handle_exit(signal.SIGTERM, None)
    assert (running.should_exit, asked) == (True, [])


def test_ctrl_c_while_stopping_forces_it(monkeypatch: pytest.MonkeyPatch) -> None:
    """For a connection that won't close."""
    asked = answers(monkeypatch, False)
    running = make()
    running.should_exit = True
    running.handle_exit(signal.SIGINT, None)
    assert (running.force_exit, asked) == (True, [])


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
