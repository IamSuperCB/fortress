"""The listener's settings document, and the changes that can be made to it."""

import json
import logging
import threading
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from iamsupercb import config, paths, profiles
from iamsupercb.dicom.errors import DicomConflictError, DicomNotFoundError, InvalidValueError
from iamsupercb.dicom.scp import ae_titles
from iamsupercb.dicom.scp.settings import (
    ensure_document,
    load_scp_settings,
    titles_serving,
    validate_document,
)
from iamsupercb.errors import ConfigInvalidError, ProfileError
from solitude.cli import app as solitude


def document() -> dict:
    """The document as it is on disk."""
    return config.load_config("dicom_scp", paths.CORE)


def document_bytes() -> bytes:
    """The document's file."""
    return config.config_path("dicom_scp", paths.CORE).read_bytes()


@pytest.mark.parametrize(
    ("app", "port", "title"), [("solitude", 11112, "SOLITUDE"), ("multitude", 11113, "MULTITUDE")]
)
def test_the_defaults_are_safe(app: str, port: int, title: str) -> None:
    """Off, on the loopback, and an AE title that refuses everyone."""
    paths.use_app(app)
    settings = load_scp_settings()
    assert (settings.enabled, settings.host, settings.port) == (False, "127.0.0.1", port)
    assert list(settings.ae_titles) == [title]
    entry = settings.ae_titles[title]
    assert (entry.profile, entry.allowed_callers, entry.allow_any_caller) == ("default", [], False)
    assert not entry.admits("ANYONE", "127.0.0.1")
    assert settings.tls_require_client_cert
    assert settings.min_free_mb == 1024


