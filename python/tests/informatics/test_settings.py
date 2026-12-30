"""The `informatics` document: defaults, seeding and validation."""

import pytest

from iamsupercb import config, documents, paths, profiles
from iamsupercb.dicom.remote import validate_ae_title
from iamsupercb.errors import ConfigInvalidError
from iamsupercb.informatics.settings import InformaticsSettings

#: The settings name their AE title after the app, so one must be chosen.
pytestmark = pytest.mark.usefixtures("app_root")

ENV = "IAMSUPERCB_INFORMATICS_"


@pytest.mark.parametrize("app", ["solitude", "multitude", "testapp"])
def test_the_default_titles_are_usable_in_every_app(app):
    paths.use_app(app)
    settings = InformaticsSettings()
    assert validate_ae_title(settings.ae_title) == settings.ae_title
    assert settings.ae_title == f"{app.upper()}_INFO"
    assert (settings.remote_ae, settings.host, settings.port) == ("ARCHIVE", "localhost", 104)
    assert (settings.move_destination, settings.issuer_of_patient_id) == ("", "")


def test_the_environment_fills_the_document_only_when_it_is_first_made(monkeypatch):
    monkeypatch.setenv(f"{ENV}HOST", "from-env")
    assert InformaticsSettings.peek().host == "from-env"
    assert config.config_names() == []
    assert InformaticsSettings.load().host == "from-env"
    monkeypatch.setenv(f"{ENV}HOST", "later")
    assert InformaticsSettings.load().host == "from-env"


def test_a_new_document_holds_every_setting():
    InformaticsSettings.load()
    assert set(config.load_config("informatics")) == set(InformaticsSettings.model_fields)


def test_settings_are_profile_scoped():
    profiles.create_profile("work")
    config.save_config("informatics", {"host": "work-archive"}, "work")
    assert InformaticsSettings.load("work").host == "work-archive"
    assert InformaticsSettings.load().host == "localhost"


def test_a_destination_and_an_issuer_are_kept():
    given = {"move_destination": "ARCHIVE_1", "issuer_of_patient_id": " SITE-A "}
    set_up = InformaticsSettings(**given)
    assert (set_up.move_destination, set_up.issuer_of_patient_id) == ("ARCHIVE_1", "SITE-A")


@pytest.mark.parametrize(
    "value",
    [
        {"port": "not-a-number"},
        {"move_destination": "A/B"},
        {"move_destination": "A" * 17},
        {"issuer_of_patient_id": "a*b"},
        {"issuer_of_patient_id": "a?"},
        {"issuer_of_patient_id": "a\\b"},
        {"issuer_of_patient_id": "Zür"},
        {"issuer_of_patient_id": "a" * 65},
    ],
)
def test_what_can_not_be_is_refused_without_its_value(value):
    [(name, given)] = value.items()
    with pytest.raises(ConfigInvalidError, match=name) as refused:
        documents.check_document("informatics", value)
    assert given not in str(refused.value)
