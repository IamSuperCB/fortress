"""`informatics settings`, `status`, `find` and `retrieve`."""

import json
import logging
from collections.abc import Iterator

import pytest
from dicom.network import free_port
from typer.testing import CliRunner

from iamsupercb import config, paths, profiles
from iamsupercb.dicom.scp.server import start_scp
from iamsupercb.dicom.scp.settings import load_scp_settings
from iamsupercb.informatics import query as archive_query
from iamsupercb.informatics.query import Found
from informatics import standin
from solitude.cli import app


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


def informatics(*args: str) -> tuple[str, ...]:
    return ("informatics", *args)


def test_settings_prints_json_and_seeds_the_document():
    shown = json.loads(run(*informatics("settings")))
    assert (shown["remote_ae"], shown["ae_title"]) == ("ARCHIVE", "SOLITUDE_INFO")
    assert config.load_config("informatics")["port"] == 104


def test_the_document_is_checked_when_set():
    line = refused("config", "set", "informatics", "--json", '{"port": 0}')
    assert "port" in line
    run("config", "set", "informatics", "--json", '{"host": "archive"}')
    assert json.loads(run(*informatics("settings")))["host"] == "archive"


def test_the_commands_act_on_the_profile_named():
    profiles.create_profile("work")
    config.save_config("informatics", {"host": "work-archive"}, "work")
    assert json.loads(run("-p", "work", *informatics("settings")))["host"] == "work-archive"
    assert json.loads(run(*informatics("settings")))["host"] == "localhost"


def test_status_really_tries_the_connection():
    config.save_config("informatics", {"host": "127.0.0.1", "port": free_port(), "timeout": 2})
    assert refused(*informatics("status")).startswith("[FAIL]")


@pytest.fixture
def stand_in() -> Iterator[None]:
    """A stand-in for an archive that is listening, with made-up studies."""
    standin.configure(free_port())
    listener = start_scp(load_scp_settings())
    yield
    listener.stop()


def test_status_passes_when_the_archive_answers(stand_in: None):
    assert run(*informatics("status")).startswith("[PASS] ARCHIVE")


def test_find_prints_each_study_and_how_many(stand_in: None):
    lines = run(*informatics("find", "--patient-name", "Zzpatient*")).splitlines()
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
        assert run(*informatics("find", option, value)).endswith("found=1\n"), option


def test_nothing_found_says_that_too_much_also_finds_nothing(stand_in: None):
    result = Result(*informatics("find", "--patient-id", "nobody"))
    assert (result.code, result.out) == (0, "found=0\n")
    assert "more studies match than their limit" in result.err


def test_find_says_when_more_matched_than_it_shows(stand_in: None, monkeypatch):
    monkeypatch.setattr(archive_query, "MOST_STUDIES", 1)
    result = Result(*informatics("find", "--patient-name", "Zzpatient*"))
    assert (result.code, result.out.splitlines()[-1]) == (0, "found=1")
    assert "only the newest 1 are shown" in result.err


def test_find_needs_something_to_search_by():
    assert "at least one of" in refused(*informatics("find"))


def test_retrieve_brings_a_study_into_the_profiles_archive(stand_in: None):
    out = run(*informatics("retrieve", "--study-instance-uid", "2.1"))
    assert out == "destination=SOLITUDE completed=2 failed=0 warning=0\n"
    assert standin.received() == ["2.1.1.1", "2.1.1.2"]


def test_retrieve_of_a_study_that_is_not_there_is_a_failure(stand_in: None):
    result = Result(*informatics("retrieve", "--study-instance-uid", "9.9"))
    assert (result.code, result.out) == (1, "destination=SOLITUDE completed=0 failed=0 warning=0\n")
    assert result.err == "[FAIL] The archive sent nothing: it may not have this study.\n"


def test_retrieve_needs_a_study_uid():
    assert "Study Instance UID" in refused(*informatics("retrieve", "--study-instance-uid", "2.*"))


def test_retrieve_uses_the_profile_of_the_command(stand_in: None):
    profiles.create_profile("work")
    config.save_config("informatics", config.load_config("informatics"), "work")
    line = refused("-p", "work", *informatics("retrieve", "--study-instance-uid", "2.1"))
    assert "no AE title of this server serves the profile work" in line


def test_find_says_when_some_of_an_answer_cannot_be_read(monkeypatch):
    monkeypatch.setattr(archive_query, "search", lambda *given, **more: Found([], unreadable=True))
    result = Result(*informatics("find", "--patient-id", "1"))
    assert (result.code, result.out) == (1, "found=0\n")
    assert "[FAIL] some of what the archive sent can't be read" in result.err
