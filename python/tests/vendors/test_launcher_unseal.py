"""Opening sealed queries: what is accepted, and which step names each failure."""

import base64
import hashlib
import hmac
from urllib.parse import quote, quote_plus, unquote_plus

import pytest
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from iamsupercb.vendors.sectra.launcher import (
    ExpiredError,
    LauncherError,
    LaunchRequest,
    UnsealError,
    build_launch_url,
    open_launch_query,
    secure,
    signature,
    unseal,
)
from iamsupercb.vendors.sectra.launcher.keys import derive_key
from iamsupercb.vendors.sectra.launcher.shared_secret import (
    CIPHER_KEY_DOMAIN,
    SIGNATURE_KEY_DOMAIN,
)
from iamsupercb.vendors.sectra.settings import SectraSettings
from vendors.launcher_helpers import KEY, KEY_B64
from vendors.test_launcher_crypto import ORIGINAL_RESULT, PLAIN

#: The settings name their AE title after the app, so one must be chosen.
pytestmark = pytest.mark.usefixtures("app_root")

NOW = 1700000000
OUTER_NONCE = bytes(range(12))


def implementation(
    plain: bytes = PLAIN.encode(),
    *,
    key: bytes = KEY,
    now: float = NOW,
    version: int = 2,
    tag_last: bool = False,
    cipher_domain: bytes = CIPHER_KEY_DOMAIN,
    utc_bit: bool = True,
) -> str:
    """Seal the way some other implementation might, optionally getting one thing wrong."""
    cipher_key = derive_key(key, 32, cipher_domain + OUTER_NONCE)
    signature_key = derive_key(key, 32, SIGNATURE_KEY_DOMAIN + OUTER_NONCE)
    gcm_nonce = bytes(12)
    sealed = AESGCM(cipher_key).encrypt(gcm_nonce, plain, None)
    body = sealed if tag_last else sealed[-16:] + sealed[:-16]
    packed = bytearray(signature.pack(bytes([version]) + gcm_nonce + body, now=now))
    if not utc_bit:
        ticks = int.from_bytes(packed[:8], "little") & signature.TICKS_MASK
        packed[:8] = ticks.to_bytes(8, "little")
    mac = hmac.new(signature_key, bytes(packed), hashlib.sha256).digest()
    value = base64.b64encode(OUTER_NONCE + mac + bytes(packed)).decode()
    return "sharedSecretEncryptedUrlQuery=" + quote_plus(value)


def raw_of(query: str) -> bytearray:
    return bytearray(base64.b64decode(unquote_plus(query.partition("=")[2])))


def as_query(raw: bytes) -> str:
    return "sharedSecretEncryptedUrlQuery=" + quote_plus(base64.b64encode(raw).decode())


def stage_of(query: str, key=KEY_B64, **kwargs) -> str:
    kwargs.setdefault("now", NOW)
    with pytest.raises(UnsealError) as caught:
        unseal(query, key, **kwargs)
    message = str(caught.value)
    assert "pat_id" not in message and KEY_B64 not in message
    return caught.value.stage


def test_round_trip_with_secure():
    opened = unseal(secure(PLAIN, KEY_B64, now=NOW), KEY_B64, now=NOW)
    assert opened.plain_text == PLAIN
    assert opened.sealed_at == NOW
    assert opened.utc_kind


def test_it_opens_what_the_original_scripts_produced():
    opened = unseal(ORIGINAL_RESULT, KEY_B64, now=1700000000.123)
    assert opened.plain_text == PLAIN
    assert opened.sealed_at == pytest.approx(1700000000.123)


def test_the_reference_implementation_helper_is_accepted():
    assert unseal(implementation(), KEY_B64, now=NOW).plain_text == PLAIN


def test_every_input_form_is_accepted():
    query = implementation()
    encoded = query.partition("=")[2]
    decoded = unquote_plus(encoded)
    url = f"https://pacs.example.test/uniview/#/apiLaunch?{query}"
    for form in (
        query,
        encoded,
        decoded,  # already URL-decoded base64: a literal "+" must stay a "+"
        url,
        url + "&other=1",
        f"  {url}\n",
        "sharedSecretEncryptedUrlQuery=" + quote(decoded, safe=""),
    ):
        assert unseal(form, KEY_B64, now=NOW).plain_text == PLAIN, form


def test_a_literal_plus_survives_decoding():
    """Pick a message whose base64 contains "+" and pass it undecoded."""
    for now in range(NOW, NOW + 500):
        value = unquote_plus(implementation(now=now).partition("=")[2])
        if "+" in value:
            assert unseal(value, KEY_B64, now=now).plain_text == PLAIN
            return
    pytest.fail("no message with '+' found")


@pytest.mark.parametrize(
    "query",
    ["", "   ", "sharedSecretEncryptedUrlQuery=", "https://pacs.example.test/x?other=1"],
)
def test_no_value_is_an_input_error(query):
    assert stage_of(query) == "input"


