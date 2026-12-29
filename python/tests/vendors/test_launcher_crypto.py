"""The launcher's crypto against the RFC, the original scripts' output, and its own inverse."""

import base64
import os
import time

import pytest

from iamsupercb.vendors.sectra.launcher import encryption, signature
from iamsupercb.vendors.sectra.launcher.errors import LauncherError
from iamsupercb.vendors.sectra.launcher.keys import decode_key, derive_key
from iamsupercb.vendors.sectra.launcher.shared_secret import secure
from vendors.launcher_helpers import KEY, KEY_B64, unseal

PLAIN = "pat_id=P1&mrn_integration_id=MRN_GRP&user_id=u1&time=1700000000"

# What the original standalone scripts (hkdf.py, encryption_utils.py, signature_utils.py,
# sectra_url_launch_shared_secret.py) returned for KEY, PLAIN, a clock of 1700000000.123 and
# the deterministic nonces made by `_fake_urandom` below. The port must match it exactly.
ORIGINAL_RESULT = (
    "sharedSecretEncryptedUrlQuery=AAECAwQFBgcICQoL%2FyG540jCgnwhSJvbfGTjLTRQSnLZ9sKb66V6kdbYb"
    "iywxPboXuXbSEpLTE1OT1BRUlNUVVZXWFlaW1xdXl9gYWJjZGVmZ2hpAiUmJygpKissLS4vMEzHhjtPcEy4UmG8Q"
    "z8APK7TxD4xhpt7Y%2FZ3mEpHlLB65bbTiFdbAUBK%2BLUvPPJ1tq1oDh0AGiR%2BM7MLNwVwfzaXQatyZlziEG8"
    "zrOCcZMc%3D"
)


@pytest.fixture
def deterministic(monkeypatch):
    """The nonce sequence and clock the reference output was made with."""
    calls = []

    def fake_urandom(n):
        out = bytes((len(calls) * 37 + i) % 256 for i in range(n))
        calls.append(n)
        return out

    monkeypatch.setattr(os, "urandom", fake_urandom)
    monkeypatch.setattr(time, "time", lambda: 1700000000.123)
    return calls


def test_the_port_is_byte_identical_to_the_original_scripts(deterministic):
    assert secure(PLAIN, KEY_B64) == ORIGINAL_RESULT
    assert deterministic == [12, 12, 32]  # outer nonce, GCM nonce, signature nonce


def test_hkdf_matches_rfc_5869_test_case_1():
    ikm = bytes([0x0B] * 22)
    salt = bytes.fromhex("000102030405060708090a0b0c")
    info = bytes.fromhex("f0f1f2f3f4f5f6f7f8f9")
    assert derive_key(ikm, 42, info, salt).hex() == (
        "3cb25f25faacd57a90434f64d0362f2a2d2d0a90cf1a5a4c5db02d56ecc4c5bf34007208d5b887185865"
    )


def test_hkdf_matches_rfc_5869_test_case_3_without_salt_and_info():
    ikm = bytes([0x0B] * 22)
    assert derive_key(ikm, 42, b"").hex() == (
        "8da4e775a563c18f715f802a063c5a31b8a11f5c5ee1879ec3454e5f3c738d2d9d201395faa4b61a96c8"
    )


def test_encrypt_layout_is_version_nonce_tag_then_ciphertext():
    nonce = bytes(range(12))
    sealed = encryption.encrypt(b"hello", bytes(32), nonce)
    assert sealed[0] == 2
    assert sealed[1:13] == nonce
    assert len(sealed) == 1 + 12 + 16 + len(b"hello")
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    raw = AESGCM(bytes(32)).encrypt(nonce, b"hello", None)  # ciphertext | tag
    assert sealed[13:29] == raw[-16:]
    assert sealed[29:] == raw[:-16]


def test_sign_layout_is_hmac_then_ticks_nonce_data():
    signed = signature.sign(b"data", b"k" * 32, now=0, nonce=bytes(32))
    mac, packed = signed[:32], signed[32:]
    ticks = int.from_bytes(packed[:8], "little")
    assert ticks == signature.TICKS_AT_EPOCH | signature.KIND_UTC  # the Unix epoch, as UTC
    assert packed[8:40] == bytes(32)
    assert packed[40:] == b"data"
    import hashlib
    import hmac

    assert mac == hmac.new(b"k" * 32, packed, hashlib.sha256).digest()


def test_ticks_count_milliseconds_from_the_epoch():
    packed = signature.pack(b"", now=1.5, nonce=bytes(32))
    ticks = int.from_bytes(packed[:8], "little") & ~signature.KIND_UTC
    assert ticks == signature.TICKS_AT_EPOCH + 1500 * signature.TICKS_PER_MILLISECOND


def test_a_sealed_query_round_trips_and_uses_the_clock():
    plain, ticks = unseal(secure(PLAIN, KEY_B64, now=1700000000))
    assert plain == PLAIN
    assert ticks & ~signature.KIND_UTC == (
        signature.TICKS_AT_EPOCH + 1700000000 * 1000 * signature.TICKS_PER_MILLISECOND
    )


def test_two_seals_of_the_same_text_differ():
    assert secure(PLAIN, KEY_B64) != secure(PLAIN, KEY_B64)


def test_a_tampered_message_is_rejected():
    query = secure(PLAIN, KEY_B64)
    name, _, value = query.partition("=")
    from urllib.parse import quote_plus, unquote_plus

    raw = bytearray(base64.b64decode(unquote_plus(value)))
    raw[-1] ^= 1
    with pytest.raises(ValueError):
        unseal(f"{name}={quote_plus(base64.b64encode(bytes(raw)).decode())}")


def test_a_different_key_cannot_open_it():
    with pytest.raises(ValueError):
        unseal(secure(PLAIN, KEY_B64), key=bytes(32))


def test_raw_bytes_and_base64_keys_are_equivalent(deterministic):
    first = secure(PLAIN, KEY)
    deterministic.clear()
    assert secure(PLAIN, KEY_B64) == first


@pytest.mark.parametrize(
    "bad",
    ["", "not base64!!", base64.b64encode(b"short").decode(), base64.b64encode(bytes(33)).decode()],
)
def test_a_bad_key_raises_instead_of_returning_none(bad):
    with pytest.raises(LauncherError):
        secure(PLAIN, bad)


def test_decode_key_accepts_surrounding_whitespace():
    assert decode_key(f"  {KEY_B64}\n") == KEY
