"""HMAC-SHA256 signing with a .NET-ticks timestamp and a nonce, as the .NET SDK does."""

import hashlib
import hmac
import os
import time
from typing import NamedTuple

from iamsupercb.vendors.sectra.launcher.errors import UnsealError

MAC_BYTE_COUNT = 32  # SHA-256
TICKS_BYTE_COUNT = 8
NONCE_BYTE_COUNT = 32
TICKS_AT_EPOCH = 621355968000000000  # .NET ticks from 0001-01-01 to 1970-01-01
TICKS_PER_MILLISECOND = 10000
KIND_UTC = 0x4000000000000000  # the DateTimeKind.Utc bit of a .NET DateTime
TICKS_MASK = 0x3FFFFFFFFFFFFFFF  # a .NET DateTime without its two kind bits


class Verified(NamedTuple):
    """What a good signature covered."""

    sealed_at: float  # Unix seconds, from the .NET ticks
    utc_kind: bool  # whether the timestamp carried the DateTimeKind.Utc bits
    data: bytes


def sign(data: bytes, key: bytes, *, now: float | None = None, nonce: bytes | None = None) -> bytes:
    """Return `hmac | timestamp | nonce | data`.

    The timestamp is the .NET tick count (little endian, UTC kind bit set) of `now` (Unix
    seconds, default the current time) and the HMAC covers everything after it. `nonce` is
    for tests; leave it out for a fresh random one.
    """
    packed = pack(data, now=now, nonce=nonce)
    return hmac.new(key, packed, hashlib.sha256).digest() + packed


def verify(signed: bytes, key: bytes) -> Verified:
    """Check a `sign()` result and return its timestamp and data.

    The HMAC is compared in constant time, before anything in the message is used.

    Raises:
        UnsealError: `length` if it cannot hold the fixed fields, `signature` if the HMAC differs.
    """
    if len(signed) < MAC_BYTE_COUNT + TICKS_BYTE_COUNT + NONCE_BYTE_COUNT:
        raise UnsealError("length", "The message is too short to hold a signature and timestamp.")
    mac, packed = signed[:MAC_BYTE_COUNT], signed[MAC_BYTE_COUNT:]
    if not hmac.compare_digest(mac, hmac.new(key, packed, hashlib.sha256).digest()):
        raise UnsealError(
            "signature",
            "The signature does not match: a different shared secret, a different key "
            "derivation or domain string, or the message was altered.",
        )
    raw = int.from_bytes(packed[:TICKS_BYTE_COUNT], byteorder="little", signed=False)
    seconds = ((raw & TICKS_MASK) - TICKS_AT_EPOCH) / (TICKS_PER_MILLISECOND * 1000)
    data = packed[TICKS_BYTE_COUNT + NONCE_BYTE_COUNT :]
    return Verified(seconds, raw & ~TICKS_MASK == KIND_UTC, data)


def pack(data: bytes, *, now: float | None = None, nonce: bytes | None = None) -> bytes:
    """Return `timestamp | nonce | data`, the part of a signed message the HMAC covers."""
    epoch_millis = int((time.time() if now is None else now) * 1000)
    ticks = (TICKS_AT_EPOCH + epoch_millis * TICKS_PER_MILLISECOND) | KIND_UTC
    if nonce is None:
        nonce = os.urandom(NONCE_BYTE_COUNT)
    return ticks.to_bytes(8, byteorder="little", signed=False) + nonce + data
