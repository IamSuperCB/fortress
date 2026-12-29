"""AES-256-GCM in the layout the Sectra Shared Secret algorithm (.NET 6+) expects."""

import os

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from iamsupercb.vendors.sectra.launcher.errors import UnsealError

TAG_BYTE_LENGTH = 16
NONCE_BYTE_LENGTH = 12
VERSION = 2  # "2" is compatible with the Shared Secret algorithm in .NET 6+


def encrypt(plain_text: bytes, key: bytes, nonce: bytes | None = None) -> bytes:
    """Encrypt `plain_text` and return `version | nonce | tag | ciphertext`.

    `AESGCM` returns the ciphertext with the tag appended; the wire format wants the tag
    *before* the ciphertext, so the two are swapped here. `nonce` is for tests; leave it out
    and a fresh random one is used (never reuse a nonce with the same key).
    """
    if nonce is None:
        nonce = os.urandom(NONCE_BYTE_LENGTH)
    sealed = AESGCM(key).encrypt(nonce, plain_text, None)
    tag = sealed[-TAG_BYTE_LENGTH:]
    cipher_text = sealed[:-TAG_BYTE_LENGTH]
    return bytes([VERSION]) + nonce + tag + cipher_text


def decrypt(sealed: bytes, key: bytes) -> bytes:
    """Return the plaintext of an `encrypt()` result (`version | nonce | tag | ciphertext`).

    Raises:
        UnsealError: `length` if it cannot hold the fixed fields, `version` for any version but
            2, `decrypt` if AES-GCM rejects it (wrong cipher key, or tag and ciphertext swapped).
    """
    header = 1 + NONCE_BYTE_LENGTH + TAG_BYTE_LENGTH
    if len(sealed) < header:
        raise UnsealError("length", "The encrypted part is too short to hold a nonce and a tag.")
    if sealed[0] != VERSION:
        raise UnsealError(
            "version", f"The encrypted part has version {sealed[0]}; expected {VERSION}."
        )
    nonce = sealed[1 : 1 + NONCE_BYTE_LENGTH]
    tag = sealed[1 + NONCE_BYTE_LENGTH : header]
    try:
        return AESGCM(key).decrypt(nonce, sealed[header:] + tag, None)
    except InvalidTag:
        raise UnsealError(
            "decrypt",
            "AES-GCM rejected the encrypted part: a different cipher key, or the tag and "
            "ciphertext are not laid out as version | nonce | tag | ciphertext.",
        ) from None
