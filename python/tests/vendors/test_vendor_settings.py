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
    documents_of = {name: settings.document for name, settings in VENDORS.items()}
    assert documents_of == {
        "sectra": "vendor_sectra",
        "philips": "vendor_philips_hue",
        "lutron": "vendor_lutron_caseta",
    }
    assert all(settings.vendor == name for name, settings in VENDORS.items())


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
        (
            {"enabled": ["secret-name"]},
            "names a vendor there isn't: they are sectra, philips, lutron",
        ),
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


@pytest.mark.parametrize(
    "good",
    ["", "https://pacs.example.test/uniview/#/apiLaunch", "HTTP://localhost:8000/x%20y"],
)
def test_a_launch_url_a_query_can_follow_is_kept(good):
    assert SectraSettings(launch_url=good).launch_url == good


@pytest.mark.parametrize(
    "bad",
    ["ftp://pacs.example.test/", "https://", "https://h/x?", "https://h/x?a=1", "https://h/a b"]
    + ["https://h/x ", "https://h/x\n", "https://h/\x80"],
)
def test_a_launch_url_that_would_build_a_broken_address_is_refused(bad):
    with pytest.raises(ValidationError, match="http"):
        SectraSettings(launch_url=bad)


@pytest.mark.parametrize("field", ["mrn_integration_id", "acc_no_integration_id"])
def test_an_integration_id_is_held_to_what_an_identifier_is(field):
    for good in ("", "GRP", " GRP ", "x" * 200):  # a launch trims it
        assert getattr(SectraSettings(**{field: good}), field) == good
    for bad in ("A&B", "A B", "a%b", "a\x9fb", "x" * 201):
        with pytest.raises(ValidationError, match=field):
            SectraSettings(**{field: bad})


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


def test_a_document_an_earlier_version_wrote_still_loads_and_is_left_as_it_was():
    written = {**SectraSettings().document_values(), "launch_shared_secret": KEY_B64}
    old = {**written, "move_destination": "", "issuer_of_patient_id": ""}
    config.save_config("vendor_sectra", old)
    for settings in (SectraSettings.load(), SectraSettings.peek()):
        assert settings.launch_shared_secret.get_secret_value() == KEY_B64
    assert set(documents.shown_document("vendor_sectra")) == set(written)
    assert config.load_config("vendor_sectra") == old


@pytest.mark.parametrize("field", ["move_destination", "issuer_of_patient_id"])
def test_what_a_search_needs_is_not_a_vendors_any_more(field):
    with pytest.raises(ConfigInvalidError, match=f"{field} moved to the informatics") as refused:
        documents.check_document("vendor_sectra", {field: "OLD-VALUE"})
    assert "OLD-VALUE" not in str(refused.value)
