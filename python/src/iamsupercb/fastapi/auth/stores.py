"""Short-lived values in memory, and used token ids on disk."""

import json
import threading
import time
from collections.abc import Callable
from pathlib import Path

from iamsupercb.errors import StorageError
from iamsupercb.locks import locked
from iamsupercb.permissions import make_private_dirs, staged

Clock = Callable[[], float]


class ExpiringStore[T]:
    """Values that are taken once and expire, at most `capacity` of them."""

    def __init__(self, capacity: int = 1000, clock: Clock = time.monotonic) -> None:
        self._capacity = capacity
        self._clock = clock
        self._items: dict[str, tuple[float, T]] = {}
        self._lock = threading.Lock()

    def put(self, key: str, value: T, seconds: float) -> None:
        """Keep a value for a while, dropping the oldest if there is no room."""
        with self._lock:
            now = self._clock()
            self._items = {k: item for k, item in self._items.items() if item[0] > now}
            self._items.pop(key, None)
            self._items[key] = (now + seconds, value)
            while len(self._items) > self._capacity:
                del self._items[next(iter(self._items))]

    def take(self, key: str) -> T | None:
        """The value, once, if it has not expired."""
        with self._lock:
            expires, value = self._items.pop(key, (0.0, None))
            return value if expires > self._clock() else None

    def __len__(self) -> int:
        return len(self._items)


class SpentTokens:
    """Ids of used refresh tokens, kept in a file until the tokens would have expired."""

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

    def spend(self, token_id: str, expires: float) -> bool:
        """Record a token as used, and say whether it was unused until now."""
        try:
            make_private_dirs(self._path.parent)
            with locked(self._path.with_suffix(".lock")):
                now = self._clock()
                spent = {key: until for key, until in self._read().items() if until > now}
                if token_id in spent:
                    return False
                spent[token_id] = expires
                with staged(self._path, json.dumps(spent)) as temp:
                    temp.replace(self._path)
        except OSError as error:
            raise StorageError(
                f"{self._path.name} could not be written: {error.strerror}"
            ) from error
        return True
