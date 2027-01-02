"""Lockout, password checks and public keys."""

import base64
import sys
import types

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ed25519 as curve
from cryptography.hazmat.primitives.asymmetric import rsa

from iamsupercb import osinfo, paths
from iamsupercb.errors import ConfigInvalidError, ConfigNotFoundError
from iamsupercb.fastapi.auth.methods import ed25519, os_user


def test_lockout() -> None:
    """Too many attempts shut the door for a while, and a success starts the count again."""
    now = [0.0]
    lockout = os_user.LoginLockout(3, 60, lambda: now[0])
    lockout.begin()
    lockout.begin()
    lockout.succeeded()
    for _ in range(3):
        lockout.begin()
    now[0] = 59.0
    with pytest.raises(os_user.LockedOut):
        lockout.begin()
    now[0] = 60.0
    for _ in range(3):
        lockout.begin()
    with pytest.raises(os_user.LockedOut):
        lockout.begin()


def test_an_attempt_counts_before_it_is_tried() -> None:
    """Attempts sent at once can't all get through."""
    lockout = os_user.LoginLockout(1, 60, lambda: 0.0)
    lockout.begin()
    with pytest.raises(os_user.LockedOut):
        lockout.begin()


def fake_pam(monkeypatch: pytest.MonkeyPatch, answer: object) -> list:
    """Replace the system's check."""
    calls: list = []

    def authenticate(*args: object, **options: object) -> object:
        calls.append((args, options))
        if isinstance(answer, Exception):
            raise answer
        return answer

    monkeypatch.setitem(sys.modules, "pam", types.SimpleNamespace(authenticate=authenticate))
    return calls


def test_the_password_check_leaves_credentials_alone(monkeypatch: pytest.MonkeyPatch) -> None:
    """It asks the login service to check and nothing else."""
    calls = fake_pam(monkeypatch, True)
    assert os_user.authenticate("ann", "pw") is True
    assert calls == [(("ann", "pw"), {"service": "login", "resetcreds": False})]


def test_passwords_that_are_never_right(monkeypatch: pytest.MonkeyPatch) -> None:
    """An empty one is not even tried, and one PAM can't take is wrong."""
    calls = fake_pam(monkeypatch, ValueError("embedded null byte"))
    assert os_user.authenticate("ann", "") is False
    assert calls == []
    assert os_user.authenticate("ann", "a\0b") is False


def test_why_passwords_cannot_be_checked(monkeypatch: pytest.MonkeyPatch) -> None:
    """Each cause is named, and a numeric account has no name."""
    linux = osinfo.current()
    assert linux.family is osinfo.OSFamily.LINUX
    monkeypatch.setattr(osinfo, "process_username", lambda: "1000")
    assert os_user.server_account() is None
    monkeypatch.setattr("ctypes.util.find_library", lambda name: "libpam.so.0")
    assert "no name" in os_user.info(True).reason
    monkeypatch.setattr("ctypes.util.find_library", lambda name: None)
    assert "PAM" in os_user.info(True).reason
    monkeypatch.setattr(
        osinfo, "current", lambda: types.SimpleNamespace(family=osinfo.OSFamily.WINDOWS)
    )
    found = os_user.info(True)
    assert (found.available, found.reason) == (False, "Password sign-in works on Linux only.")


def forms(key: object) -> list[bytes]:
    """A public key in each form people have it."""
    pem = key.public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
    )
    ssh = key.public_bytes(serialization.Encoding.OpenSSH, serialization.PublicFormat.OpenSSH)
    return [pem, ssh + b" me@box\\n"]


def test_a_public_key_in_any_form() -> None:
    """All give the same stored form."""
    key = curve.Ed25519PrivateKey.generate().public_key()
    raw = key.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    stored = base64.b64encode(raw).decode()
    for data in [*forms(key), f"  {stored}\n".encode()]:
        assert ed25519.read_public_key(data) == stored


@pytest.mark.parametrize(
    "data",
    [
        *forms(rsa.generate_private_key(public_exponent=65537, key_size=2048).public_key()),
        b"",
        b"hello",
        base64.b64encode(b"short"),
        b"-----BEGIN PUBLIC KEY-----\nnonsense",
    ],
)
def test_other_files_are_not_keys(data: bytes) -> None:
    """Including another kind of key."""
    with pytest.raises(ConfigInvalidError, match="not an Ed25519 public key"):
        ed25519.read_public_key(data)


def test_the_registry(app_root) -> None:
    """Keys are added and removed, and a damaged entry signs nobody in."""
    registry = ed25519.KeyRegistry()
    assert (registry.entries(), registry.has_usable_key()) == ({}, False)
    _, public = ed25519.generate_keypair()
    first = registry.add(public, "one")
    second = registry.add("damaged")
    assert list(registry.entries()) == [first, second]
    assert registry.public_key(second) is None
    assert registry.has_usable_key()
    registry.remove(first)
    assert not registry.has_usable_key()
    with pytest.raises(ConfigNotFoundError, match="no key"):
        registry.remove(first)
    assert paths.config_dir(paths.CORE).joinpath("fastapi_keys.json").exists()


def test_wrong_passwords_are_counted_for_each_address() -> None:
    """One who guesses shuts the door on themselves only."""
    lockout = os_user.LoginLockout(3, 60, lambda: 0.0)
    for _ in range(3):
        lockout.begin("192.0.2.1")
    with pytest.raises(os_user.LockedOut):
        lockout.begin("192.0.2.1")
    lockout.begin("192.0.2.2")


def test_all_addresses_together_have_ten_times_the_limit() -> None:
    """Guessing from many addresses is bounded too, for a while."""
    now = [0.0]
    lockout = os_user.LoginLockout(3, 60, lambda: now[0])
    for number in range(10):
        for _ in range(3):
            lockout.begin(f"192.0.2.{number}")
    now[0] = 59.0
    with pytest.raises(os_user.LockedOut):
        lockout.begin("198.51.100.1")
    now[0] = 60.0
    lockout.begin("198.51.100.1")


def test_a_right_password_takes_its_address_off_both_counts() -> None:
    """Their own mistakes count against nobody once they are in."""
    lockout = os_user.LoginLockout(3, 60, lambda: 0.0)
    for number in range(20):
        lockout.begin(f"192.0.2.{number}")
        lockout.begin(f"192.0.2.{number}")
        lockout.succeeded(f"192.0.2.{number}")
    for _ in range(3):
        lockout.begin("192.0.2.1")
