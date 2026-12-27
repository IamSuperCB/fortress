"""The `notes` commands. The notes modules load only when one runs."""

import contextlib
import os
import shlex
import shutil
import subprocess
import tempfile
from collections.abc import Iterator
from pathlib import Path
from typing import TYPE_CHECKING, Annotated

import typer

from iamsupercb.clikit import cli_errors, fail
from iamsupercb.errors import NoteError, NoteNotFoundError

if TYPE_CHECKING:
    from iamsupercb.notes.store import Note, Notes

NotePath = Annotated[str, typer.Argument(help="The note's path, such as ideas/today.md.")]
Where = Annotated[
    str,
    typer.Option("--location", "-l", help="core, profile:NAME or external:NAME."),
]
Visibility = Annotated[
    str | None,
    typer.Option("--visibility", help="private or shared, where notes have them."),
]


def _notes(location: str) -> "Notes":
    """The command line user's view of a location."""
    from iamsupercb.notes.locations import find_location
    from iamsupercb.notes.store import Notes, local_user

    return Notes(find_location(location), local_user())


@contextlib.contextmanager
def _holding(notes: "Notes", path: str, visibility: str | None) -> Iterator["Note"]:
    """Have a note checked out for one command, and let it go if this command took it."""
    note = notes.read(path, visibility)
    had_it = note.lock is not None and note.lock.mine
    note = notes.check_out(path, note.visibility)
    try:
        yield note
    finally:
        if not had_it:
            with contextlib.suppress(NoteError):  # a deleted note was let go with it
                notes.check_in(path, note.visibility)


def _new_text(text: str | None, file: Path | None) -> str:
    """The content given on the command line."""
    from iamsupercb.notes.store import MAX_NOTE_BYTES

    if (text is None) == (file is None):
        fail("give exactly one of --text and --file")
    if file is None:
        return text
    return _file_bytes(file, MAX_NOTE_BYTES, "a note").decode("utf-8-sig", errors="strict")


def _file_bytes(file: Path, limit: int, what: str) -> bytes:
    """A file of the user's, if it is not too large."""
    try:
        with file.open("rb") as opened:
            data = opened.read(limit + 1)
    except OSError as error:
        fail(f"{file} can't be read: {error.strerror}")
    if len(data) > limit:
        fail(f"{what} is at most {limit // (1024 * 1024)} MiB")
    return data


def list_notes(location: Where = "core") -> None:
    """List the notes."""
    with cli_errors():
        found, truncated = _notes(location).list_notes()
    for note in found:
        line = note.path
        if note.visibility:
            line += f"  [{note.visibility}]"
        if note.lock:
            line += f"  (checked out by {note.lock.user})"
        typer.echo(line)
    if truncated:
        typer.echo(f"only the first {len(found)} notes are listed", err=True)


def show(path: NotePath, location: Where = "core", visibility: Visibility = None) -> None:
    """Print a note."""
    with cli_errors():
        typer.echo(_notes(location).read(path, visibility).content, nl=False)


def write(
    path: NotePath,
    text: Annotated[str | None, typer.Option("--text", help="The content.")] = None,
    file: Annotated[Path | None, typer.Option("--file", help="A file holding it.")] = None,
    location: Where = "core",
    visibility: Visibility = None,
) -> None:
    """Make a note, or replace one's content."""
    with cli_errors():
        try:
            content = _new_text(text, file)
        except UnicodeDecodeError:
            fail(f"{file} can't be read: it is not UTF-8 text")
        notes = _notes(location)
        try:
            notes.read(path, visibility)
        except NoteNotFoundError:
            notes.create(path, content, visibility)
            typer.echo(f"created {path}")
            return
        with _holding(notes, path, visibility) as note:
            notes.save(path, content, note.revision, note.visibility)
        typer.echo(f"saved {path}")


def _editor() -> list[str]:
    """The command of the user's editor."""
    for name in ("VISUAL", "EDITOR"):
        try:
            command = shlex.split(os.environ.get(name, ""))
        except ValueError:
            fail(f"{name} can't be read as a command")
        if command:
            return command
    fail("set VISUAL or EDITOR to the editor to open")


def _still_holds(copy: Path, content: bytes) -> bool:
    """Whether the editor's copy holds `content`, so that removing it loses nothing."""
    try:
        return copy.read_bytes() == content
    except OSError:  # gone or unreadable, so what the editor left beside it may be all there is
        return False


def edit(path: NotePath, location: Where = "core", visibility: Visibility = None) -> None:
    """Check a note out, edit it, save it and check it in."""
    with cli_errors():
        command = _editor()
        notes = _notes(location)
        with _holding(notes, path, visibility) as note:
            # A private folder, and the note's own name so the editor knows what it is.
            scratch = Path(tempfile.mkdtemp(prefix="note-"))
            copy = scratch / Path(path).name
            original = note.content.encode()
            copy.write_bytes(original)
            saved = False
            try:
                if subprocess.run([*command, str(copy)], check=False).returncode != 0:
                    fail("the editor failed, so the note is unchanged")
                content = copy.read_bytes().decode()
                if content == note.content:
                    typer.echo("unchanged")
                else:
                    notes.check_out(path, note.visibility)  # it may have run out meanwhile
                    notes.save(path, content, note.revision, note.visibility)
                    typer.echo(f"saved {path}")
                saved = True
            except OSError as error:
                fail(f"the edit could not be done: {error.strerror}")
            except UnicodeDecodeError:
                fail("the edited text is not UTF-8")
            finally:
                # However this ends, Ctrl+C included, what was typed and not saved stays.
                if saved or _still_holds(copy, original):
                    shutil.rmtree(scratch, ignore_errors=True)  # and what the editor left
                else:
                    typer.echo(f"your edited text is in {copy}", err=True)


