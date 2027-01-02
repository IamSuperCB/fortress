"""One request at a time to each system that is called, with a few waiting and none for long.

Each that waits holds one of the server's threads, so a system that stops answering would otherwise
gather them all, and nothing else would be served.
"""

import contextlib
import threading
from collections import Counter, defaultdict
from collections.abc import Callable, Iterator

#: How many requests may wait for one system.
MAX_WAITING = 8

_guard = threading.Lock()
_locks: defaultdict[tuple[str, int], threading.Lock] = defaultdict(threading.Lock)
_waiting: Counter[tuple[str, int]] = Counter()


@contextlib.contextmanager
def turn(address: tuple[str, int], seconds: float, busy: Callable[[], Exception]) -> Iterator[None]:
    """The system at an address to oneself.

    Raises:
        Exception: what `busy` makes, when `MAX_WAITING` wait for the system already, or it was
            not free in `seconds`.
    """
    with _guard:
        lock = _locks[address]
    if not lock.acquire(blocking=False):
        with _guard:
            if _waiting[address] >= MAX_WAITING:
                raise busy()
            _waiting[address] += 1
        try:
            if not lock.acquire(timeout=seconds):
                raise busy()
        finally:
            with _guard:
                _waiting[address] -= 1
    try:
        yield
    finally:
        lock.release()
