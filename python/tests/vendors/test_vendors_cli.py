"""`vendors sectra settings`, `status`, `launch`, `unseal`, `find` and `retrieve`."""

import json
import logging
import time
from collections.abc import Iterator

import pytest
from dicom.network import free_port
from typer.testing import CliRunner

from iamsupercb import config, paths, profiles
from iamsupercb.dicom.scp.server import start_scp
from iamsupercb.dicom.scp.settings import load_scp_settings
from iamsupercb.vendors import base
from iamsupercb.vendors.sectra import cli
from iamsupercb.vendors.sectra import query as sectra_query
from iamsupercb.vendors.sectra.launcher import LaunchRequest, secure
from iamsupercb.vendors.sectra.query import Found
from solitude.cli import app
from vendors import standin
from vendors.launcher_helpers import KEY_B64, unseal
from vendors.test_launcher_unseal import implementation

LAUNCH_URL = "https://pacs.example.test/uniview/#/apiLaunch"


@pytest.fixture(autouse=True)
def solitude() -> Iterator[None]:
    """Write documents where the command will read them, and put the log level back."""
    library = logging.getLogger("iamsupercb")
    before = library.level
    paths.use_app("solitude")
    yield
    library.setLevel(before)


class Result:
    """What a command did."""

    def __init__(self, *args: str) -> None:
        result = CliRunner().invoke(app, list(args))
        if result.exception and not isinstance(result.exception, SystemExit):
            raise result.exception
        self.code, self.out, self.err = result.exit_code, result.stdout, result.stderr


def run(*args: str) -> str:
    """Run a command that must succeed, and return what it printed."""
    result = Result(*args)
    assert result.code == 0, result.err
    return result.out


def refused(*args: str) -> str:
    """Run a command that must fail with one line, and return the line."""
    result = Result(*args)
    assert (result.code, result.out) == (1, ""), (result.code, result.out, result.err)
    assert result.err.count("\n") == 1, result.err
    return result.err


def sectra(*args: str) -> tuple[str, ...]:
    return ("vendors", "sectra", *args)


def set_up_launch(**extra: object) -> None:
    config.save_config(
        "vendor_sectra",
        {
            "launch_shared_secret": KEY_B64,
            "launch_url": LAUNCH_URL,
            "mrn_integration_id": "MRN_GRP",
            "acc_no_integration_id": "ACC_GRP",
            **extra,
        },
    )


def test_settings_prints_json_and_seeds_the_document():
    shown = json.loads(run(*sectra("settings")))
    assert (shown["remote_ae"], shown["ae_title"]) == ("SECTRA", "SOLITUDE_SECTRA")
    assert config.load_config("vendor_sectra")["port"] == 104


def test_settings_never_prints_the_shared_secret():
    set_up_launch()
    printed = run(*sectra("settings"))
    assert json.loads(printed)["launch_shared_secret"] == "<redacted>"
    assert json.loads(printed)["launch_url"] == LAUNCH_URL
    assert KEY_B64 not in printed
    assert KEY_B64 not in run("config", "show", "vendor_sectra")


def test_invalid_settings_are_one_line():
    config.save_config("vendor_sectra", {"port": 0})
    assert "port" in refused(*sectra("settings"))


def test_the_documents_are_checked_when_set():
    assert "there isn't" in refused("config", "set", "vendors", "--json", '{"enabled": ["no"]}')
    bad = '{"launch_shared_secret": "c2hvcnQ="}'
    line = refused("config", "set", "vendor_sectra", "--json", bad)
    assert "launch_shared_secret" in line and "c2hvcnQ=" not in line
    run("config", "set", "vendors", "--json", '{"enabled": ["sectra"]}')
    assert config.load_config("vendors") == {"enabled": ["sectra"]}


def test_the_commands_act_on_the_profile_named():
    profiles.create_profile("work")
    config.save_config("vendor_sectra", {"host": "work-pacs"}, "work")
    assert json.loads(run("-p", "work", *sectra("settings")))["host"] == "work-pacs"
    assert json.loads(run(*sectra("settings")))["host"] == "localhost"
    assert "nowhere" in refused("-p", "nowhere", *sectra("settings"))


