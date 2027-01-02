"""Short-lived values in memory, and used tokens and ended sign-ins on disk."""

import contextlib
import json
import threading
import time
from collections.abc import Callable, Iterator
from pathlib import Path

from iamsupercb.errors import StorageError
from iamsupercb.locks import locked
from iamsupercb.log import get_logger
from iamsupercb.permissions import make_private_dirs, staged

Clock = Callable[[], float]

#: How much all senders together may do or keep, as a multiple of what one may: one who floods or
#: guesses is then stopped before anyone else is.
TOGETHER = 10

#: Marks an ended sign-in in the record. A token's id has no colon.
_ENDED = "ended:"

logger = get_logger(__name__)


class ExpiringStore[T]:
    """Values that are taken once and expire. One owner, such as a client's address, has at most
    `capacity` of them, and all owners together `TOGETHER` times that."""

    def __init__(self, capacity: int = 1000, clock: Clock = time.monotonic) -> None:
        self._capacity = capacity
        self._clock = clock
        self._items: dict[str, tuple[float, T, str]] = {}
        self._lock = threading.Lock()

    def put(self, key: str, value: T, seconds: float, owner: str = "") -> None:
        """Keep a value for a while. With no room, the owner's oldest is dropped, or the oldest
        of all when it is the owners that are too many."""
        with self._lock:
            now = self._clock()
            self._items = {k: item for k, item in self._items.items() if item[0] > now}
            self._items.pop(key, None)
            self._items[key] = (now + seconds, value, owner)
            own = [k for k, item in self._items.items() if item[2] == owner]
            for oldest in own[: -self._capacity]:
                del self._items[oldest]
            while len(self._items) > self._capacity * TOGETHER:
                del self._items[next(iter(self._items))]

    def take(self, key: str) -> T | None:
        """The value, once, if it has not expired."""
        with self._lock:
            expires, value, _ = self._items.pop(key, (0.0, None, ""))
            return value if expires > self._clock() else None

    def __len__(self) -> int:
        return len(self._items)


class SpentTokens:
    """Ids of used refresh tokens and of ended sign-ins, kept in a file while they matter."""

    def __init__(self, path: Path, clock: Clock = time.time) -> None:
        self._path = path
        self._clock = clock

    def _read(self) -> dict[str, float]:
        """The ids on record."""
        try:
            return json.loads(self._path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return {}
        except (OSError, ValueError) as error:
            # Refuse rather than forget: a used token must not work again.
            raise StorageError(
                f"{self._path.name} can't be read; delete it to reset sign-in sessions"
            ) from error

    @contextlib.contextmanager
    def _record(self) -> Iterator[dict[str, float]]:
        """What is on record, held alone. What the block adds is written back."""
        try:
            make_private_dirs(self._path.parent)
            with locked(self._path.with_suffix(".lock")):
                now = self._clock()
                found = {key: until for key, until in self._read().items() if until > now}
                before = len(found)
                yield found
                if len(found) != before:
                    with staged(self._path, json.dumps(found)) as temp:
                        temp.replace(self._path)
        except OSError as error:
            raise StorageError(
                f"{self._path.name} could not be written: {error.strerror}"
            ) from error

    def spend(self, token_id: str, expires: float, sign_in: str, ends: float, holder: str) -> bool:
        """Record a refresh token as used, and say whether it may be traded for another. One
        that comes back ends its sign-in: someone else may hold what it was first traded for."""
        with self._record() as found:
            # Asked again now that the record is held: once a token expires, so does the record
            # that it was used.
            if _ENDED + sign_in in found or expires <= self._clock():
                return False
            if token_id in found:
                found[_ENDED + sign_in] = ends
                logger.warning("a used refresh token came back: ended that sign-in of %s", holder)
                return False
            found[token_id] = expires
        return True

    def end(self, sign_in: str, ends: float) -> None:
        """Let no token of a sign-in be traded from now on."""
        with self._record() as found:
            found[_ENDED + sign_in] = ends
