"""The `notes` commands."""

import logging
import os
import subprocess
import sys
import tempfile
from collections.abc import Iterator
from pathlib import Path

import pytest
from test_notes_export import mmdc  # noqa: F401 - a fixture
from typer.testing import CliRunner

from iamsupercb import config, paths
from iamsupercb.notes import store
from iamsupercb.notes.locations import core_location
from iamsupercb.notes.store import Notes, User
from multitude.cli import app as multitude
from solitude.cli import app as solitude

PNG = b"\x89PNG\r\n\x1a\nx"


@pytest.fixture(autouse=True)
def restore_level() -> Iterator[None]:
    """Put the library's log level back after a command sets it."""
    library = logging.getLogger("iamsupercb")
    before = library.level
    yield
    library.setLevel(before)


class Cli:
    """One app's `notes` commands."""

    def __init__(self, app=solitude) -> None:
        self.app = app

    def __call__(self, *args: str, code: int = 0, input: str | None = None) -> str:
        """Run a command, check how it ended and return what it said."""
        result = CliRunner().invoke(self.app, ["notes", *args], input=input)
        if result.exception and not isinstance(result.exception, SystemExit):
            raise result.exception
        assert result.exit_code == code, (result.stdout, result.stderr)
        return result.stdout if code == 0 else result.stderr


@pytest.fixture
def cli() -> Cli:
    """Solitude's."""
    return Cli()


def theirs() -> Notes:
    """Someone else's view of the core notes."""
    return Notes(core_location(), User("os:other", "other"))


@pytest.fixture
def scratch(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Put the editor's scratch folders where the test can see them."""
    folder = tmp_path / "scratch"
    folder.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(folder))
    return folder


def editor(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, code: str) -> None:
    """Make `EDITOR` a script, which gets the file to edit as `file`."""
    script = tmp_path / "editor.py"
    script.write_text(f"import pathlib, sys\nfile = pathlib.Path(sys.argv[-1])\n{code}\n")
    monkeypatch.delenv("VISUAL", raising=False)
    monkeypatch.setenv("EDITOR", f"{sys.executable} {script}")


def test_write_list_and_show(cli: Cli, tmp_path: Path) -> None:
    """A note is made from text or a file, then replaced."""
    assert cli("list") == ""
    assert cli("write", "a.md", "--text", "one") == "created a.md\n"
    source = tmp_path / "source.md"
    source.write_bytes(b"\xef\xbb\xbftwo\n")
    assert cli("write", "a.md", "--file", str(source)) == "saved a.md\n"
    assert cli("show", "a.md") == "two\n"
    assert cli("list") == "a.md\n"


@pytest.mark.parametrize(
    ("args", "message"),
    [
        (["write", "a.md"], "exactly one of --text and --file"),
        (["write", "a.md", "--text", "x", "--file", "y"], "exactly one"),
        (["write", "a.md", "--file", "missing"], "can't be read"),
        (["show", "a.md"], "there is no note a.md"),
        (["show", "../a.md"], "start with a dot"),
        (["list", "--location", "profile:nobody"], "no profile named nobody"),
        (["delete", "a.md"], "there is no note"),
        (["checkout", "a.md"], "there is no note"),
    ],
)
def test_what_is_refused(cli: Cli, args: list[str], message: str) -> None:
    """One line, and exit 1."""
    said = cli(*args, code=1)
    assert message in said
    assert said.count("\n") == 1


@pytest.mark.parametrize(
    ("content", "message"), [(b"\xff", "not UTF-8"), (b"x" * (1024 * 1024 + 1), "at most 1 MiB")]
)
def test_a_file_that_is_no_note(cli: Cli, tmp_path: Path, content: bytes, message: str) -> None:
    """Too large, or not text."""
    source = tmp_path / "source"
    source.write_bytes(content)
    assert message in cli("write", "a.md", "--file", str(source), code=1)


