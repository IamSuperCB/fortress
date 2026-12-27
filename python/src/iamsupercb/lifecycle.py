"""Starting, watching and stopping long-running commands."""

import asyncio
import os
import signal
import socket
import sys
import time
from collections.abc import Callable

from iamsupercb.errors import PortUnavailableError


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


def _question(label: str) -> str:
    """What is asked before stopping."""
    return f"Stop {label}? [Y/n] "


def _means_yes(answer: str) -> bool:
    """Anything but no is taken as yes."""
    return answer.strip().lower() not in {"n", "no"}


def confirm_exit(label: str) -> bool:
    """Ask whether to stop, taking anything but no, or no way to answer, as yes."""
    try:
        answer = input(_question(label))
    except (EOFError, KeyboardInterrupt, OSError, RuntimeError, ValueError):
        return True
    return _means_yes(answer)


def ask_to_exit(
    loop: asyncio.AbstractEventLoop, label: str, decided: Callable[[bool], None]
) -> None:
    """`confirm_exit` for a program that runs on an event loop, which goes on while the question
    is open. `decided` is told the answer."""

    def read() -> None:
        loop.remove_reader(number)
        try:
            answer = os.read(number, 1024).decode(errors="replace")
        except OSError:
            answer = ""  # as for the end of the input
        decided(_means_yes(answer.partition("\n")[0]))

    try:
        print(_question(label), end="", flush=True)
        number = sys.stdin.fileno()
        # Refused for a file and for `/dev/null`, which nobody can answer through.
        loop.add_reader(number, read)
    except (AttributeError, OSError, RuntimeError, ValueError):
        decided(True)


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
