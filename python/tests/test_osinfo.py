"""Detecting the operating system, with the platform faked."""

import os
import platform
import pwd

import pytest

from iamsupercb import osinfo
from iamsupercb.osinfo import OSFamily


def fake_platform(monkeypatch: pytest.MonkeyPatch, system: str, release: str) -> None:
    """Pretend to run on another system."""
    monkeypatch.setattr(platform, "system", lambda: system)
    monkeypatch.setattr(platform, "release", lambda: release)
    monkeypatch.setattr(platform, "freedesktop_os_release", lambda: {"PRETTY_NAME": "Some Linux 1"})


@pytest.mark.parametrize(
    ("release", "is_wsl2"),
    [
        ("6.6.1-microsoft-standard-WSL2", True),
        ("4.4.0-19041-Microsoft", False),
        ("6.8.0-31-generic", False),
    ],
)
def test_linux(monkeypatch: pytest.MonkeyPatch, release: str, is_wsl2: bool) -> None:
    """Linux has a distribution name, and WSL2 is told by the kernel release."""
    fake_platform(monkeypatch, "Linux", release)
    found = osinfo.detect()
    assert (found.family, found.version, found.distro, found.is_wsl2) == (
        OSFamily.LINUX,
        release,
        "Some Linux 1",
        is_wsl2,
    )


@pytest.mark.parametrize(
    ("system", "family"),
    [("Darwin", OSFamily.MACOS), ("Windows", OSFamily.WINDOWS), ("FreeBSD", OSFamily.OTHER)],
)
def test_other_systems(monkeypatch: pytest.MonkeyPatch, system: str, family: OSFamily) -> None:
    """Other systems have no distribution name and are never WSL2."""
    fake_platform(monkeypatch, system, "1.0-wsl2")
    found = osinfo.detect()
    assert (found.family, found.distro, found.is_wsl2) == (family, None, False)


def test_linux_that_does_not_say_its_distribution(monkeypatch: pytest.MonkeyPatch) -> None:
    """A missing os-release file is not an error."""
    fake_platform(monkeypatch, "Linux", "6.8.0")

    def missing() -> dict[str, str]:
        raise OSError("no os-release")

    monkeypatch.setattr(platform, "freedesktop_os_release", missing)
    assert osinfo.detect().distro is None


def test_username_ignores_the_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    """The account comes from the system, not from variables anyone can set."""
    monkeypatch.setenv("USER", "someone-else")
    monkeypatch.setenv("LOGNAME", "someone-else")
    assert osinfo.process_username() == pwd.getpwuid(os.geteuid()).pw_name


def test_username_of_an_account_without_a_name(monkeypatch: pytest.MonkeyPatch) -> None:
    """An account the system has no entry for is named by its number."""

    def unknown(uid: int) -> None:
        raise KeyError(uid)

    monkeypatch.setattr(pwd, "getpwuid", unknown)
    assert osinfo.process_username() == str(os.geteuid())


def test_current_is_looked_at_once() -> None:
    """Later calls give the same answer without looking again."""
    osinfo.current.cache_clear()
    assert osinfo.current() is osinfo.current()