def test_check_outs(cli: Cli) -> None:
    """Someone else's holds the command line off too, until forced."""
    cli("write", "a.md", "--text", "one")
    theirs().check_out("a.md")
    assert cli("list") == "a.md  (checked out by other)\n"
    for args in (["write", "a.md", "--text", "two"], ["checkout", "a.md"], ["checkin", "a.md"]):
        assert "checked out by other" in cli(*args, code=1)
    assert cli("checkin", "a.md", "--force") == "checked in a.md\n"
    assert cli("checkout", "a.md") == "checked out a.md\n"
    assert theirs().read("a.md").lock.mine is False


def test_a_command_keeps_only_your_own_check_out(cli: Cli) -> None:
    """One taken for a command is let go after it; one you hold stays."""
    cli("write", "a.md", "--text", "one")
    cli("write", "a.md", "--text", "two")
    assert theirs().read("a.md").lock is None
    cli("checkout", "a.md")
    cli("write", "a.md", "--text", "three")
    assert theirs().read("a.md").lock is not None


def test_delete_asks(cli: Cli) -> None:
    """Unless told not to."""
    cli("write", "a.md", "--text", "")
    cli("delete", "a.md", input="n\n", code=1)
    assert cli("list") == "a.md\n"
    assert "deleted a.md" in cli("delete", "a.md", input="y\n")
    cli("write", "a.md", "--text", "")
    assert cli("delete", "a.md", "--yes") == "deleted a.md\n"
    assert cli("list") == ""