def test_encoding_errors():
    value = unquote_plus(implementation().partition("=")[2])
    assert stage_of("not base64 at all!") == "encoding"
    assert stage_of(value.rstrip("=") + "!") == "encoding"
    url_safe = base64.urlsafe_b64encode(bytes([0xFB, 0xFF]) * 60).decode()
    assert stage_of(url_safe) == "encoding"
    assert stage_of(base64.b64encode(bytes(100)).decode().rstrip("=")) == "encoding"


@pytest.mark.parametrize("length", [1, 11, 12, 40, 83])
def test_too_short_is_a_length_error(length):
    assert stage_of(base64.b64encode(bytes(length)).decode()) == "length"


def test_a_short_encrypted_part_is_a_length_error():
    signature_key = derive_key(KEY, 32, SIGNATURE_KEY_DOMAIN + OUTER_NONCE)
    signed = signature.sign(b"\x02" + bytes(10), signature_key, now=NOW)
    assert stage_of(as_query(OUTER_NONCE + signed)) == "length"


# Offsets into nonce | hmac | ticks | nonce | version | gcm nonce | tag | ciphertext.
@pytest.mark.parametrize("offset", [0, 12, 44, 52, 84, 85, 97, -1], ids=lambda o: f"byte{o}")
def test_any_altered_byte_is_a_signature_error(offset):
    raw = raw_of(implementation())
    raw[offset] ^= 1
    assert stage_of(as_query(bytes(raw))) == "signature"


def test_a_wrong_secret_is_a_signature_error():
    assert stage_of(implementation(), key=bytes(32)) == "signature"


def test_an_unknown_version_is_named():
    assert stage_of(implementation(version=1)) == "version"


def test_a_tag_after_the_ciphertext_is_a_decrypt_error():
    assert stage_of(implementation(tag_last=True)) == "decrypt"


def test_a_wrong_cipher_key_derivation_is_a_decrypt_error():
    assert stage_of(implementation(cipher_domain=b"sectra/other")) == "decrypt"


def test_bytes_that_are_not_utf8_are_a_text_error():
    assert stage_of(implementation(b"\xff\xfe\xfd")) == "text"


def test_nothing_is_decrypted_before_the_signature_is_good(monkeypatch):
    from iamsupercb.vendors.sectra.launcher import encryption

    monkeypatch.setattr(encryption, "decrypt", lambda *a: pytest.fail("decrypted"))
    assert stage_of(implementation(), key=bytes(32)) == "signature"
    with pytest.raises(ExpiredError):
        unseal(implementation(now=NOW - 10_000), KEY_B64, now=NOW)


def test_old_and_future_messages_are_refused_with_their_time():
    with pytest.raises(ExpiredError, match="301 seconds ago") as old:
        unseal(implementation(now=NOW - 301), KEY_B64, now=NOW)
    assert old.value.stage == "expired"
    assert old.value.sealed_at == NOW - 301
    with pytest.raises(ExpiredError, match="in the future"):
        unseal(implementation(now=NOW + 61), KEY_B64, now=NOW)


def test_the_window_boundaries_are_inclusive_and_adjustable():
    assert unseal(implementation(now=NOW - 300), KEY_B64, now=NOW)
    assert unseal(implementation(now=NOW + 60), KEY_B64, now=NOW)
    assert unseal(implementation(now=NOW - 3000), KEY_B64, now=NOW, max_age=3600)
    with pytest.raises(ExpiredError):
        unseal(implementation(now=NOW - 11), KEY_B64, now=NOW, max_age=10)


def test_max_age_none_skips_the_time_checks():
    assert unseal(implementation(now=0), KEY_B64, max_age=None).sealed_at == 0
    assert unseal(implementation(now=NOW + 10**6), KEY_B64, max_age=None, now=NOW)


def test_a_missing_utc_bit_is_reported_not_refused():
    opened = unseal(implementation(utc_bit=False), KEY_B64, now=NOW)
    assert not opened.utc_kind
    assert opened.sealed_at == NOW


def test_a_bad_secret_is_our_error_not_the_message_s():
    with pytest.raises(LauncherError) as caught:
        unseal(implementation(), "too-short")
    assert not isinstance(caught.value, UnsealError)


@pytest.mark.parametrize(
    ("request_values", "expected"),
    [
        ({"patient_id": "P1", "mrn_integration_id": "G"}, ["pat_id", "mrn_integration_id"]),
        (
            {"accession_number": "A1", "acc_no_integration_id": "H"},
            ["acc_no", "acc_no_integration_id"],
        ),
        (
            {
                "patient_id": "P+1",
                "mrn_integration_id": "G",
                "accession_number": "A1",
                "acc_no_integration_id": "H",
            },
            ["pat_id", "mrn_integration_id", "acc_no", "acc_no_integration_id"],
        ),
    ],
)
def test_parameters_are_split_without_url_decoding(request_values, expected):
    request = LaunchRequest(user_id="u1", **request_values)
    opened = unseal(secure(request.plain_text(now=NOW), KEY_B64, now=NOW), KEY_B64, now=NOW)
    assert list(opened.parameters) == [*expected, "user_id", "time"]
    assert opened.parameters.get("pat_id") == request_values.get("patient_id")