@pytest.mark.parametrize(("reachable", "word"), [(True, "PASS"), (False, "FAIL")])
def test_status_exit_code_follows_reachability(monkeypatch, reachable, word):
    monkeypatch.setattr(
        base,
        "check_status",
        lambda settings: base.VendorStatus(settings.vendor, reachable, None, "detail"),
    )
    result = Result(*sectra("status"))
    assert result.code == (0 if reachable else 1)
    assert (result.out if reachable else result.err) == f"[{word}] detail\n"


def test_status_really_tries_the_connection():
    config.save_config("vendor_sectra", {"host": "127.0.0.1", "port": 1, "timeout": 2})
    assert refused(*sectra("status")).startswith("[FAIL]")


# --- launch ----------------------------------------------------------------------------------


def test_launch_prints_a_sealed_url_using_the_settings_defaults():
    set_up_launch()
    url = run(*sectra("launch", "--user-id", "u1", "--patient-id", "P1", "--accession", "A1"))
    assert url.startswith(LAUNCH_URL + "?sharedSecretEncryptedUrlQuery=")
    plain, _ = unseal(url.strip()[len(LAUNCH_URL) + 1 :])
    assert plain.startswith(
        "pat_id=P1&mrn_integration_id=MRN_GRP&acc_no=A1&acc_no_integration_id=ACC_GRP&user_id=u1"
    )


def test_launch_options_override_the_integration_ids():
    set_up_launch()
    url = run(
        *sectra("launch", "--user-id", "u1", "--patient-id", "P1"),
        *("--mrn-integration-id", "OTHER"),
    )
    plain, _ = unseal(url.strip().split("?", 1)[1])
    assert "mrn_integration_id=OTHER" in plain


@pytest.mark.parametrize(
    ("args", "message"),
    [
        (["--user-id", "u1"], "patient"),
        (["--user-id", "u1", "--patient-id", "a&b"], "must not contain"),
    ],
)
def test_launch_refuses_a_bad_request_in_one_line(args, message):
    set_up_launch()
    assert message in refused(*sectra("launch", *args))


def test_launch_without_a_secret_or_url_says_which():
    launch = sectra("launch", "--user-id", "u1", "--patient-id", "P1")
    assert "shared secret" in refused(*launch, "--mrn-integration-id", "G")
    set_up_launch(launch_url="")
    assert "launch URL" in refused(*launch)


# --- unseal ----------------------------------------------------------------------------------


def sealed(seconds_ago: float, **values: str) -> str:
    then = time.time() - seconds_ago
    request = LaunchRequest(
        **{"user_id": "u1", "patient_id": "P1", "mrn_integration_id": "G", **values}
    )
    return secure(request.plain_text(then), KEY_B64, now=then)


def test_unseal_prints_the_parameters_of_a_launch_url():
    set_up_launch()
    url = run(*sectra("launch", "--user-id", "u1", "--patient-id", "P1")).strip()
    printed = run(*sectra("unseal", url))
    assert printed.startswith("sealed at 20")
    for line in ("pat_id=P1", "mrn_integration_id=MRN_GRP", "user_id=u1"):
        assert line in printed.splitlines()


def test_unseal_does_not_let_what_was_sealed_drive_the_terminal():
    set_up_launch()
    printed = run(*sectra("unseal", secure("pat_id=P\x1b[2J\rX&\x07=1", KEY_B64)))
    assert "pat_id=P?[2J?X" in printed and "?=1" in printed
    assert "\x1b" not in printed and "\x07" not in printed


def test_unseal_names_the_failing_stage():
    set_up_launch()
    assert refused(*sectra("unseal", "not base64!")).startswith("[encoding]")


def test_unseal_refuses_an_old_url_unless_any_age():
    set_up_launch()
    old = secure("pat_id=P1&user_id=u1", KEY_B64, now=1000)
    line = refused(*sectra("unseal", old))
    assert line.startswith("[expired]") and "pat_id" not in line
    assert "sealed at 1970-01-01 00:16:40 UTC" in run(*sectra("unseal", old, "--any-age"))


def test_unseal_without_a_secret_is_one_line():
    assert "No shared secret" in refused(*sectra("unseal", "AAAA"))


def test_unseal_follows_the_max_age_setting_and_the_option_overrides_it():
    query = sealed(3600)
    set_up_launch()  # no max_age_seconds: the default applies
    assert "at most 300" in refused(*sectra("unseal", query))
    set_up_launch(max_age_seconds=7200)
    assert "pat_id=P1" in run(*sectra("unseal", query))
    assert "at most 60" in refused(*sectra("unseal", query, "--max-age", "60"))
    assert "pat_id=P1" in run(*sectra("unseal", query, "--any-age"))


