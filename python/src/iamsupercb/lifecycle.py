"""Starting, watching and stopping long-running commands."""

import signal
import socket
import time
from collections.abc import Callable
from typing import NoReturn, Protocol

from iamsupercb.errors import PortUnavailableError, ServiceDiedError


class Watched(Protocol):
    """A running service. It may also keep the exception that stopped it in `error`."""

    name: str

    def is_alive(self) -> bool:
        """Whether the service is still running."""
        ...


def ensure_port_available(host: str, port: int) -> None:
    """Check that a port can be listened on at every address of a host."""
    if not 0 <= port <= 65535:
        raise PortUnavailableError(f"port {port} is not between 0 and 65535")
    try:
        found = socket.getaddrinfo(
            host or None, port, type=socket.SOCK_STREAM, flags=socket.AI_PASSIVE
        )
    except (OSError, UnicodeError) as error:
        raise PortUnavailableError(f"{host} is not a known address") from error
    addresses = dict.fromkeys(
        (family, kind, proto, address) for family, kind, proto, _, address in found
    )
    for family, kind, proto, address in addresses:
        try:
            with socket.socket(family, kind, proto) as probe:
                # As the server does, so a port it has just left doesn't count as taken.
                probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                probe.bind(address)
        except OSError as error:
            raise PortUnavailableError(
                f"port {port} on {host or 'all addresses'} is not available: {error.strerror}"
            ) from error


def confirm_exit(label: str) -> bool:
    """Ask whether to stop, taking anything but no, or no way to answer, as yes."""
    try:
        answer = input(f"Stop {label}? [Y/n] ")
    except (EOFError, KeyboardInterrupt, OSError, RuntimeError, ValueError):
        return True
    return answer.strip().lower() not in {"n", "no"}


def run_until_stopped(label: str, tick: Callable[[], None], interval: float) -> None:
    """Call `tick` every `interval` seconds until `SIGTERM`, or Ctrl+C and a yes to stopping.
    For the main thread."""
    interrupted = terminated = asking = False

    # The signal only leaves a note, so that it can't cut `tick` off halfway.
    def note(number: int, frame: object) -> None:
        nonlocal interrupted, terminated
        if number == signal.SIGINT:
            interrupted = True
        else:  # a service manager can't answer a question
            terminated = True
        if asking:
            raise KeyboardInterrupt  # ends the open question

    previous = {number: signal.signal(number, note) for number in (signal.SIGINT, signal.SIGTERM)}
    try:
        due = time.monotonic() + interval
        while not terminated:
            time.sleep(min(0.2, interval))
            if interrupted:
                interrupted, asking = False, True
                try:
                    stop = confirm_exit(label)
                except KeyboardInterrupt:
                    stop = True
                finally:
                    asking = False
                if stop:
                    return
            elif not terminated and time.monotonic() >= due:
                tick()
                due = time.monotonic() + interval
    finally:
        for number, handler in previous.items():
            signal.signal(number, handler)


def monitor_until_dead(*handles: Watched, interval: float = 0.5) -> NoReturn:
    """Wait until a service stops, and raise for it."""
    if not handles:
        raise ValueError("there is nothing to watch")
    while True:
        for handle in handles:
            if not handle.is_alive():
                cause = getattr(handle, "error", None)
                raise ServiceDiedError(f"{handle.name} stopped unexpectedly") from cause
        time.sleep(interval)


def monitor_until_dead_or_confirm_exit(
    label: str, *handles: Watched, interval: float = 0.5
) -> None:
    """Wait until a service stops, or until Ctrl+C and a yes to stopping."""
    while True:
        try:
            monitor_until_dead(*handles, interval=interval)
        except KeyboardInterrupt:
            if confirm_exit(label):
                return
