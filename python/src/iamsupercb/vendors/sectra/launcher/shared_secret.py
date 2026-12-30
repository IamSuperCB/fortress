"""Seal and open a query string with the Sectra shared secret (encrypt, then sign)."""

import base64
import binascii
import math
import os
import re
import time
from dataclasses import dataclass, field
from urllib.parse import quote_plus, unquote

from cryptography.exceptions import InvalidKey

from iamsupercb.vendors.sectra.launcher import encryption, signature
from iamsupercb.vendors.sectra.launcher.errors import ExpiredError, LauncherError, UnsealError
from iamsupercb.vendors.sectra.launcher.keys import decode_key, derive_key

QUERY_NAME = "sharedSecretEncryptedUrlQuery"
NONCE_BYTE_LENGTH = 12
KEY_BYTE_LENGTH = 32
CIPHER_KEY_DOMAIN = b"sectra/encryptedonetimesignature/cipherkey"
SIGNATURE_KEY_DOMAIN = b"sectra/encryptedonetimesignature/signaturekey"
# Defaults of `unseal` and of the Sectra settings `max_age_seconds` and `max_skew_seconds`.
MAX_AGE_SECONDS = 300  # how old a sealed query may be when opened
MAX_SKEW_SECONDS = 60  # how far in the future its timestamp may be (clock differences)


@dataclass(frozen=True)
class Unsealed:
    """An opened query.

    Attributes:
        plain_text: What was sealed. It holds patient identifiers, so it is not in the repr.
        sealed_at: The sealed timestamp, in Unix seconds.
        utc_kind: Whether the timestamp carried the .NET `DateTimeKind.Utc` bits (the Sectra
            format does; an implementation that omits them differs from the reference).
    """

    plain_text: str = field(repr=False)
    sealed_at: float
    utc_kind: bool

    @property
    def parameters(self) -> dict[str, str]:
        """The `name=value` pairs, split as they were built: nothing is URL-decoded."""
        pairs = (part.partition("=") for part in self.plain_text.split("&") if part)
        return {name: value for name, _, value in pairs}


def sealed_bytes(query: str) -> bytes:
    """Return the raw bytes of a launch URL, `name=value` query or bare value.

    The parameter is found by name, because a launch address keeps its query inside the `#`
    fragment. Only percent-escapes are decoded, so a literal `+` stays a `+`.
    """
    text = query.strip()
    marker = f"{QUERY_NAME}="
    if marker in text:
        value = re.split(r"[&#]", text.split(marker, 1)[1], maxsplit=1)[0]
    elif "://" in text or "?" in text:
        raise UnsealError("input", f"The URL has no {QUERY_NAME} parameter.")
    else:
        value = text
    value = unquote(value)
    if not value:
        raise UnsealError("input", "There is no sealed value to open.")
    try:
        return base64.b64decode(value, validate=True)
    except (binascii.Error, ValueError):
        raise UnsealError(
            "encoding",
            "The value is not standard base64 after URL-decoding (the URL-safe alphabet and "
            "missing padding are not accepted).",
        ) from None


def _check_time_limits(max_age: float | None, max_skew: float, now: float | None) -> None:
    """Refuse limits that would quietly switch a time check off.

    Every comparison with `nan` is false and nothing exceeds infinity, so such a value must
    be an error, not a pass.
    """
    for name, value in (("max_age", max_age), ("max_skew", max_skew)):
        if value is not None and not (math.isfinite(value) and value >= 0):
            raise LauncherError(
                f"{name} must be a finite number of seconds, 0 or more; to skip the time "
                "checks use max_age=None (--any-age)."
            )
    if now is not None and not math.isfinite(now):
        raise LauncherError("now must be a finite number of Unix seconds.")


def verify_sealed(message: bytes, raw_key: bytes) -> tuple[bytes, signature.Verified]:
    """The nonce of a sealed message and, once the signature is good, what it covers.

    Raises:
        UnsealError: `length` or `signature`.
    """
    if len(message) < NONCE_BYTE_LENGTH:
        raise UnsealError("length", "The message is too short to hold its nonce.")
    nonce, signed = message[:NONCE_BYTE_LENGTH], message[NONCE_BYTE_LENGTH:]
    signature_key = derive_key(raw_key, KEY_BYTE_LENGTH, SIGNATURE_KEY_DOMAIN + nonce)
    return nonce, signature.verify(signed, signature_key)


