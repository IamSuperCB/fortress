"""Starting, watching and stopping."""

import socket

import pytest

from iamsupercb import lifecycle
from iamsupercb.errors import PortUnavailableError, ServiceDiedError


class Service:
    """A stand-in that stays alive for a set number of checks."""

    name = "listener"

    def __init__(
        self, *answers: bool | type[BaseException], error: Exception | None = None
    ) -> None:
        self.answers = list(answers)
        self.error = error

    def is_alive(self) -> bool:
        """Give the next answer."""
        answer = self.answers.pop(0)
        if isinstance(answer, bool):
            return answer
        raise answer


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


@pytest.mark.parametrize(
    ("answer", "stop"), [("", True), ("y", True), ("what", True), ("n", False), (" NO ", False)]
)
def test_confirm_exit(monkeypatch: pytest.MonkeyPatch, answer: str, stop: bool) -> None:
    """Only a no keeps running."""
    asked = []
    monkeypatch.setattr("builtins.input", lambda prompt: asked.append(prompt) or answer)
    assert lifecycle.confirm_exit("server") is stop
    assert asked == ["Stop server? [Y/n] "]


@pytest.mark.parametrize("error", [EOFError, KeyboardInterrupt, OSError, RuntimeError, ValueError])
def test_confirm_exit_without_a_terminal(
    monkeypatch: pytest.MonkeyPatch, error: type[BaseException]
) -> None:
    """If no answer can be read, stop."""

    def unreadable(prompt: str) -> str:
        raise error

    monkeypatch.setattr("builtins.input", unreadable)
    assert lifecycle.confirm_exit("server") is True


def test_a_service_that_dies() -> None:
    """The error names the service and carries its own error as the cause."""
    cause = OSError("address in use")
    with pytest.raises(ServiceDiedError, match="listener stopped") as raised:
        lifecycle.monitor_until_dead(Service(True, False, error=cause), interval=0)
    assert raised.value.__cause__ is cause


def test_a_service_without_an_error() -> None:
    """A handle that keeps no error still raises."""
    with pytest.raises(ServiceDiedError) as raised:
        lifecycle.monitor_until_dead(Service(False), interval=0)
    assert raised.value.__cause__ is None


def test_nothing_to_watch() -> None:
    """Watching no service is a programming error."""
    with pytest.raises(ValueError):
        lifecycle.monitor_until_dead()


def test_ctrl_c_and_yes_stops(monkeypatch: pytest.MonkeyPatch) -> None:
    """A yes returns."""
    monkeypatch.setattr(lifecycle, "confirm_exit", lambda label: True)
    lifecycle.monitor_until_dead_or_confirm_exit(
        "server", Service(True, KeyboardInterrupt), interval=0
    )


def test_ctrl_c_and_no_carries_on(monkeypatch: pytest.MonkeyPatch) -> None:
    """A no goes back to watching."""
    monkeypatch.setattr(lifecycle, "confirm_exit", lambda label: False)
    with pytest.raises(ServiceDiedError):
        lifecycle.monitor_until_dead_or_confirm_exit(
            "server", Service(KeyboardInterrupt, True, False), interval=0
        )
