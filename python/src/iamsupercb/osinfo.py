"""The operating system and the account the process runs as."""

import enum
import functools
import os
import platform
import pwd
from dataclasses import dataclass


class OSFamily(enum.StrEnum):
    """The kind of operating system."""

    WINDOWS = "windows"
    MACOS = "macos"
    LINUX = "linux"
    OTHER = "other"


_FAMILIES = {"Windows": OSFamily.WINDOWS, "Darwin": OSFamily.MACOS, "Linux": OSFamily.LINUX}


@dataclass(frozen=True)
class OSInfo:
    """What the library knows about this system."""

    family: OSFamily
    version: str
    distro: str | None
    is_wsl2: bool
    username: str


def process_username() -> str:
    """The account the process runs as, whatever the environment says."""
    uid = os.geteuid()
    try:
        return pwd.getpwuid(uid).pw_name
    except KeyError:
        return str(uid)


def _distro() -> str | None:
    """The Linux distribution's name, if it says one."""
    try:
        return platform.freedesktop_os_release().get("PRETTY_NAME")
    except OSError:
        return None


def detect() -> OSInfo:
    """Look at this system afresh."""
    family = _FAMILIES.get(platform.system(), OSFamily.OTHER)
    release = platform.release()
    linux = family is OSFamily.LINUX
    return OSInfo(
        family=family,
        version=release,
        distro=_distro() if linux else None,
        is_wsl2=linux and "wsl2" in release.lower(),
        username=process_username(),
    )


@functools.cache
def current() -> OSInfo:
    """This system, looked at once on first use."""
    return detect()