def test_edit(cli: Cli, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The editor gets a private copy, and what it saves becomes the note."""
    cli("write", "ideas/a.md", "--text", "one")
    seen = tmp_path / "seen"
    editor(
        tmp_path,
        monkeypatch,
        f"pathlib.Path({str(seen)!r}).write_text(f'{{file}} {{oct(file.parent.stat().st_mode)}}')\n"
        "file.write_text(file.read_text() + ' two')",
    )
    assert cli("edit", "ideas/a.md") == "saved ideas/a.md\n"
    assert cli("show", "ideas/a.md") == "one two"
    assert theirs().read("ideas/a.md").lock is None
    copy, mode = seen.read_text().split()
    assert (Path(copy).name, mode) == ("a.md", "0o40700")
    assert not Path(copy).parent.exists()


def test_edit_without_a_change(cli: Cli, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Nothing is saved."""
    cli("write", "a.md", "--text", "one")
    editor(tmp_path, monkeypatch, "pass")
    assert cli("edit", "a.md") == "unchanged\n"


@pytest.mark.parametrize(("typed", "kept"), [("two", ["two"]), ("one", [])])
def test_an_editor_that_fails(
    cli: Cli,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    scratch: Path,
    typed: str,
    kept: list[str],
) -> None:
    """The note is left as it was and let go, and what was typed is kept."""
    cli("write", "a.md", "--text", "one")
    editor(tmp_path, monkeypatch, f"file.write_text({typed!r})\nsys.exit(1)")
    said = cli("edit", "a.md", code=1)
    assert "the editor failed, so the note is unchanged" in said
    assert [copy.read_text() for copy in scratch.glob("*/a.md")] == kept
    assert ("your edited text is in" in said) == bool(kept)
    assert cli("show", "a.md") == "one"
    assert theirs().read("a.md").lock is None


@pytest.mark.parametrize(("typed", "kept"), [("two", ["two"]), ("one", [])])
def test_an_interrupted_edit(
    cli: Cli, monkeypatch: pytest.MonkeyPatch, scratch: Path, typed: str, kept: list[str]
) -> None:
    """Ctrl+C keeps what was typed, and leaves nothing if nothing was."""
    cli("write", "a.md", "--text", "one")
    monkeypatch.setenv("VISUAL", "an-editor")

    def interrupted(command: list[str], **options: object) -> None:
        Path(command[-1]).write_text(typed)
        raise KeyboardInterrupt

    monkeypatch.setattr(subprocess, "run", interrupted)
    said = cli("edit", "a.md", code=130)
    assert [copy.read_text() for copy in scratch.glob("*/a.md")] == kept
    assert ("your edited text is in" in said) == bool(kept)
    assert cli("show", "a.md") == "one"
    assert theirs().read("a.md").lock is None


@pytest.mark.parametrize(
    ("code", "message"),
    [
        ("file.write_bytes(b'\\xff')", "not UTF-8"),
        ("file.write_bytes(b'x' * (1024 * 1024 + 1))", "at most 1 MiB"),
        ("file.unlink()", "could not be done"),
    ],
)
def test_an_edit_that_cannot_be_saved_is_kept(
    cli: Cli, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, code: str, message: str
) -> None:
    """What was typed is not thrown away."""
    cli("write", "a.md", "--text", "one")
    editor(tmp_path, monkeypatch, code)
    said = cli("edit", "a.md", code=1)
    assert message in said
    kept = Path(said.split("your edited text is in ")[1].split("\n")[0])
    assert kept.parent.name.startswith("note-")
    kept.unlink(missing_ok=True)
    kept.parent.rmdir()
    assert theirs().read("a.md").lock is None


def test_an_edit_of_a_note_that_changed(
    cli: Cli, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A change made while editing is not written over."""
    cli("write", "a.md", "--text", "one")
    note = core_location().root / "a.md"
    editor(tmp_path, monkeypatch, f"pathlib.Path({str(note)!r}).write_text('theirs')\n"
           "file.write_text('mine')")  # fmt: skip
    said = cli("edit", "a.md", code=1)
    assert "changed since you read it" in said
    kept = Path(said.split("your edited text is in ")[1].split("\n")[0])
    assert kept.read_text() == "mine"
    kept.unlink()
    kept.parent.rmdir()
    assert cli("show", "a.md") == "theirs"


@pytest.mark.parametrize(
    ("value", "message"), [("", "set VISUAL or EDITOR"), ("'", "as a command")]
)
def test_no_usable_editor(
    cli: Cli, monkeypatch: pytest.MonkeyPatch, value: str, message: str
) -> None:
    """Said before anything is checked out."""
    cli("write", "a.md", "--text", "one")
    monkeypatch.setenv("VISUAL", value)
    monkeypatch.delenv("EDITOR", raising=False)
    assert message in cli("edit", "a.md", code=1)


def test_visual_comes_before_editor(cli: Cli, monkeypatch: pytest.MonkeyPatch) -> None:
    """As other programs do."""
    cli("write", "a.md", "--text", "one")
    monkeypatch.setenv("VISUAL", "true")
    monkeypatch.setenv("EDITOR", "false")
    assert cli("edit", "a.md") == "unchanged\n"


def test_visibility() -> None:
    """In multitude, a note can be shared and taken back."""
    cli = Cli(multitude)
    cli("write", "a.md", "--text", "x")
    assert cli("list") == "a.md  [private]\n"
    assert cli("visibility", "a.md", "shared") == "a.md is shared\n"
    assert cli("visibility", "a.md", "shared") == "a.md is shared\n"
    assert cli("list") == "a.md  [shared]\n"
    assert theirs().read("a.md").lock is None
    assert "private or shared" in cli("visibility", "a.md", "public", code=1)
    assert cli("visibility", "a.md", "private") == "a.md is private\n"
    assert theirs().list_notes()[0] == []
    cli("write", "a.md", "--text", "y", "--visibility", "private")
    assert "there is no note" in cli("visibility", "b.md", "shared", code=1)


def test_visibility_keeps_your_check_out() -> None:
    """One you held moves with the note, and a refused move leaves none behind."""
    cli = Cli(multitude)
    cli("write", "a.md", "--text", "x")
    cli("checkout", "a.md")
    cli("visibility", "a.md", "shared")
    assert theirs().read("a.md").lock is not None
    cli("write", "b.md", "--text", "mine")
    theirs().create("b.md", "theirs", "shared")
    assert "already" in cli("visibility", "b.md", "shared", code=1)
    assert theirs().read("b.md").lock is None


def test_one_user_has_nothing_to_share_with(cli: Cli) -> None:
    """Solitude says so."""
    cli("write", "a.md", "--text", "x")
    assert "no private or shared" in cli("visibility", "a.md", "shared", code=1)


def test_image(cli: Cli, tmp_path: Path) -> None:
    """The picture is copied in, and its link printed."""
    cli("write", "a.md", "--text", "x")
    picture = tmp_path / "shot.png"
    picture.write_bytes(PNG)
    assert cli("image", "a.md", str(picture)) == "![shot](a.md.assets/shot.png)\n"
    assert theirs().read_image("a.md.assets/shot.png")[0] == PNG
    assert theirs().read("a.md").lock is None
    picture.write_bytes(PNG + b"x" * (10 * 1024 * 1024))
    assert "at most 10 MiB" in cli("image", "a.md", str(picture), code=1)


def test_export(cli: Cli, tmp_path: Path, mmdc: Path, monkeypatch: pytest.MonkeyPatch) -> None:  # noqa: F811
    """The note's diagrams, in the current folder unless told otherwise."""
    cli("write", "ideas/a.md", "--text", "```mermaid\none\n```\n")
    monkeypatch.chdir(tmp_path)
    assert cli("export", "ideas/a.md") == "a-1.svg\n"
    assert (tmp_path / "a-1.svg").read_text() == "drawn one"
    cli("export", "ideas/a.md", "--format", "png", "--out", "out")
    assert (tmp_path / "out" / "a-1.png").is_file()
    cli("write", "plain.md", "--text", "none")
    assert "no mermaid diagram" in cli("export", "plain.md", code=1)


def test_a_long_list(cli: Cli, monkeypatch: pytest.MonkeyPatch) -> None:
    """It says it was cut."""
    for name in "ab":
        cli("write", f"{name}.md", "--text", "")
    monkeypatch.setattr(store, "MAX_LISTED", 1)
    result = CliRunner().invoke(solitude, ["notes", "list"])
    assert (result.stdout, result.stderr) == ("a.md\n", "only the first 1 notes are listed\n")


def test_locations(cli: Cli, tmp_path: Path) -> None:
    """A folder of yours is added, listed, used and forgotten."""
    folder = tmp_path / "mine"
    folder.mkdir()
    (folder / "a.md").write_text("hello")
    assert cli("locations", "add", "docs", str(folder)) == "added external:docs\n"
    assert cli("locations", "list") == (
        f"core\nprofile:default\nexternal:docs  read-only  {os.path.realpath(folder)}\n"
    )
    assert cli("show", "a.md", "--location", "external:docs") == "hello"
    assert "read-only" in cli("write", "a.md", "-l", "external:docs", "--text", "x", code=1)
    assert cli("locations", "remove", "docs") == "removed external:docs\n"
    cli("locations", "add", "docs", str(folder), "--writeable")
    assert "writeable" in cli("locations", "list")
    cli("write", "a.md", "-l", "external:docs", "--text", "changed")
    assert (folder / "a.md").read_text() == "changed"
    assert "iamsupercb data folder" in cli("locations", "add", "x", str(paths.app_root()), code=1)
    assert "no notes location" in cli("locations", "remove", "none", code=1)


def test_the_settings_document_is_checked(app_root: Path) -> None:
    """`core config set notes` takes only what the notes understand."""
    runner = CliRunner()
    for document, code in (('{"checkout_hours": 1}', 0), ('{"checkout_hours": 0}', 1)):
        result = runner.invoke(solitude, ["core", "config", "set", "notes", "--json", document])
        assert result.exit_code == code, result.stderr
    assert config.load_config("notes", paths.CORE) == {"checkout_hours": 1}
