"""Test-only helpers for the Sectra launcher: a synthetic key and the inverse of `secure`."""

import base64
import hashlib
import hmac
from urllib.parse import unquote_plus

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from iamsupercb.vendors.sectra.launcher import encryption, shared_secret, signature
from iamsupercb.vendors.sectra.launcher.keys import derive_key

KEY = bytes(range(32))  # a synthetic key, never a real one
KEY_B64 = base64.b64encode(KEY).decode()


def unseal(query: str, key: bytes = KEY) -> tuple[str, int]:
    """Verify and decrypt a `secure()` result; returns (plain text, .NET ticks).

    Raises ValueError for a bad signature or a tampered message.
    """
    name, _, value = query.partition("=")
    assert name == shared_secret.QUERY_NAME
    raw = base64.b64decode(unquote_plus(value))
    nonce, signed = raw[:12], raw[12:]
    mac, packed = signed[:32], signed[32:]
    signature_key = derive_key(key, 32, shared_secret.SIGNATURE_KEY_DOMAIN + nonce)
    if not hmac.compare_digest(mac, hmac.new(signature_key, packed, hashlib.sha256).digest()):
        raise ValueError("bad signature")
    ticks = int.from_bytes(packed[:8], "little")
    encrypted = packed[8 + signature.NONCE_BYTE_COUNT :]
    assert encrypted[0] == encryption.VERSION
    gcm_nonce = encrypted[1:13]
    tag = encrypted[13:29]
    cipher_text = encrypted[29:]
    cipher_key = derive_key(key, 32, shared_secret.CIPHER_KEY_DOMAIN + nonce)
    plain = AESGCM(cipher_key).decrypt(gcm_nonce, cipher_text + tag, None)
    return plain.decode("utf-8"), ticks