@pytest.mark.parametrize("value", ["nan", "inf", "-1"])
def test_unseal_refuses_a_max_age_that_would_switch_the_check_off(value):
    set_up_launch()
    result = Result(*sectra("unseal", sealed(10**8), "--max-age", value))
    assert result.code != 0
    assert "pat_id" not in result.out + result.err


def test_unseal_notes_what_another_implementation_got_wrong():
    set_up_launch()
    result = Result(*sectra("unseal", implementation(utc_bit=False), "--any-age"))
    assert result.code == 0, result.err
    assert "DateTimeKind.Utc" in result.err and "pat_id=P1" in result.out


def test_a_nonsensical_sealed_time_is_shown_as_seconds():
    assert cli._shown_time(1e20) == "100000000000000000000 seconds from the Unix epoch"


@pytest.fixture
def stand_in() -> Iterator[None]:
    """A stand-in for Sectra that is listening, with made-up studies."""
    standin.configure(free_port())
    listener = start_scp(load_scp_settings())
    yield
    listener.stop()


def test_find_prints_each_study_and_how_many(stand_in: None):
    lines = run(*sectra("find", "--patient-name", "Zzpatient*")).splitlines()
    assert lines[-1] == "found=2"
    assert lines[0].startswith("StudyDate=20260304 ")
    assert lines[1] == (
        "StudyDate=20260102 StudyTime=090000 ModalitiesInStudy=CT AccessionNumber=ZZACC-1 "
        "PatientID=ZZMRN-1 IssuerOfPatientID= PatientName=Zzpatient^Jane "
        "StudyDescription=Made-up chest Instances= StudyInstanceUID=2.1"
    )


def test_find_by_each_option(stand_in: None):
    for option, value in (
        ("--patient-id", "ZZMRN-2"),
        ("--accession", "ZZACC-2"),
        ("--study-date", "20260304"),
        ("--modality", "MR"),
    ):
        assert run(*sectra("find", option, value)).endswith("found=1\n"), option


def test_nothing_found_says_that_too_much_also_finds_nothing(stand_in: None):
    result = Result(*sectra("find", "--patient-id", "nobody"))
    assert (result.code, result.out) == (0, "found=0\n")
    assert "more studies match than its limit" in result.err


def test_find_says_when_more_matched_than_it_shows(stand_in: None, monkeypatch):
    monkeypatch.setattr(sectra_query, "MOST_STUDIES", 1)
    result = Result(*sectra("find", "--patient-name", "Zzpatient*"))
    assert (result.code, result.out.splitlines()[-1]) == (0, "found=1")
    assert "only the newest 1 are shown" in result.err


def test_find_needs_something_to_search_by():
    assert "at least one of" in refused(*sectra("find"))


def test_retrieve_brings_a_study_into_the_profiles_archive(stand_in: None):
    out = run(*sectra("retrieve", "--study-instance-uid", "2.1"))
    assert out == "destination=SOLITUDE completed=2 failed=0 warning=0\n"
    assert standin.received() == ["2.1.1.1", "2.1.1.2"]


def test_retrieve_of_a_study_that_is_not_there_is_a_failure(stand_in: None):
    result = Result(*sectra("retrieve", "--study-instance-uid", "9.9"))
    assert (result.code, result.out) == (1, "destination=SOLITUDE completed=0 failed=0 warning=0\n")
    assert result.err == "[FAIL] Sectra sent nothing: it may not have this study.\n"


def test_retrieve_needs_a_study_uid():
    assert "Study Instance UID" in refused(*sectra("retrieve", "--study-instance-uid", "2.*"))


def test_retrieve_uses_the_profile_of_the_command(stand_in: None):
    profiles.create_profile("work")
    config.save_config("vendor_sectra", config.load_config("vendor_sectra"), "work")
    line = refused("-p", "work", *sectra("retrieve", "--study-instance-uid", "2.1"))
    assert "no AE title of this server serves the profile work" in line


def test_find_says_when_some_of_an_answer_cannot_be_read(monkeypatch):
    monkeypatch.setattr(sectra_query, "search", lambda *given, **more: Found([], unreadable=True))
    result = Result(*sectra("find", "--patient-id", "1"))
    assert (result.code, result.out) == (1, "found=0\n")
    assert "[FAIL] some of what Sectra sent can't be read" in result.err
