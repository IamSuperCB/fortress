"""Judging a launch URL: which check fails for what, and what is never given away."""

import base64

import pytest

from iamsupercb.vendors.sectra.launcher import (
    LauncherError,
    Report,
    build_launch_url,
    make_request,
    secure,
    signature,
    validate_launch_query,
)
from iamsupercb.vendors.sectra.launcher.keys import derive_key
from iamsupercb.vendors.sectra.launcher.shared_secret import SIGNATURE_KEY_DOMAIN
from iamsupercb.vendors.sectra.launcher.validate import CHECKS
from iamsupercb.vendors.sectra.settings import SectraSettings
from vendors.launcher_helpers import KEY, KEY_B64
from vendors.test_launcher_unseal import NOW, OUTER_NONCE, as_query, implementation

#: The settings name their AE title after the app, so one must be chosen.
pytestmark = pytest.mark.usefixtures("app_root")


def good(at: float = NOW) -> str:
    """What a launch made at `at` holds."""
    return f"pat_id=SECRET-PAT&mrn_integration_id=M&user_id=ann&time={int(at)}"


GOOD = good()


def judged(query: str, now: float = NOW, **settings: object) -> Report:
    settings = SectraSettings(launch_shared_secret=KEY_B64, **settings)
    report = validate_launch_query(settings, query, now=now)
    assert [check.name for check in report.checks] == list(CHECKS)
    assert report.valid == all(check.result == "pass" for check in report.checks)
    said = " ".join(check.detail for check in report.checks)
    assert "SECRET" not in said and KEY_B64 not in said
    return report


def not_passed(report: Report) -> dict[str, str]:
    """Each check that did not pass, and how it went."""
    return {check.name: check.result for check in report.checks if check.result != "pass"}


def stopped_at(check: str) -> dict[str, str]:
    """What a query that can't be got past `check` shows: it fails, and all after it is not made.
    `age` comes right after `signature`, so it is judged only once that is good."""
    after = CHECKS[CHECKS.index(check) + 1 :]
    return {check: "fail", **{name: "skipped" for name in after}}


def short_encrypted_part() -> str:
    """A good signature over too little to hold a nonce and a tag."""
    key = derive_key(KEY, 32, SIGNATURE_KEY_DOMAIN + OUTER_NONCE)
    return as_query(OUTER_NONCE + signature.sign(b"\x02" + bytes(10), key, now=NOW))


def test_a_url_this_app_makes_passes_every_check():
    settings = SectraSettings(
        launch_shared_secret=KEY_B64,
        launch_url="https://pacs.example.test/uniview/#/apiLaunch",
        acc_no_integration_id="G",
    )
    request = make_request(settings, user_id="ann", accession_number="A-1")
    report = judged(build_launch_url(settings, request, now=NOW))
    assert report.valid and not_passed(report) == {}
    assert report.parameters == {
        "acc_no": "A-1",
        "acc_no_integration_id": "G",
        "user_id": "ann",
        "time": str(NOW),
    }
    assert (report.sealed_at, report.utc_kind) == (NOW, True)


@pytest.mark.parametrize(
    ("query", "check"),
    [
        (lambda: "https://pacs.example.test/x?other=1", "input"),
        (lambda: "not base64 at all!", "encoding"),
        (lambda: base64.b64encode(bytes(20)).decode(), "length"),
        (lambda: implementation(key=bytes(32)), "signature"),
        (lambda: implementation(version=1), "version"),
        (short_encrypted_part, "version"),
        (lambda: implementation(tag_last=True), "decrypt"),
        (lambda: implementation(b"\xff\xfe\xfd"), "text"),
    ],
    ids=["input", "encoding", "length", "signature", "version", "short", "decrypt", "text"],
)
def test_the_check_that_fails_is_named_and_what_needs_it_is_not_made(query, check):
    report = judged(query())
    assert not_passed(report) == stopped_at(check)
    assert report.parameters is None
    assert next(each.detail for each in report.checks if each.name == check)
    signed = CHECKS.index(check) > CHECKS.index("signature")
    assert (report.sealed_at is not None, report.utc_kind is not None) == (signed, signed)


