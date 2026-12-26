"""Signing in with the password of the account the server runs as."""

import ctypes.util
import threading
import time

from iamsupercb import osinfo
from iamsupercb.errors import CoreError
from iamsupercb.fastapi.auth.principal import MethodInfo, Principal
from iamsupercb.fastapi.auth.stores import Clock


class LockedOut(CoreError):
    """Too many wrong passwords."""

    def __init__(self) -> None:
        super().__init__("too many attempts")


class LoginLockout:
    """Counts attempts on the one account, and shuts the door for a while after too many."""

    def __init__(self, attempts: int, seconds: float, clock: Clock = time.monotonic) -> None:
        self._attempts = attempts
        self._seconds = seconds
        self._clock = clock
        self._count = 0
        self._until = 0.0
        self._lock = threading.Lock()

    def begin(self) -> None:
        """Count an attempt before it is tried, so that parallel ones can't slip through."""
        with self._lock:
            if self._count >= self._attempts:
                if self._clock() < self._until:
                    raise LockedOut
                self._count = 0
            self._count += 1
            if self._count >= self._attempts:
                self._until = self._clock() + self._seconds

    def succeeded(self) -> None:
        """Forget the count."""
        with self._lock:
            self._count = 0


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
