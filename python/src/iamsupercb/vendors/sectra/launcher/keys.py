"""Key handling: decoding the shared secret and deriving the two working keys from it."""

import base64
import binascii

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from iamsupercb.vendors.sectra.launcher.errors import LauncherError

KEY_BYTE_LENGTH = 32  # AES-256


def decode_key(key: str | bytes) -> bytes:
    """Return the raw 32-byte shared secret from its base64 text (raw bytes pass through).

    Raises:
        LauncherError: If the text is not base64 or the key is not 32 bytes long.
    """
    if isinstance(key, str):
        try:
            key = base64.b64decode(key.strip(), validate=True)
        except (binascii.Error, ValueError):
            raise LauncherError("The shared secret is not valid base64.") from None
    if len(key) != KEY_BYTE_LENGTH:
        raise LauncherError(
            f"The shared secret must be {KEY_BYTE_LENGTH} bytes (AES-256), not {len(key)}."
        )
    return key


def derive_key(
    input_key: bytes, output_byte_length: int, info: bytes, salt: bytes | None = None
) -> bytes:
    """RFC 5869 HKDF-SHA256 (extract then expand). No salt means a zero salt, as the RFC says."""
    return HKDF(algorithm=hashes.SHA256(), length=output_byte_length, salt=salt, info=info).derive(
        input_key
    )
