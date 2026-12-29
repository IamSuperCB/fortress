"""Vendor settings: defaults, seeding, validation, and which vendors a profile uses."""

import base64

import pytest
from pydantic import ValidationError

from iamsupercb import config, documents, paths, profiles
from iamsupercb.dicom.remote import validate_ae_title
from iamsupercb.errors import ConfigInvalidError
from iamsupercb.vendors.registry import VENDORS, VendorsSettings, enabled_vendors
from iamsupercb.vendors.sectra.settings import SectraSettings

#: The settings name their AE title after the app, so one must be chosen.
pytestmark = pytest.mark.usefixtures("app_root")

KEY_B64 = base64.b64encode(bytes(range(32))).decode()
ENV = "IAMSUPERCB_VENDORS_SECTRA_"


def test_each_vendor_names_itself_and_its_document():
    assert list(VENDORS) == ["sectra"]
    for name, settings in VENDORS.items():
        assert (settings.vendor, settings.document) == (name, f"vendor_{name}")


def test_no_vendor_is_on_until_a_profile_says_so_and_asking_creates_nothing():
    assert enabled_vendors() == []
    assert config.config_names() == []
    config.save_config("vendors", {"enabled": ["sectra"]})
    assert enabled_vendors() == ["sectra"]


def test_each_profile_switches_its_own_vendors_on():
    profiles.create_profile("work")
    config.save_config("vendors", {"enabled": ["sectra"]}, "work")
    assert (enabled_vendors(), enabled_vendors("work")) == ([], ["sectra"])


@pytest.mark.parametrize(
    ("value", "problem"),
    [
        ({"enabled": ["secret-name"]}, "names a vendor there isn't: they are sectra"),
        ({"enabled": ["sectra", "sectra"]}, "lists a vendor twice"),
        ({"enabled": "sectra"}, "enabled"),
        ({"vendors": []}, "vendors"),
    ],
)
def test_a_bad_vendors_document_is_refused_without_its_values(value, problem):
    with pytest.raises(ConfigInvalidError, match=problem) as refused:
        documents.check_document("vendors", value)
    assert "secret-name" not in str(refused.value)
    assert VendorsSettings().enabled == []


@pytest.mark.parametrize("app", ["solitude", "multitude", "testapp"])
def test_the_default_titles_are_usable_in_every_app(app):
    paths.use_app(app)
    settings = SectraSettings()
    assert validate_ae_title(settings.ae_title) == settings.ae_title
    assert settings.ae_title.endswith("_SECTRA")
    assert (settings.remote_ae, settings.host, settings.port) == ("SECTRA", "localhost", 104)


def test_load_seeds_the_document_once_and_the_file_then_wins():
    assert SectraSettings.load() == SectraSettings()
    assert config.load_config("vendor_sectra")["remote_ae"] == "SECTRA"
    config.save_config("vendor_sectra", {**config.load_config("vendor_sectra"), "host": "pacs"})
    assert SectraSettings.load().host == "pacs"


def test_the_environment_fills_the_document_only_when_it_is_first_made(monkeypatch):
    monkeypatch.setenv(f"{ENV}HOST", "from-env")
    assert SectraSettings.load().host == "from-env"
    assert config.load_config("vendor_sectra")["host"] == "from-env"
    monkeypatch.setenv(f"{ENV}HOST", "later")
    assert SectraSettings.load().host == "from-env"


def test_peek_gives_what_load_would_and_creates_nothing(monkeypatch):
    monkeypatch.setenv(f"{ENV}PORT", "4242")
    assert SectraSettings.peek().port == 4242
    assert config.config_names() == []
    config.save_config("vendor_sectra", {"port": 11})
    assert SectraSettings.peek().port == 11


def test_settings_are_profile_scoped():
    profiles.create_profile("work")
    config.save_config("vendor_sectra", {"host": "work-pacs"}, "work")
    assert SectraSettings.load("work").host == "work-pacs"
    assert SectraSettings.load().host == "localhost"


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("port", 0),
        ("port", 70000),
        ("timeout", 0),
        ("host", ""),
        ("ae_title", "x" * 17),
        ("remote_ae", ""),
        ("unknown", 1),
    ],
)
def test_invalid_values_are_rejected(field, value):
    with pytest.raises(ValidationError):
        SectraSettings(**{field: value})


