"""Launch requests and URLs: what gets sealed, what is refused, how errors read."""

import pytest
from pydantic import ValidationError

from iamsupercb.vendors.sectra.launcher import (
    LauncherError,
    LaunchRequest,
    build_launch_url,
    make_request,
)
from iamsupercb.vendors.sectra.settings import SectraSettings
from vendors.launcher_helpers import KEY_B64, unseal

#: The settings name their AE title after the app, so one must be chosen.
pytestmark = pytest.mark.usefixtures("app_root")

URL = "https://pacs.example.test/uniview/#/apiLaunch"  # no "?": build_launch_url adds it


def request(**overrides):
    values = {
        "user_id": "u1",
        "patient_id": "P1",
        "mrn_integration_id": "MRN_GRP",
        "accession_number": "A1",
        "acc_no_integration_id": "ACC_GRP",
    }
    return LaunchRequest(**{**values, **overrides})


def settings(**overrides):
    return SectraSettings(launch_shared_secret=KEY_B64, launch_url=URL, **overrides)


def test_patient_and_accession_plain_text():
    assert request().plain_text(now=100) == (
        "pat_id=P1&mrn_integration_id=MRN_GRP&acc_no=A1&acc_no_integration_id=ACC_GRP"
        "&user_id=u1&time=100"
    )


def test_patient_only_and_accession_only():
    patient = request(accession_number=None, acc_no_integration_id=None)
    assert patient.plain_text(now=1) == "pat_id=P1&mrn_integration_id=MRN_GRP&user_id=u1&time=1"
    accession = request(patient_id=None, mrn_integration_id=None)
    assert accession.plain_text(now=1) == (
        "acc_no=A1&acc_no_integration_id=ACC_GRP&user_id=u1&time=1"
    )


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"mrn_integration_id": ""}, "patient_id is given without mrn_integration_id"),
        (
            {"acc_no_integration_id": None},
            "accession_number is given without acc_no_integration_id",
        ),
    ],
)
def test_an_identifier_without_its_group_is_refused_not_left_out(changes, message):
    """Left out, the PACS could not check the one against the other."""
    with pytest.raises(ValidationError, match=message):
        request(**changes)


def test_a_group_without_its_identifier_is_left_out():
    partial = request(patient_id=None)
    assert partial.plain_text(now=1).startswith("acc_no=A1&")


def test_a_blank_group_takes_the_one_in_the_settings():
    made = make_request(
        settings(mrn_integration_id="SITE"), user_id="u1", patient_id="P1", mrn_integration_id="  "
    )
    assert "mrn_integration_id=SITE" in made.plain_text(now=1)


def test_empty_strings_count_as_unset_and_values_are_trimmed():
    assert request(patient_id="  P1 ").plain_text(now=1).startswith("pat_id=P1&")
    with pytest.raises(ValidationError, match="patient"):
        request(patient_id="", accession_number="")


@pytest.mark.parametrize("missing", [{"patient_id": None}, {"mrn_integration_id": None}])
def test_a_lone_half_pair_is_not_enough(missing):
    with pytest.raises(ValidationError):
        LaunchRequest(user_id="u1", **{"patient_id": "P1", "mrn_integration_id": "G", **missing})


def test_a_user_is_required():
    with pytest.raises(ValidationError):
        request(user_id="")


@pytest.mark.parametrize(
    "bad",
    ["a&b", "a=b", "a#b", "a b", "a\nb", "a\tb", "a\ud800"]
    + ["a\x80b", "a\x9fb", "a%b", "1%26user_id%3Dboss"],
)
def test_characters_that_would_split_the_query_are_refused(bad):
    with pytest.raises(ValidationError, match="must not contain"):
        request(patient_id=bad)


FIELDS = (
    "user_id",
    "patient_id",
    "mrn_integration_id",
    "accession_number",
    "acc_no_integration_id",
)


@pytest.mark.parametrize("field", FIELDS)
def test_a_field_of_a_launch_has_a_longest_length(field):
    assert getattr(request(**{field: f" {'x' * 200} "}), field) == "x" * 200
    with pytest.raises(ValidationError, match="at most 200 characters"):
        request(**{field: "x" * 201})
    with pytest.raises(ValidationError, match="must not contain"):
        request(**{field: "a%b"})


def test_the_url_is_the_launch_prefix_plus_a_sealed_query():
    url = build_launch_url(settings(), request(), now=1700000000)
    assert url.startswith(URL + "?sharedSecretEncryptedUrlQuery=")
    assert "??" not in url
    plain, _ = unseal(url[len(URL) + 1 :])
    assert plain == request().plain_text(now=1700000000)


HERE = "http://localhost:8000/api/profiles/default/vendors/sectra/unseal"


def test_the_fallback_is_used_only_when_launch_url_is_blank():
    bare = SectraSettings(launch_shared_secret=KEY_B64)  # no launch_url
    url = build_launch_url(bare, request(), fallback_url=HERE, now=1700000000)
    assert url.startswith(HERE + "?sharedSecretEncryptedUrlQuery=")
    assert unseal(url[len(HERE) + 1 :])[0] == request().plain_text(now=1700000000)
    # A launch_url that is set always wins.
    kept = build_launch_url(settings(), request(), fallback_url=HERE)
    assert kept.startswith(URL + "?")
    assert HERE not in kept


@pytest.mark.parametrize(
    "bad",
    ["", "javascript:alert(1)", "//host/x", "ftp://host/x", "https://", "https://h/x?a=1"]
    + ["https://h/a b", "https://h/a\nb", "https://h/\ud800", "https://h/a\x80b"],
)
def test_a_fallback_must_be_an_address_a_query_can_follow(bad):
    for configured in (settings(), SectraSettings(launch_shared_secret=KEY_B64)):
        with pytest.raises(LauncherError, match="fallback_url"):
            build_launch_url(configured, request(), fallback_url=bad)  # also when it is not used


def test_a_missing_secret_or_url_is_a_clear_error():
    with pytest.raises(LauncherError, match="shared secret"):
        build_launch_url(SectraSettings(launch_url=URL), request())
    with pytest.raises(LauncherError, match="launch URL"):
        build_launch_url(SectraSettings(launch_shared_secret=KEY_B64), request())


def test_make_request_takes_blank_integration_ids_from_the_settings():
    configured = settings(mrn_integration_id="MRN_SET", acc_no_integration_id="ACC_SET")
    made = make_request(configured, user_id="u1", patient_id="P1", accession_number="A1")
    assert (made.mrn_integration_id, made.acc_no_integration_id) == ("MRN_SET", "ACC_SET")
    given = make_request(
        configured,
        user_id="u1",
        patient_id="P1",
        mrn_integration_id="MINE",
        accession_number="A1",
        acc_no_integration_id="",
    )
    assert (given.mrn_integration_id, given.acc_no_integration_id) == ("MINE", "ACC_SET")


def test_make_request_names_each_problem_in_one_error():
    with pytest.raises(LauncherError, match="Invalid launch request: .*give a patient"):
        make_request(settings(), user_id="u1", patient_id="P1")  # no integration id anywhere
    with pytest.raises(LauncherError, match=r"patient_id: .*must not contain"):
        make_request(settings(mrn_integration_id="G"), user_id="u1", patient_id="a&b")