@pytest.mark.parametrize("seconds", [-3600, 3600], ids=["old", "ahead"])
def test_a_query_out_of_time_has_the_rest_judged_and_its_contents_kept_back(seconds):
    report = judged(secure(good(NOW - seconds), KEY_B64, now=NOW - seconds))
    assert not_passed(report) == {"age": "fail"}
    assert not report.valid and report.parameters is None
    assert report.sealed_at == NOW - seconds


def test_a_query_out_of_time_still_says_what_is_wrong_inside():
    report = judged(secure("user_id=ann&time=soon", KEY_B64, now=NOW - 3600))
    assert not_passed(report) == {"age": "fail", "time": "fail", "identifiers": "fail"}
    assert report.parameters is None


def test_an_old_query_that_can_not_be_read_says_both():
    report = judged(implementation(now=NOW - 3600, version=1))
    assert not_passed(report) == {"age": "fail", **stopped_at("version")}


def test_the_time_limits_are_the_settings():
    query = secure(good(NOW - 3600), KEY_B64, now=NOW - 3600)
    assert judged(query, max_age_seconds=7200).valid
    assert not judged(secure(good(NOW - 30), KEY_B64, now=NOW - 30), max_age_seconds=10).valid


@pytest.mark.parametrize(
    "sent",
    [str(NOW * 1000), "0", str(NOW - 365 * 86400), str(NOW - 61), str(NOW + 61), "9" * 5000],
    ids=["milliseconds", "zero", "a-year-old", "before", "after", "endless"],
)
def test_a_time_that_is_not_the_signed_one_is_refused(sent):
    report = judged(secure(GOOD.replace(str(NOW), sent), KEY_B64, now=NOW))
    assert not_passed(report) == {"time": "fail"}


@pytest.mark.parametrize("off", [-60, 60])
def test_a_time_may_differ_by_the_allowed_skew(off):
    assert judged(secure(good(NOW + off), KEY_B64, now=NOW)).valid
    assert not judged(secure(good(NOW + off), KEY_B64, now=NOW), max_skew_seconds=59).valid


def test_the_time_is_in_whole_seconds_and_the_signed_one_is_not():
    query = secure(GOOD, KEY_B64, now=NOW + 0.999)
    assert judged(query, now=NOW + 0.999, max_skew_seconds=0).valid


@pytest.mark.parametrize(
    ("plain", "failing"),
    [
        (GOOD, set()),
        (f"&&{GOOD}&", set()),
        (GOOD + "&series_uid=1.2", set()),
        (GOOD + "&SECRET-PART", {"format"}),
        (GOOD + "&=SECRET", {"format"}),
        (GOOD + "&user_id=SECRET", {"format"}),
        (GOOD + "&x=SECRET PART", {"format"}),
        (GOOD + "&x=SECRET=PART", {"format"}),
        (GOOD + "& x=1", {"format"}),
        (GOOD + "&x=1%26user_id%3Dboss", {"format"}),
        (GOOD + "&x=SECRET\x9b", {"format"}),
        (GOOD.replace("&user_id=ann", ""), {"user_id"}),
        (GOOD.replace("user_id=ann", "user_id="), {"user_id"}),
        (GOOD.replace(f"&time={NOW}", ""), {"time"}),
        (GOOD.replace(str(NOW), "SECRET"), {"time"}),
        (GOOD.replace(str(NOW), f"{NOW}.5"), {"time"}),
        (GOOD.replace("&mrn_integration_id=M", ""), {"identifiers"}),
        (GOOD.replace("pat_id=SECRET-PAT&", ""), {"identifiers"}),
        (f"user_id=ann&time={NOW}", {"identifiers"}),
        (GOOD + "&acc_no=SECRET-ACC", {"identifiers"}),
        ("", {"user_id", "time", "identifiers"}),
    ],
)
def test_what_was_sealed_is_judged_as_a_launch(plain, failing):
    report = judged(secure(plain, KEY_B64, now=NOW))
    assert not_passed(report) == {name: "fail" for name in failing}


def test_a_timestamp_without_the_utc_bit_is_noted_and_not_failed():
    report = judged(implementation(GOOD.encode(), utc_bit=False))
    assert report.valid and report.utc_kind is False


def test_without_a_secret_nothing_is_judged():
    with pytest.raises(LauncherError, match="launch_shared_secret"):
        validate_launch_query(SectraSettings(), implementation())


def test_what_was_sealed_is_not_in_the_reports_repr():
    assert "SECRET" not in repr(judged(secure(GOOD, KEY_B64, now=NOW)))