def checkout(path: NotePath, location: Where = "core", visibility: Visibility = None) -> None:
    """Take a note to change it."""
    with cli_errors():
        _notes(location).check_out(path, visibility)
    typer.echo(f"checked out {path}")


def checkin(
    path: NotePath,
    location: Where = "core",
    visibility: Visibility = None,
    force: Annotated[bool, typer.Option("--force", help="Even from someone else.")] = False,
) -> None:
    """Let a note go."""
    with cli_errors():
        _notes(location).check_in(path, visibility, force=force)
    typer.echo(f"checked in {path}")


def delete(
    path: NotePath,
    location: Where = "core",
    visibility: Visibility = None,
    yes: Annotated[bool, typer.Option("--yes", help="Don't ask first.")] = False,
) -> None:
    """Remove a note and its pictures."""
    with cli_errors():
        notes = _notes(location)
        note = notes.read(path, visibility)
        if not yes:
            which = f"the {note.visibility} note" if note.visibility else "the note"
            typer.confirm(f"Delete {which} {path} and its pictures?", abort=True)
        with _holding(notes, path, note.visibility):
            notes.delete(path, note.visibility)
    typer.echo(f"deleted {path}")


def set_visibility(
    path: NotePath,
    to: Annotated[str, typer.Argument(help="private or shared.")],
    location: Where = "core",
) -> None:
    """Share a note, or take back one you created."""
    with cli_errors():
        from iamsupercb.notes.store import PRIVATE, SHARED

        notes = _notes(location)
        current = SHARED if to == PRIVATE else PRIVATE
        try:
            note = notes.read(path, current) if notes.has_visibility else None
        except NoteNotFoundError:
            note = None
        if note is None or to not in (PRIVATE, SHARED):
            notes.set_visibility(path, to)  # says what is wrong, or that it is so already
        else:
            had_it = note.lock is not None and note.lock.mine
            notes.check_out(path, current)
            where = current
            try:
                notes.set_visibility(path, to)
                where = to
            finally:
                if not had_it:
                    with contextlib.suppress(NoteError):
                        notes.check_in(path, where)
    typer.echo(f"{path} is {to}")


def image(
    path: NotePath,
    file: Annotated[Path, typer.Argument(help="The picture to add.")],
    location: Where = "core",
    visibility: Visibility = None,
) -> None:
    """Attach a picture to a note, and print the Markdown that shows it."""
    from iamsupercb.fastapi.limits import MAX_IMAGE_BYTES

    with cli_errors():
        notes = _notes(location)
        data = _file_bytes(file, MAX_IMAGE_BYTES, "a picture")
        with _holding(notes, path, visibility) as note:
            link, _ = notes.add_image(path, file.name, data, note.visibility)
    typer.echo(link)


def export(
    path: NotePath,
    location: Where = "core",
    visibility: Visibility = None,
    fmt: Annotated[str, typer.Option("--format", help="svg or png.")] = "svg",
    out: Annotated[Path, typer.Option("--out", help="The folder to write to.")] = Path("."),
) -> None:
    """Draw a note's Mermaid diagrams with mermaid-cli."""
    with cli_errors():
        from iamsupercb.notes.export import draw_diagrams, mermaid_blocks

        blocks = mermaid_blocks(_notes(location).read(path, visibility).content)
        if not blocks:
            fail(f"{path} has no mermaid diagram")
        for drawn in draw_diagrams(blocks, out, Path(path).stem, fmt):
            typer.echo(drawn)


def _location_commands() -> typer.Typer:
    """`notes locations`."""
    group = typer.Typer(no_args_is_help=True, help="Where notes are kept.")

    @group.command("list")
    def list_locations() -> None:
        """List the locations."""
        with cli_errors():
            from iamsupercb.notes.locations import load_settings, location_ids

            external = load_settings().external
            for location in location_ids():
                line = location
                entry = external.get(location.removeprefix("external:"))
                if location.startswith("external:") and entry:
                    line += f"  {'writeable' if entry.writeable else 'read-only'}  {entry.path}"
                typer.echo(line)

    @group.command()
    def add(
        name: Annotated[str, typer.Argument(help="What to call it.")],
        folder: Annotated[Path, typer.Argument(help="A folder of notes.")],
        writeable: Annotated[
            bool, typer.Option("--writeable", help="Let notes there be changed.")
        ] = False,
    ) -> None:
        """Register a folder of yours as a location."""
        with cli_errors():
            from iamsupercb.notes.locations import add_external

            add_external(name, str(folder), writeable)
        typer.echo(f"added external:{name}")

    @group.command()
    def remove(name: str) -> None:
        """Forget a location. Its folder and notes stay."""
        with cli_errors():
            from iamsupercb.notes.locations import remove_external

            remove_external(name)
        typer.echo(f"removed external:{name}")

    return group


def notes_commands() -> typer.Typer:
    """The `notes` group."""
    group = typer.Typer(no_args_is_help=True, help="Markdown and text notes.")
    group.command("list")(list_notes)
    for command in (show, write, edit, checkout, checkin, delete, image, export):
        group.command()(command)
    group.command("visibility")(set_visibility)
    group.add_typer(_location_commands(), name="locations")
    return group
