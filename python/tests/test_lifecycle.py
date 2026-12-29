"""Starting, watching and stopping."""

import os
import signal
import socket
import threading
from collections.abc import Callable, Iterator

import pytest

from iamsupercb import lifecycle
from iamsupercb.errors import PortUnavailableError


def test_a_free_port() -> None:
    """A port nobody listens on passes."""
    lifecycle.ensure_port_available("127.0.0.1", 0)


def test_a_taken_port() -> None:
    """A port with a listener is refused."""
    with socket.socket() as server:
        server.bind(("127.0.0.1", 0))
        server.listen()
        port = server.getsockname()[1]
        with pytest.raises(PortUnavailableError, match=f"port {port} on 127.0.0.1"):
            lifecycle.ensure_port_available("127.0.0.1", port)


@pytest.mark.parametrize("port", [-1, 65536])
def test_a_port_out_of_range(port: int) -> None:
    """A number that is no port is refused."""
    with pytest.raises(PortUnavailableError, match="between 0 and 65535"):
        lifecycle.ensure_port_available("127.0.0.1", port)


def test_an_unknown_host(monkeypatch: pytest.MonkeyPatch) -> None:
    """A host that doesn't resolve is a readable error."""

    def unknown(*args: object, **kwargs: object) -> None:
        raise socket.gaierror("Name or service not known")

    monkeypatch.setattr(socket, "getaddrinfo", unknown)
    with pytest.raises(PortUnavailableError, match="not a known address"):
        lifecycle.ensure_port_available("nowhere", 1)


def signalled(number: int) -> None:
    """Send this process a signal, which arrives before the next line."""
    os.kill(os.getpid(), number)


@pytest.fixture
def keyboard(monkeypatch: pytest.MonkeyPatch) -> Iterator[Callable[[str], None]]:
    """Standard input as a pipe: call this to type on it. A question that holds everything up is
    answered after a while, so that the test fails instead of hanging."""
    reading, writing = os.pipe()
    stdin = os.fdopen(reading)
    monkeypatch.setattr("sys.stdin", stdin)
    unstick = threading.Timer(5, os.write, (writing, b"y\n"))
    unstick.start()
    yield lambda text: os.write(writing, text.encode())
    unstick.cancel()
    unstick.join()
    os.close(writing)
    stdin.close()


def run(steps: dict[int, Callable[[], object]]) -> int:
    """Run until stopped, doing each step at its tick; how many ticks there were."""
    ticks = 0

    def tick() -> None:
        nonlocal ticks
        ticks += 1
        assert ticks < 20, "it did not stop"
        steps.get(ticks, lambda: None)()

    lifecycle.run_until_stopped("it", tick, 0.01)
    return ticks


def test_it_ticks_until_sigterm(
    keyboard: Callable[[str], None], capsys: pytest.CaptureFixture
) -> None:
    """Without asking, and the handlers are put back."""
    before = [signal.getsignal(number) for number in (signal.SIGINT, signal.SIGTERM)]
    assert run({3: lambda: signalled(signal.SIGTERM)}) == 3
    assert capsys.readouterr().out == ""
    assert [signal.getsignal(number) for number in (signal.SIGINT, signal.SIGTERM)] == before


@pytest.mark.parametrize(
    ("answer", "ticks"), [("", 1), ("y", 1), ("what", 1), ("n", 4), (" NO ", 4)]
)
def test_only_a_no_keeps_it_running(
    keyboard: Callable[[str], None], capsys: pytest.CaptureFixture, answer: str, ticks: int
) -> None:
    """Ctrl+C asks first."""

    def interrupt() -> None:
        signalled(signal.SIGINT)
        keyboard(answer + "\n")

    assert run({1: interrupt, 4: lambda: signalled(signal.SIGTERM)}) == ticks
    assert capsys.readouterr().out == "Stop it? [Y/n] "


def test_a_no_is_followed_by_a_new_question(
    keyboard: Callable[[str], None], capsys: pytest.CaptureFixture
) -> None:
    """At the next Ctrl+C."""

    def interrupt(answer: str) -> None:
        signalled(signal.SIGINT)
        keyboard(answer)

    assert run({1: lambda: interrupt("n\n"), 3: lambda: interrupt("y\n")}) == 3
    assert capsys.readouterr().out == "Stop it? [Y/n] " * 2


@pytest.mark.parametrize("number", [signal.SIGINT, signal.SIGTERM])
def test_it_ticks_while_the_question_is_open(keyboard: Callable[[str], None], number: int) -> None:
    """So that a change of settings is followed. A second signal ends it."""
    steps = {1: lambda: signalled(signal.SIGINT), 5: lambda: signalled(number)}
    assert run(steps) == 5


@pytest.mark.parametrize("stdin", ["none", "ended"])
def test_no_way_to_answer_is_a_yes(monkeypatch: pytest.MonkeyPatch, stdin: str) -> None:
    """A closed input, or none at all."""
    reading, writing = os.pipe()
    os.close(writing)
    with os.fdopen(reading) as ended:
        monkeypatch.setattr("sys.stdin", None if stdin == "none" else ended)
        assert run({1: lambda: signalled(signal.SIGINT)}) == 1


def test_in_the_background_ctrl_c_stops_without_asking(
    keyboard: Callable[[str], None],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture,
) -> None:
    """Reading a terminal that another job has would stop the process until that job ends."""
    monkeypatch.setattr(os, "tcgetpgrp", lambda number: os.getpgrp() + 1)
    assert run({1: lambda: signalled(signal.SIGINT)}) == 1
    assert capsys.readouterr().out == ""