def test_the_environment_seeds_once(app_root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Then the document is the truth. AE titles don't come from the environment."""
    monkeypatch.setenv("IAMSUPERCB_DICOM_SCP_PORT", "12000")
    monkeypatch.setenv("IAMSUPERCB_DICOM_SCP_ENABLED", "true")
    monkeypatch.setenv("IAMSUPERCB_DICOM_SCP_TRANSFER_SYNTAXES", "RLELossless")
    monkeypatch.setenv("IAMSUPERCB_DICOM_SCP_AE_TITLES", "nonsense")
    settings = load_scp_settings()
    assert (settings.port, settings.enabled) == (12000, True)
    assert settings.transfer_syntaxes == ["1.2.840.10008.1.2.5"]
    assert list(settings.ae_titles) == ["TESTAPP"]
    monkeypatch.setenv("IAMSUPERCB_DICOM_SCP_PORT", "12001")
    assert load_scp_settings().port == 12000


def test_a_bad_environment_value_is_named(app_root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The field, never the value."""
    monkeypatch.setenv("IAMSUPERCB_DICOM_SCP_PORT", "SECRET")
    with pytest.raises(ConfigInvalidError, match="environment settings are invalid: port$"):
        load_scp_settings()


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("{not json", "config document dicom_scp is not JSON"),
        ('{"prot": 1}', "config document dicom_scp is invalid: prot"),
        ('{"ae_titles": {"A/B": {"profile": "default"}}}', "invalid: ae_titles$|A/B|ae_titles"),
        ('{"ae_titles": {"A": {"profile": "default", "allowed_caller": []}}}', "allowed_caller"),
        ('{"tls_cafile": "ca.pem"}', "need tls_certfile"),
        ('{"port": 70000}', "invalid: port"),
    ],
)
def test_a_bad_document(app_root: Path, text: str, message: str) -> None:
    """A malformed or misspelt one is refused, not half used."""
    path = config.config_path("dicom_scp", paths.CORE)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    with pytest.raises(ConfigInvalidError, match=message):
        load_scp_settings()
    assert path.read_text(encoding="utf-8") == text


def test_a_caller_and_any_caller_can_not_both_be_set() -> None:
    """Which of the two was meant can't be told."""
    paths.use_app("solitude")
    entry = {
        "profile": "default",
        "allow_any_caller": True,
        "allowed_callers": [{"ae_title": "CT1"}],
    }
    with pytest.raises(ConfigInvalidError):
        validate_document({"ae_titles": {"A": entry}})


def test_ensure_document_completes_and_changes_nothing(app_root: Path) -> None:
    """What was written stays as it was written."""
    given = {
        "port": "12000",
        "transfer_syntaxes": ["RLELossless"],
        "ae_titles": {"A": {"profile": "default"}},
    }
    config.save_config("dicom_scp", given, paths.CORE)
    ensure_document()
    found = document()
    assert found["port"] == "12000"
    assert found["transfer_syntaxes"] == ["RLELossless"]
    assert found["enabled"] is False
    assert found["ae_titles"]["A"]["allowed_callers"] == []
    assert list(found["ae_titles"]) == ["A"]
    before = document_bytes()
    ensure_document()
    assert document_bytes() == before


def test_null_syntaxes_are_the_listeners_own(app_root: Path) -> None:
    """An earlier generation wrote them so. The document reads, and a change writes a list."""
    entry = {"profile": "default", "transfer_syntaxes": None, "repo_type": None}
    config.save_config("dicom_scp", {"ae_titles": {"A": entry}}, paths.CORE)
    found = load_scp_settings().ae_titles["A"]
    assert (found.transfer_syntaxes, found.repo_type) == ([], None)
    ae_titles.set_enabled(True)
    assert document()["ae_titles"]["A"]["transfer_syntaxes"] == []


def test_every_null_an_earlier_generation_may_have_written(app_root: Path) -> None:
    """Each is that field left unset."""
    peer = {"ae_title": "W", "host": "10.0.0.7", "port": 104, "transfer_syntaxes": None}
    entry = {
        "profile": "default",
        "allowed_callers": [{"ae_title": "CT1", "host": None}],
        "move_destinations": [peer],
        "transfer_syntaxes": None,
        "repo_type": None,
    }
    unset = ("transfer_syntaxes", "repo_type", "tls_certfile", "tls_keyfile", "tls_cafile")
    config.save_config("dicom_scp", {**dict.fromkeys(unset), "ae_titles": {"A": entry}}, paths.CORE)
    found = load_scp_settings()
    assert (found.transfer_syntaxes, found.repo_type) == ([], "hierarchical")
    assert (found.tls_certfile, found.tls_keyfile, found.tls_cafile) == ("", "", "")
    title = found.ae_titles["A"]
    assert title.allowed_callers[0].host == ""
    assert title.move_destinations[0].transfer_syntaxes == []


@pytest.mark.parametrize(
    "where",
    ["enabled", "min_free_mb", "allowed_callers", "move_destinations", "allow_any_caller", "tls"],
)
def test_a_null_for_what_may_be_left_out_is_left_out(app_root: Path, where: str) -> None:
    """As the README says. A `tls` of `null` used to stop the listener."""

    def document(null: bool) -> dict:
        peer = {"ae_title": "W", "host": "10.0.0.7", "port": 104}
        entry: dict = {"profile": "default"}
        value: dict = {"ae_titles": {"A": entry}}
        if where == "tls":
            entry["move_destinations"] = [peer | ({"tls": None} if null else {})]
        elif null:
            (value if where in ("enabled", "min_free_mb") else entry)[where] = None
        return value

    assert validate_document(document(null=True)) == validate_document(document(null=False))


@pytest.mark.parametrize("field", ["port", "timeout", "host"])
def test_other_nulls_are_still_refused(app_root: Path, field: str) -> None:
    """A field that was never optional is not guessed at."""
    with pytest.raises(ConfigInvalidError, match=field):
        validate_document({field: None})


def test_an_empty_list_of_ae_titles_stays_empty(app_root: Path) -> None:
    """Removing the last one is not undone."""
    ae_titles.remove_ae_title("TESTAPP")
    assert ensure_document().ae_titles == {}


def test_each_change_returns_before_and_after(app_root: Path) -> None:
    """And is in the document."""
    before, after = ae_titles.set_enabled(True)
    assert (before.enabled, after.enabled, document()["enabled"]) == (False, True, True)
    _, after = ae_titles.change_settings(port=12000, host="0.0.0.0")
    assert (after.port, after.host) == (12000, "0.0.0.0")

    profiles.create_profile("Work")
    ae_titles.put_ae_title("WORK", {"profile": "work"}, new=True)
    assert document()["ae_titles"]["WORK"]["profile"] == "Work"  # as the folder is spelled

    ae_titles.add_callers("WORK", [{"ae_title": "CT1"}, {"ae_title": "CT2", "host": "10.0.0.5"}])
    _, after = ae_titles.add_callers("WORK", [{"ae_title": "CT1"}])
    assert [caller.ae_title for caller in after.ae_titles["WORK"].allowed_callers] == ["CT1", "CT2"]
    _, after = ae_titles.remove_callers("WORK", [{"ae_title": "CT2"}])
    assert [caller.ae_title for caller in after.ae_titles["WORK"].allowed_callers] == ["CT1"]
    ae_titles.remove_callers("WORK", [{"ae_title": "CT1"}])
    _, after = ae_titles.open_to_any_caller("WORK")
    assert after.ae_titles["WORK"].allow_any_caller
    _, after = ae_titles.open_to_any_caller("WORK", False)
    assert not after.ae_titles["WORK"].allow_any_caller

    ae_titles.add_destination("WORK", {"ae_title": "PACS", "host": "pacs.local", "port": 104})
    _, after = ae_titles.remove_destinations("WORK", ["PACS"])
    assert after.ae_titles["WORK"].move_destinations == []
    _, after = ae_titles.remove_ae_title("WORK")
    assert list(after.ae_titles) == ["TESTAPP"]


def test_removing_a_caller_for_one_host(app_root: Path) -> None:
    """Without a host every entry of the title goes."""
    hosts = [{"ae_title": "CT1", "host": "10.0.0.1"}, {"ae_title": "CT1", "host": "10.0.0.2"}]
    ae_titles.add_callers("TESTAPP", hosts)
    _, after = ae_titles.remove_callers("TESTAPP", [hosts[0]])
    assert [caller.host for caller in after.ae_titles["TESTAPP"].allowed_callers] == ["10.0.0.2"]
    ae_titles.add_callers("TESTAPP", [hosts[0]])
    _, after = ae_titles.remove_callers("TESTAPP", [{"ae_title": "CT1"}])
    assert after.ae_titles["TESTAPP"].allowed_callers == []


DESTINATION = {"ae_title": "PACS", "host": "pacs.local", "port": 104}


@pytest.mark.parametrize(
    ("change", "error"),
    [
        (lambda: ae_titles.put_ae_title("A/B", {"profile": "default"}), InvalidValueError),
        (lambda: ae_titles.put_ae_title("A" * 17, {"profile": "default"}), InvalidValueError),
        (lambda: ae_titles.put_ae_title("NEW", {"profile": "nobody"}), ProfileError),
        (lambda: ae_titles.put_ae_title("NEW", {"profle": "default"}), InvalidValueError),
        (
            lambda: ae_titles.put_ae_title("TESTAPP", {"profile": "default"}, new=True),
            DicomConflictError,
        ),
        (
            lambda: ae_titles.put_ae_title("NEW", {"profile": "default"}, new=False),
            DicomNotFoundError,
        ),
        (lambda: ae_titles.remove_ae_title("NEW"), DicomNotFoundError),
        (lambda: ae_titles.add_callers("NEW", [{"ae_title": "CT1"}]), DicomNotFoundError),
        (
            lambda: ae_titles.add_callers("TESTAPP", [{"ae_title": "X", "host": "a.example"}]),
            InvalidValueError,
        ),
        (lambda: ae_titles.open_to_any_caller("TESTAPP"), DicomConflictError),
        (lambda: ae_titles.add_callers("OPEN", [{"ae_title": "CT2"}]), DicomConflictError),
        (
            lambda: ae_titles.remove_callers("TESTAPP", [{"ae_title": "CT1"}, {"ae_title": "NO"}]),
            DicomNotFoundError,
        ),
        (lambda: ae_titles.add_destination("TESTAPP", DESTINATION), DicomConflictError),
        (lambda: ae_titles.remove_destinations("TESTAPP", ["PACS", "NO"]), DicomNotFoundError),
        (lambda: ae_titles.change_settings(port=0), InvalidValueError),
        (lambda: ae_titles.change_settings(prot=1), InvalidValueError),
        (lambda: ae_titles.change_settings(ae_titles={}), InvalidValueError),
        (lambda: ae_titles.change_settings(tls_keyfile="key.pem"), InvalidValueError),
    ],
)
def test_a_refused_change_writes_nothing(app_root: Path, change, error: type) -> None:
    """The document stays as it was."""
    ae_titles.add_callers("TESTAPP", [{"ae_title": "CT1"}])
    ae_titles.add_destination("TESTAPP", DESTINATION)
    ae_titles.put_ae_title("OPEN", {"profile": "default", "allow_any_caller": True})
    before = document_bytes()
    with pytest.raises(error):
        change()
    assert document_bytes() == before


def test_changes_at_the_same_time_are_all_kept(app_root: Path) -> None:
    """Each reads what the last one wrote."""
    load_scp_settings()
    added = [
        threading.Thread(target=ae_titles.add_callers, args=("TESTAPP", [{"ae_title": f"C{n}"}]))
        for n in range(20)
    ]
    for thread in added:
        thread.start()
    for thread in added:
        thread.join()
    assert len(document()["ae_titles"]["TESTAPP"]["allowed_callers"]) == 20


def test_a_served_profile_can_not_be_deleted(app_root: Path) -> None:
    """Until no AE title serves it. It can still be reset."""
    profiles.create_profile("work")
    ae_titles.put_ae_title("WORK", {"profile": "work"})
    ae_titles.put_ae_title("WORK2", {"profile": "work"})
    assert titles_serving("WORK") == ["WORK", "WORK2"]
    with pytest.raises(ProfileError, match="served by the DICOM SCP as WORK, WORK2"):
        profiles.check_removable("work", delete=True)
    with pytest.raises(ProfileError, match="served by the DICOM SCP"):
        profiles.delete_profile("work")
    profiles.reset_profile("work")
    ae_titles.remove_ae_title("WORK")
    ae_titles.remove_ae_title("WORK2")
    profiles.delete_profile("work")
    assert "work" not in profiles.profile_names()


def test_deleting_checks_again_under_the_lock(
    app_root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An AE title can be given to the profile while a command asks "are you sure?"."""
    profiles.create_profile("work")
    check = profiles.check_removable

    def then_served(name: str, *, delete: bool) -> str:
        found = check(name, delete=delete)
        ae_titles.put_ae_title("WORK", {"profile": "work"})
        return found

    monkeypatch.setattr(profiles, "check_removable", then_served)
    with pytest.raises(ProfileError, match="served by the DICOM SCP as WORK"):
        profiles.delete_profile("work")
    assert "work" in profiles.profile_names()


def test_a_broken_document_keeps_profiles(app_root: Path) -> None:
    """Whether one is served can't be told."""
    profiles.create_profile("work")
    config.save_config("dicom_scp", {"prot": 1}, paths.CORE)
    with pytest.raises(ConfigInvalidError):
        profiles.delete_profile("work")
    assert "work" in profiles.profile_names()


def test_the_document_is_private(app_root: Path) -> None:
    """It names files and addresses."""
    ae_titles.set_enabled(True)
    path = config.config_path("dicom_scp", paths.CORE)
    assert path.stat().st_mode & 0o777 == 0o600
    assert json.loads(path.read_text(encoding="utf-8"))["enabled"] is True


@pytest.fixture
def cli() -> Iterator[Callable[..., Any]]:
    """Run a `solitude` command, putting the log level back afterwards."""
    library = logging.getLogger("iamsupercb")
    before = library.level
    paths.use_app("solitude")
    yield lambda *args: CliRunner().invoke(solitude, list(args))
    library.setLevel(before)


def test_config_set_checks_the_document(cli: Callable[..., Any]) -> None:
    """A misspelt field is refused and nothing is written."""
    assert cli("core", "config", "set", "dicom_scp", "--json", '{"enabled": true}').exit_code == 0
    refused = cli("core", "config", "set", "dicom_scp", "--json", '{"enabld": false}')
    assert (refused.exit_code, "enabld" in refused.stderr) == (1, True)
    assert json.loads(cli("core", "config", "show", "dicom_scp").stdout) == {"enabled": True}
    refused = cli("config", "set", "dicom_scu", "--json", '{"ae_title": "A/B"}')
    assert (refused.exit_code, "ae_title" in refused.stderr) == (1, True)


def test_the_profile_command_says_why(cli: Callable[..., Any]) -> None:
    """Before asking for confirmation."""
    cli("profile", "create", "work")
    ae_titles.put_ae_title("WORK", {"profile": "work"})
    refused = cli("profile", "delete", "work")
    assert refused.exit_code == 1
    assert "profile work is served by the DICOM SCP as WORK" in refused.stderr
    assert "Delete profile" not in refused.stdout