def test_what_another_implementation_encoded_is_given_as_it_is():
    """This app seals no `%`, but it opens what does without decoding it."""
    opened = unseal(implementation(b"pat_id=P%201&user_id=a+b"), KEY_B64, now=NOW)
    assert opened.parameters == {"pat_id": "P%201", "user_id": "a+b"}


def test_the_repr_hides_the_plaintext():
    opened = unseal(implementation(), KEY_B64, now=NOW)
    assert "pat_id" not in repr(opened) and "P1" not in repr(opened)


def test_open_launch_query_uses_the_configured_secret():
    settings = SectraSettings(
        launch_shared_secret=KEY_B64, launch_url="https://pacs.example.test/apiLaunch"
    )
    request = LaunchRequest(user_id="u1", patient_id="P1", mrn_integration_id="G")
    url = build_launch_url(settings, request, now=NOW)
    assert open_launch_query(settings, url, now=NOW).parameters["pat_id"] == "P1"
    with pytest.raises(LauncherError, match="No shared secret"):
        open_launch_query(SectraSettings(), url)


def sealed_at_offset(seconds):
    """A query sealed `seconds` before NOW (negative: in the future)."""
    return implementation(now=NOW - seconds)


def test_open_launch_query_takes_both_time_limits_from_the_settings():
    short = SectraSettings(launch_shared_secret=KEY_B64, max_age_seconds=10, max_skew_seconds=2)
    long = SectraSettings(
        launch_shared_secret=KEY_B64, max_age_seconds=10_000, max_skew_seconds=500
    )
    old, ahead = sealed_at_offset(3600), sealed_at_offset(-100)
    with pytest.raises(ExpiredError, match="at most 10 "):
        open_launch_query(short, old, now=NOW)
    with pytest.raises(ExpiredError, match="at most 2 "):
        open_launch_query(short, ahead, now=NOW)
    assert open_launch_query(long, old, now=NOW).sealed_at == NOW - 3600
    assert open_launch_query(long, ahead, now=NOW).sealed_at == NOW + 100


def test_an_explicit_max_age_wins_over_the_setting_and_none_skips_the_checks():
    short = SectraSettings(launch_shared_secret=KEY_B64, max_age_seconds=10)
    old = sealed_at_offset(3600)
    assert open_launch_query(short, old, now=NOW, max_age=7200)
    assert open_launch_query(short, old, now=NOW, max_age=None)
    assert open_launch_query(short, sealed_at_offset(-(10**6)), now=NOW, max_age=None)


# --- time limits that must not switch a check off ------------------------------------------

NOT_A_LIMIT = [float("nan"), float("inf"), float("-inf"), -1]


@pytest.mark.parametrize("name", ["max_age", "max_skew"])
@pytest.mark.parametrize("value", NOT_A_LIMIT, ids=str)
def test_a_limit_must_be_finite_and_not_negative(name, value):
    ancient = implementation(now=NOW - 10**8)
    from_the_future = implementation(now=NOW + 10**8)
    for query in (ancient, from_the_future, implementation()):
        with pytest.raises(LauncherError, match=f"{name} must be a finite") as caught:
            unseal(query, KEY_B64, now=NOW, **{name: value})
        assert not isinstance(caught.value, UnsealError)  # the caller's mistake, not theirs


def test_a_bad_skew_is_refused_even_when_the_age_is_not_checked():
    with pytest.raises(LauncherError, match="max_skew"):
        unseal(implementation(), KEY_B64, max_age=None, max_skew=float("nan"))


@pytest.mark.parametrize("now", [float("nan"), float("inf"), float("-inf")], ids=str)
def test_the_clock_must_be_finite(now):
    with pytest.raises(LauncherError, match="now must be"):
        unseal(implementation(now=NOW - 10**8), KEY_B64, now=now)


def test_zero_is_a_valid_limit():
    assert unseal(implementation(), KEY_B64, now=NOW, max_age=0, max_skew=0)
    with pytest.raises(ExpiredError):
        unseal(implementation(now=NOW - 1), KEY_B64, now=NOW, max_age=0)


def test_open_launch_query_refuses_a_bad_limit_too():
    settings = SectraSettings(launch_shared_secret=KEY_B64)
    with pytest.raises(LauncherError, match="max_age"):
        open_launch_query(settings, implementation(now=0), max_age=float("nan"))