def check_age(sealed_at: float, max_age: float, max_skew: float, now: float | None = None) -> None:
    """Refuse a sealed time that is too old or too far ahead.

    Raises:
        ExpiredError: If it is outside the window.
    """
    age = (time.time() if now is None else now) - sealed_at
    if not age <= max_age:
        raise ExpiredError(
            f"Sealed {age:.0f} seconds ago; at most {max_age:.0f} are accepted.", sealed_at
        )
    if not -age <= max_skew:
        raise ExpiredError(
            f"Sealed {-age:.0f} seconds in the future; at most {max_skew:.0f} are accepted.",
            sealed_at,
        )


def open_verified(data: bytes, nonce: bytes, raw_key: bytes) -> str:
    """Decrypt what a good signature covered.

    Raises:
        UnsealError: `length`, `version`, `decrypt` or `text`.
    """
    cipher_key = derive_key(raw_key, KEY_BYTE_LENGTH, CIPHER_KEY_DOMAIN + nonce)
    plain = encryption.decrypt(data, cipher_key)
    try:
        return plain.decode("utf-8")
    except UnicodeDecodeError:
        raise UnsealError("text", "The decrypted bytes are not UTF-8 text.") from None


def unseal(
    query: str,
    key: str | bytes,
    *,
    max_age: float | None = MAX_AGE_SECONDS,
    max_skew: float = MAX_SKEW_SECONDS,
    now: float | None = None,
) -> Unsealed:
    """Verify and decrypt a sealed query, the reverse of `secure`.

    `query` may be a whole launch URL, `sharedSecretEncryptedUrlQuery=...`, or the bare value,
    URL-encoded or not. The signature is checked first, then the age, and only then is
    anything decrypted. A query older than `max_age` seconds, or more than `max_skew` seconds
    in the future, is refused; `max_age=None` skips both checks (to inspect an old URL).
    Passing does not make a query single-use: it can be replayed inside the window.

    Raises:
        LauncherError: If `key` is not a valid 32-byte secret (our configuration), or a time
            limit is not a finite number of seconds, 0 or more.
        UnsealError: If the query cannot be trusted or read; `stage` says which step failed.
        ExpiredError: If it is authentic but outside the time window.
    """
    _check_time_limits(max_age, max_skew, now)
    raw_key = decode_key(key)
    nonce, verified = verify_sealed(sealed_bytes(query), raw_key)
    if max_age is not None:
        check_age(verified.sealed_at, max_age, max_skew, now)
    plain_text = open_verified(verified.data, nonce, raw_key)
    return Unsealed(plain_text, verified.sealed_at, verified.utc_kind)


def secure(
    plain_text: str,
    key: str | bytes,
    *,
    nonce: bytes | None = None,
    now: float | None = None,
) -> str:
    """Return `sharedSecretEncryptedUrlQuery=<url-encoded base64>` for `plain_text`.

    `key` is the base64 shared secret (or its 32 raw bytes). A fresh random nonce is mixed
    into both derived keys, so two calls never give the same result. `nonce` and `now`
    (Unix seconds) exist for tests.

    Raises:
        LauncherError: If the key is not a valid 32-byte secret or sealing fails.
    """
    raw_key = decode_key(key)
    if nonce is None:
        nonce = os.urandom(NONCE_BYTE_LENGTH)
    try:
        cipher_key = derive_key(raw_key, KEY_BYTE_LENGTH, CIPHER_KEY_DOMAIN + nonce)
        signature_key = derive_key(raw_key, KEY_BYTE_LENGTH, SIGNATURE_KEY_DOMAIN + nonce)
        encrypted = encryption.encrypt(plain_text.encode("utf-8"), cipher_key)
        signed = signature.sign(encrypted, signature_key, now=now)
    except (InvalidKey, ValueError) as exc:
        raise LauncherError(f"Could not seal the launch query: {exc}") from exc
    return f"{QUERY_NAME}=" + quote_plus(base64.b64encode(nonce + signed).decode("ascii"))
