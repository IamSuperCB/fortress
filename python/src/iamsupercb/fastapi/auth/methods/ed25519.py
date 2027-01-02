"""Signing in by signing a challenge with a private key."""

import base64
import secrets
from dataclasses import dataclass

from cryptography.exceptions import InvalidSignature, UnsupportedAlgorithm
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

from iamsupercb import config, paths
from iamsupercb.errors import ConfigInvalidError, ConfigNotFoundError, StorageError
from iamsupercb.fastapi.auth.principal import Principal
from iamsupercb.fastapi.auth.stores import ExpiringStore
from iamsupercb.locks import locked

DOCUMENT = "fastapi_keys"
#: The first line of everything signed here, so the signature can't be used for anything else.
DOMAIN = "iamsupercb-ed25519-challenge"
KEY_ID_PATTERN = r"^[A-Za-z0-9_-]{1,64}$"


@dataclass(frozen=True)
class Challenge:
    """What a client is asked to sign."""

    challenge_id: str
    nonce: str
    issuer: str


@dataclass(frozen=True)
class _Pending:
    """A challenge waiting for its signature."""

    key_id: str
    issuer: str
    nonce: str


def canonical_challenge(issuer: str, key_id: str, nonce: str) -> bytes:
    """The exact bytes to sign."""
    return f"{DOMAIN}\n{issuer}\n{key_id}\n{nonce}".encode()


def _encode_public(key: Ed25519PublicKey) -> str:
    """A public key as it is stored."""
    raw = key.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    return base64.b64encode(raw).decode()


def generate_keypair() -> tuple[bytes, str]:
    """A new private key as PEM, and its public key as stored."""
    private = Ed25519PrivateKey.generate()
    pem = private.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    )
    return pem, _encode_public(private.public_key())


def read_public_key(data: bytes) -> str:
    """A public key given as PEM, as an OpenSSH line or as base64, in the stored form."""
    text = data.strip()
    try:
        if text.startswith(b"-----BEGIN"):
            key = serialization.load_pem_public_key(text)
        elif text.startswith(b"ssh-"):
            key = serialization.load_ssh_public_key(text)
        else:
            key = Ed25519PublicKey.from_public_bytes(base64.b64decode(text, validate=True))
    except (ValueError, UnsupportedAlgorithm):
        key = None
    if not isinstance(key, Ed25519PublicKey):
        raise ConfigInvalidError("that is not an Ed25519 public key")
    return _encode_public(key)


def sign_challenge(private_pem: bytes, challenge: bytes) -> str:
    """The base64 signature of a challenge."""
    key = serialization.load_pem_private_key(private_pem, password=None)
    return base64.b64encode(key.sign(challenge)).decode()


class KeyRegistry:
    """The registered public keys, read from their document every time."""

    def entries(self) -> dict[str, dict[str, str]]:
        """Each key id with its public key and label."""
        try:
            return config.load_config(DOCUMENT, paths.CORE)
        except ConfigNotFoundError:
            return {}

    def public_key(self, key_id: str) -> Ed25519PublicKey | None:
        """The key registered under an id, if there is a usable one."""
        try:
            stored = self.entries()[key_id]["public_key"]
            return Ed25519PublicKey.from_public_bytes(base64.b64decode(stored, validate=True))
        except (KeyError, TypeError, ValueError):
            return None

    def has_usable_key(self) -> bool:
        """Whether anyone could sign in."""
        return any(self.public_key(key_id) for key_id in self.entries())

    def _change(self, edit) -> None:
        """Read, change and write the document without another process in between."""
        try:
            with locked(paths.config_dir(paths.CORE) / f".{DOCUMENT}.lock"):
                entries = self.entries()
                edit(entries)
                config.save_config(DOCUMENT, entries, paths.CORE)
        except OSError as error:
            raise StorageError(f"the keys could not be changed: {error.strerror}") from error

    def add(self, public_key: str, label: str = "") -> str:
        """Register a public key and return its new id."""
        key_id = secrets.token_hex(8)

        def edit(entries: dict) -> None:
            entries[key_id] = {"public_key": public_key, "label": label}

        self._change(edit)
        return key_id

    def remove(self, key_id: str) -> None:
        """Forget a key."""

        def edit(entries: dict) -> None:
            if entries.pop(key_id, None) is None:
                raise ConfigNotFoundError(f"there is no key {key_id!r}")

        self._change(edit)


def start_challenge(
    key_id: str, issuer: str, store: ExpiringStore, seconds: float, address: str = ""
) -> Challenge:
    """A challenge for a key id, whether or not such a key exists."""
    challenge_id = secrets.token_urlsafe(24)
    nonce = secrets.token_urlsafe(32)
    store.put(challenge_id, _Pending(key_id, issuer, nonce), seconds, address)
    return Challenge(challenge_id, nonce, issuer)


def verify_challenge(
    challenge_id: str, signature: str, store: ExpiringStore, registry: KeyRegistry
) -> Principal | None:
    """Who signed the challenge, which is used up whatever the outcome."""
    pending = store.take(challenge_id)
    if pending is None:
        return None
    key = registry.public_key(pending.key_id)
    if key is None:
        return None
    try:
        key.verify(
            base64.b64decode(signature, validate=True),
            canonical_challenge(pending.issuer, pending.key_id, pending.nonce),
        )
    except (InvalidSignature, ValueError):
        return None
    label = registry.entries()[pending.key_id].get("label") or pending.key_id
    return Principal(subject=f"ed25519:{pending.key_id}", method="ed25519", display=label)
