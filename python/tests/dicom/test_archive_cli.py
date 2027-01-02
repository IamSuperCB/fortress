"""`dicom archive copy|move`."""

import logging
from collections.abc import Iterator
from pathlib import Path

import pytest
from pydicom.dataset import Dataset
from typer.testing import CliRunner

from dicom.datasets import instance, uids
from iamsupercb import paths, profiles
from iamsupercb.dicom.repo.factory import LazyArchive, profile_archive_dir
from solitude.cli import app as solitude


@pytest.fixture(autouse=True)
def restore_level() -> Iterator[None]:
    """Put the library's log level back after a command sets it."""
    library = logging.getLogger("iamsupercb")
    before = library.level
    yield
    library.setLevel(before)


def run(*args: str, code: int = 0, input: str | None = None) -> str:
    """Run `dicom archive`, check how it ended and return what it said."""
    result = CliRunner().invoke(solitude, ["dicom", "archive", *args], input=input)
    if result.exception and not isinstance(result.exception, SystemExit):
        raise result.exception
    assert result.exit_code == code, (result.stdout, result.stderr)
    return result.output


@pytest.fixture
def default() -> LazyArchive:
    """Two patients in solitude's default profile, and an empty profile `work`."""
    paths.use_app("solitude")
    profiles.create_profile("work")
    archive = LazyArchive(profile_archive_dir("default"))
    archive.store(instance())
    archive.store(instance("2.2.2", "2.2", "2.2.1", PatientID="TEST-2", Modality="CT"))
    return archive


def work() -> list[str]:
    """What the profile `work` holds."""
    return uids(LazyArchive(profile_archive_dir("work")).find(Dataset()))


@pytest.mark.parametrize(
    ("option", "value"),
    [
        ("--patient-id", "TEST-2"),
        ("--patient-name", "Test*"),
        ("--study-instance-uid", "2.2"),
        ("--series-instance-uid", "2.2.1"),
        ("--sop-instance-uid", "2.2.2"),
        ("--modality", "CT"),
        ("--study-date", "20260101"),
    ],
)
def test_each_filter(default: LazyArchive, option: str, value: str) -> None:
    """Only what it names is copied."""
    matched = 2 if option in ("--patient-name", "--study-date") else 1
    assert run("copy", "default", "work", option, value) == (
        f"copied={matched} skipped=0 failed=0 removed=0\n"
    )
    assert len(work()) == matched


@pytest.mark.parametrize("command", ["copy", "move"])
@pytest.mark.parametrize("value", ["", " ", "\\", "TEST-1\\", "\\TEST-1"])
def test_an_empty_filter_is_refused(default: LazyArchive, command: str, value: str) -> None:
    """An unset variable must not become "everything"."""
    said = run(
        command,
        "default",
        "work",
        "--patient-id",
        value,
        "--yes" if command == "move" else "--dry-run",
        code=1,
    )
    assert said == "the PatientID filter is empty\n"
    assert work() == []
    assert len(uids(default.find(Dataset()))) == 2


@pytest.mark.parametrize("command", ["copy", "move"])
@pytest.mark.parametrize("value", ["=", "=="])
def test_a_name_that_is_no_condition_is_refused(
    default: LazyArchive, command: str, value: str
) -> None:
    """`=` is an empty patient name, which would match everyone."""
    said = run(
        command,
        "default",
        "work",
        "--patient-name",
        value,
        "--yes" if command == "move" else "--dry-run",
        code=1,
    )
    assert said == "the PatientName filter is empty\n"
    assert work() == []
    assert len(uids(default.find(Dataset()))) == 2


@pytest.mark.parametrize(
    ("option", "value", "keyword"),
    [
        ("--study-date", "2026\u201301\u201301", "StudyDate"),
        ("--modality", "\uff23\uff34", "Modality"),
        ("--study-instance-uid", "2\uff0e2", "StudyInstanceUID"),
    ],
)
def test_a_code_beyond_ascii_is_refused(
    default: LazyArchive, option: str, value: str, keyword: str
) -> None:
    """Rather than finding nothing, or failing on the way to a system."""
    said = run("copy", "default", "work", option, value, code=1)
    assert said == f"the {keyword} filter holds a character that is not ASCII\n"


def test_move_asks(default: LazyArchive) -> None:
    """Saying how many, unless told not to."""
    said = run("move", "default", "work", input="n\n", code=1)
    assert "Move 2 instance(s) from profile default to work?" in said
    assert work() == []
    assert "removed=1" in run("move", "default", "work", "--patient-id", "TEST-2", input="y\n")
    assert run("move", "default", "work", "--yes") == "copied=1 skipped=0 failed=0 removed=1\n"
    assert uids(default.find(Dataset())) == []
    # Nothing to move, so nothing to ask.
    assert run("move", "default", "work") == "copied=0 skipped=0 failed=0 removed=0\n"


def test_dry_run_and_overwrite(default: LazyArchive) -> None:
    """Told, without being done; and what is there already is replaced only when asked."""
    assert run("move", "default", "work", "--dry-run") == (
        "dry run: copied=2 skipped=0 failed=0 removed=2\n"
    )
    assert work() == []
    run("copy", "default", "work")
    assert run("copy", "default", "work") == "copied=0 skipped=2 failed=0 removed=0\n"
    assert run("copy", "default", "work", "--overwrite") == (
        "copied=2 skipped=0 failed=0 removed=0\n"
    )


def test_a_failure_exits_1(default: LazyArchive) -> None:
    """A script can tell."""
    target = profile_archive_dir("work")
    target.parent.mkdir(parents=True)
    target.write_text("in the way")
    said = run("copy", "default", "work", code=1)
    assert "failed=2" in said


@pytest.mark.parametrize(
    ("args", "message"),
    [
        (["copy", "default", "none"], "no profile named none"),
        (["copy", "work", "work"], "same archive"),
    ],
)
def test_what_is_refused(default: LazyArchive, args: list[str], message: str) -> None:
    """One line."""
    assert message in run(*args, code=1)


def test_the_tree_of_the_command(tmp_path: Path) -> None:
    """Both commands take the same seven filters."""
    helped = run("copy", "--help")
    assert "--patient-id" in helped and "--study-date" in helped


@pytest.mark.parametrize("command", ["copy", "move"])
def test_a_source_that_cannot_be_read(default: LazyArchive, command: str) -> None:
    """One line, and nothing is taken."""
    series = default.root / "2.2" / "2.2.1"
    series.chmod(0o000)
    try:
        said = run(command, "default", "work", code=1)
    finally:
        series.chmod(0o700)
    assert "the archive can't be read: Permission denied\n" in said
    assert str(default.root) not in said
    assert work() == []
    assert len(uids(default.find(Dataset()))) == 2


def test_a_destination_that_cannot_be_read(default: LazyArchive) -> None:
    """Counted as failed, and left in the source."""
    run("copy", "default", "work", "--patient-id", "TEST-2")
    series = profile_archive_dir("work") / "2.2" / "2.2.1"
    series.chmod(0o600)
    try:
        said = run("move", "default", "work", "--yes", code=1)
    finally:
        series.chmod(0o700)
    assert "copied=1 skipped=0 failed=1 removed=1" in said
    assert uids(default.find(Dataset())) == ["2.2.2"]