@pytest.mark.parametrize("make", ["load", "peek"])
def test_an_invalid_document_is_reported_by_field_without_its_value(make):
    config.save_config("vendor_sectra", {"port": "not-a-number"})
    with pytest.raises(ConfigInvalidError, match="vendor_sectra is invalid: port") as refused:
        getattr(SectraSettings, make)()
    assert "not-a-number" not in str(refused.value)


def test_an_invalid_environment_value_is_reported_and_nothing_is_written(monkeypatch):
    monkeypatch.setenv(f"{ENV}PORT", "not-a-number")
    with pytest.raises(ConfigInvalidError, match=rf"{ENV}\* .* port") as refused:
        SectraSettings.load()
    assert "not-a-number" not in str(refused.value)
    assert config.config_names() == []


# --- Sectra URL launch settings ------------------------------------------------------------


def test_launch_settings_default_to_not_set_up():
    settings = SectraSettings()
    assert settings.launch_shared_secret.get_secret_value() == ""
    assert settings.launch_url == ""
    assert (settings.mrn_integration_id, settings.acc_no_integration_id) == ("", "")
    assert (settings.max_age_seconds, settings.max_skew_seconds) == (300, 60)


@pytest.mark.parametrize("bad", ["short", "!!notbase64!!", "AAAA"])
def test_an_invalid_shared_secret_is_rejected_without_echoing_it(bad):
    with pytest.raises(ValidationError) as caught:
        SectraSettings(launch_shared_secret=bad)
    assert "launch_shared_secret" in str(caught.value)
    assert bad not in str(caught.value)
    with pytest.raises(ConfigInvalidError, match="launch_shared_secret") as refused:
        documents.check_document("vendor_sectra", {"launch_shared_secret": bad})
    assert bad not in str(refused.value)


def test_the_launch_url_must_be_http():
    assert SectraSettings(launch_url="https://pacs.example.test/x?").launch_url
    with pytest.raises(ValidationError, match="http"):
        SectraSettings(launch_url="ftp://pacs.example.test/")


def test_the_shared_secret_is_kept_in_the_document_and_hidden_when_shown(monkeypatch):
    monkeypatch.setenv(f"{ENV}LAUNCH_SHARED_SECRET", KEY_B64)
    settings = SectraSettings.load()
    assert settings.launch_shared_secret.get_secret_value() == KEY_B64
    assert config.load_config("vendor_sectra")["launch_shared_secret"] == KEY_B64
    assert documents.shown_document("vendor_sectra")["launch_shared_secret"] == config.REDACTED
    assert KEY_B64 not in repr(settings) and KEY_B64 not in str(settings)


def test_a_new_sectra_document_holds_every_setting():
    SectraSettings.load()
    assert set(config.load_config("vendor_sectra")) == set(SectraSettings.model_fields)


@pytest.mark.parametrize("field", ["max_age_seconds", "max_skew_seconds"])
@pytest.mark.parametrize("value", [-1, 1.5, "soon", 10**12, float("inf"), float("nan")], ids=str)
def test_a_time_limit_must_be_a_whole_number_of_seconds(field, value):
    with pytest.raises(ValidationError):
        SectraSettings(**{field: value})


def test_zero_is_an_allowed_time_limit():
    settings = SectraSettings(max_age_seconds=0, max_skew_seconds=0)
    assert (settings.max_age_seconds, settings.max_skew_seconds) == (0, 0)


def test_what_a_search_and_retrieval_need_is_empty_until_set():
    settings = SectraSettings()
    assert (settings.move_destination, settings.issuer_of_patient_id) == ("", "")
    given = {"move_destination": "ARCHIVE_1", "issuer_of_patient_id": " SITE-A "}
    set_up = SectraSettings(**given)
    assert (set_up.move_destination, set_up.issuer_of_patient_id) == ("ARCHIVE_1", "SITE-A")


@pytest.mark.parametrize(
    "value",
    [
        {"move_destination": "A/B"},
        {"move_destination": "A" * 17},
        {"issuer_of_patient_id": "a*b"},
        {"issuer_of_patient_id": "a?"},
        {"issuer_of_patient_id": "a\\b"},
        {"issuer_of_patient_id": "Zür"},
        {"issuer_of_patient_id": "a" * 65},
    ],
)
def test_a_destination_or_issuer_that_can_not_be_is_refused(value):
    [(name, given)] = value.items()
    with pytest.raises(ConfigInvalidError, match=name) as refused:
        documents.check_document("vendor_sectra", value)
    assert given not in str(refused.value)
