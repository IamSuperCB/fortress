"""Signing in with the password of the account the server runs as."""

import ctypes.util
import threading
import time

from iamsupercb import osinfo
from iamsupercb.errors import CoreError
from iamsupercb.fastapi.auth.principal import MethodInfo, Principal
from iamsupercb.fastapi.auth.stores import TOGETHER, Clock


class LockedOut(CoreError):
    """Too many wrong passwords."""

    def __init__(self) -> None:
        super().__init__("too many attempts")


class LoginLockout:
    """Limits the attempts on the one account: `attempts` from one address in any `seconds`, and
    `TOGETHER` times that from all addresses, so that one who guesses shuts only themselves out."""

    def __init__(self, attempts: int, seconds: float, clock: Clock = time.monotonic) -> None:
        self._attempts = attempts
        self._seconds = seconds
        self._clock = clock
        #: When each attempt that still counts was made, and from where.
        self._recent: list[tuple[float, str]] = []
        self._lock = threading.Lock()

    def begin(self, address: str = "") -> None:
        """Count an attempt before it is tried, so that parallel ones can't slip through."""
        with self._lock:
            now = self._clock()
            self._recent = [each for each in self._recent if now - each[0] < self._seconds]
            own = sum(1 for _, other in self._recent if other == address)
            if own >= self._attempts or len(self._recent) >= self._attempts * TOGETHER:
                raise LockedOut
            self._recent.append((now, address))

    def succeeded(self, address: str = "") -> None:
        """Forget what came from the address."""
        with self._lock:
            self._recent = [each for each in self._recent if each[1] != address]


def server_account() -> str | None:
    """The name of the account the server runs as, if the system has one for it."""
    name = osinfo.process_username()
    return None if name.isdigit() else name


def _missing() -> str | None:
    """Why this system can't check passwords, if it can't."""
    if osinfo.current().family is not osinfo.OSFamily.LINUX:
        return "Password sign-in works on Linux only."
    if ctypes.util.find_library("pam") is None:
        return "The PAM library is not installed."
    if server_account() is None:
        return "The account the server runs as has no name."
    return None


def info(enabled: bool) -> MethodInfo:
    """What to tell a client about this method."""
    reason = _missing()
    return MethodInfo(
        id="os_user",
        enabled=enabled,
        available=enabled and reason is None,
        username=server_account() if enabled else None,
        reason=reason,
    )


def authenticate(username: str, password: str) -> bool:
    """Whether the system accepts the password."""
    if not password:
        return False
    import pam

    try:
        # `resetcreds=False`: only check, and leave this process's own credentials alone.
        return pam.authenticate(username, password, service="login", resetcreds=False)
    except ValueError:  # a NUL in the password
        return False


def principal(username: str) -> Principal:
    """The signed-in account."""
    return Principal(subject=f"os:{username}", method="os_user", display=username)
