"""Notes as files: what a path may be, check-outs, conflicts, ownership and folders."""

import errno
import json
import os
import stat
import threading
from pathlib import Path

import pytest
from conftest import APP

from iamsupercb import config, documents, paths, permissions, profiles
from iamsupercb.errors import (
    NoteConflictError,
    NoteError,
    NoteExistsError,
    NoteForbiddenError,
    NoteLockedError,
    NoteNotFoundError,
    NoteTooLargeError,
    NoteTypeError,
    StorageError,
)
from iamsupercb.notes import locations, store
from iamsupercb.notes.safepath import image_parts, note_parts, read_inside
from iamsupercb.notes.store import PRIVATE, SHARED, Notes, User, local_user

ANN = User("os:ann", "ann")
BOB = User("os:bob", "bob")
PNG = b"\x89PNG\r\n\x1a\n" + b"pixels"


class Clock:
    """A time that moves only when told."""

    def __init__(self) -> None:
        self.now = 1_000_000.0

    def __call__(self) -> float:
        return self.now


@pytest.fixture
def clock() -> Clock:
    """The time the notes see."""
    return Clock()


@pytest.fixture
def notes(app_root: Path, clock: Clock) -> Notes:
    """Ann's notes in an app for one user."""
    return Notes(locations.core_location(), ANN, clock)


@pytest.fixture
def two(clock: Clock) -> tuple[Notes, Notes]:
    """Ann's and Bob's notes in multitude."""
    paths.use_app("multitude")
    location = locations.core_location()
    return Notes(location, ANN, clock), Notes(location, BOB, clock)


def change(notes: Notes, path: str, content: str, visibility: str | None = None) -> None:
    """Check out, save and check in."""
    note = notes.check_out(path, visibility)
    notes.save(path, content, note.revision, visibility)
    notes.check_in(path, visibility)


@pytest.mark.parametrize(
    "path", ["a.md", "b.TXT", "ideas/2026/today.md", "a b (1).md", "été.md", "console.md"]
)
def test_the_paths_a_note_may_have(path: str) -> None:
    """Relative, `/`-separated and a note's type."""
    assert note_parts(path) == path.split("/")


@pytest.mark.parametrize(
    "path",
    [
        "",
        "/a.md",
        "a//b.md",
        "a.md/",
        "../a.md",
        "a/../b.md",
        "./a.md",
        ".hidden.md",
        "a/.git/b.md",
        "a\\b.md",
        "con.md",
        "COM1.txt",
        "lpt9 .md",
        "what?.md",
        "a:b.md",
        "a\x00.md",
        "a\nb.md",
        "a\udcff.md",
        "trailing /a.md",
        "trailing./a.md",
        "n.md.assets/b.md",
        "x" * 253 + ".md",
        "ü" * 127 + ".md",
        "/".join(["d" * 100] * 11) + ".md",
    ],
)
def test_the_paths_a_note_may_not_have(path: str) -> None:
    """Nothing hidden, escaping, or unholdable by some filesystem."""
    with pytest.raises(NoteError) as raised:
        note_parts(path)
    assert not isinstance(raised.value, NoteTypeError)


@pytest.mark.parametrize("path", ["a", "a.html", "a.md.exe", "a.png"])
def test_a_note_is_markdown_or_text(path: str) -> None:
    """Other types are refused as such."""
    with pytest.raises(NoteTypeError):
        note_parts(path)


def test_a_picture_is_one_of_five_types() -> None:
    """SVG can hold scripts, so it is not one."""
    for name in ("a.png", "a.jpg", "a.JPEG", "a.gif", "a.webp"):
        assert image_parts(name)
    with pytest.raises(NoteTypeError):
        image_parts("a.svg")


def test_create_read_save_and_delete(notes: Notes, app_root: Path) -> None:
    """A note's life, kept as a file only its owner reads."""
    made = notes.create("ideas/today.md", "one\r\n")
    assert (made.content, made.visibility, made.lock) == ("one\r\n", None, None)
    file = app_root / "core" / "ephemeral" / "notes" / "ideas" / "today.md"
    assert file.read_bytes() == b"one\r\n"
    assert stat.S_IMODE(file.stat().st_mode) == 0o600
    assert stat.S_IMODE(file.parent.stat().st_mode) == 0o700

    taken = notes.check_out("ideas/today.md")
    assert (taken.lock.user, taken.lock.mine) == ("ann", True)
    saved = notes.save("ideas/today.md", "two", taken.revision)
    assert saved.revision != taken.revision
    assert notes.read("ideas/today.md").content == "two"
    notes.delete("ideas/today.md")
    assert not file.exists()
    with pytest.raises(NoteNotFoundError):
        notes.read("ideas/today.md")


def test_a_change_needs_a_check_out(notes: Notes) -> None:
    """Saving, deleting and adding a picture all do."""
    made = notes.create("a.md", "one")
    with pytest.raises(NoteLockedError, match="check the note out"):
        notes.save("a.md", "two", made.revision)
    with pytest.raises(NoteLockedError):
        notes.delete("a.md")
    with pytest.raises(NoteLockedError):
        notes.add_image("a.md", "p.png", PNG)
    assert notes.read("a.md").content == "one"


def test_a_save_names_what_it_started_from(notes: Notes, app_root: Path) -> None:
    """A change made meanwhile is not written over."""
    started = notes.create("a.md", "one")
    notes.check_out("a.md")
    (app_root / "core" / "ephemeral" / "notes" / "a.md").write_text("by hand")
    with pytest.raises(NoteConflictError):
        notes.save("a.md", "two", started.revision)
    assert notes.read("a.md").content == "by hand"


def test_someone_elses_check_out(notes: Notes, clock: Clock) -> None:
    """It holds everyone off until it is let go or forced."""
    notes.create("a.md", "one")
    notes.check_out("a.md")
    other = Notes(notes.location, BOB, clock)
    seen = other.read("a.md")
    assert (seen.lock.user, seen.lock.mine) == ("ann", False)
    for refused in (
        lambda: other.check_out("a.md"),
        lambda: other.check_in("a.md"),
        lambda: other.save("a.md", "two", seen.revision),
        lambda: other.delete("a.md"),
    ):
        with pytest.raises(NoteLockedError, match="ann"):
            refused()
    assert other.check_in("a.md", force=True).lock is None
    assert other.check_out("a.md").lock.mine


def test_a_check_out_runs_out(notes: Notes, clock: Clock) -> None:
    """After `checkout_hours`, someone else can take the note."""
    config.save_config("notes", {"checkout_hours": 2}, paths.CORE)
    notes.create("a.md", "one")
    taken = notes.check_out("a.md")
    assert taken.lock.expires == clock.now + 7200
    other = Notes(notes.location, BOB, clock)
    clock.now += 7199
    with pytest.raises(NoteLockedError):
        other.check_out("a.md")
    clock.now += 1
    assert notes.read("a.md").lock is None
    with pytest.raises(NoteLockedError):
        notes.save("a.md", "two", taken.revision)
    assert other.check_out("a.md").lock.mine


def test_checking_out_again_keeps_it_longer(notes: Notes, clock: Clock) -> None:
    """The holder renews."""
    notes.create("a.md", "one")
    first = notes.check_out("a.md").lock.expires
    clock.now += 60
    assert notes.check_out("a.md").lock.expires == first + 60
    assert notes.check_in("a.md").lock is None
    assert notes.check_in("a.md").lock is None


def test_only_one_of_many_takes_a_note(notes: Notes) -> None:
    """The file lock makes check-outs take turns."""
    notes.create("a.md", "one")
    start = threading.Barrier(8)
    won: list[str] = []

    def take(number: int) -> None:
        mine = Notes(notes.location, User(f"os:{number}", str(number)))
        start.wait()
        try:
            mine.check_out("a.md")
        except NoteLockedError:
            return
        won.append(mine.user.name)

    threads = [threading.Thread(target=take, args=(number,)) for number in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert len(won) == 1


def test_sizes(notes: Notes, app_root: Path) -> None:
    """A note is at most 1 MiB of UTF-8, however it got there."""
    exact = "é" * (512 * 1024)
    made = notes.create("a.md", exact)
    notes.check_out("a.md")
    with pytest.raises(NoteTooLargeError):
        notes.save("a.md", exact + "x", made.revision)
    with pytest.raises(NoteTooLargeError):
        notes.create("b.md", exact + "x")
    (app_root / "core" / "ephemeral" / "notes" / "c.md").write_bytes(b"x" * (1024 * 1024 + 1))
    with pytest.raises(NoteTooLargeError):
        notes.read("c.md")


def test_text_that_is_not_utf8(notes: Notes, app_root: Path) -> None:
    """Neither read nor written."""
    notes.create("a.md", "")
    (app_root / "core" / "ephemeral" / "notes" / "a.md").write_bytes(b"\xff\xfe")
    with pytest.raises(NoteTypeError):
        notes.read("a.md")
    with pytest.raises(NoteError, match="half a character"):
        notes.create("b.md", "\ud800")


def test_what_is_there_is_not_replaced(notes: Notes) -> None:
    """A note, or a file where a folder should be."""
    notes.create("a.md", "one")
    with pytest.raises(NoteExistsError):
        notes.create("a.md", "two")
    with pytest.raises(NoteExistsError):
        notes.create("a.md/b.md", "two")


def test_the_list(notes: Notes, app_root: Path) -> None:
    """Notes by path, without hidden files, pictures or other types."""
    for path in ("b.md", "A/z.txt", "a.md"):
        notes.create(path, "text")
    folder = app_root / "core" / "ephemeral" / "notes"
    (folder / ".hidden.md").write_text("x")
    (folder / "other.pdf").write_text("x")
    (folder / "a.md.assets").mkdir()
    (folder / "a.md.assets" / "inside.md").write_text("x")
    (folder / "dir.md").mkdir()
    os.mkfifo(folder / "pipe.md")
    notes.check_out("b.md")
    found, truncated = notes.list_notes()
    assert [note.path for note in found] == ["a.md", "A/z.txt", "b.md"]
    assert (found[2].size, found[2].lock.user, truncated) == (4, "ann", False)
    with pytest.raises(NoteNotFoundError):
        notes.read("pipe.md")


def test_a_long_list_says_it_was_cut(notes: Notes, monkeypatch: pytest.MonkeyPatch) -> None:
    """Only so many are listed."""
    for name in "abc":
        notes.create(f"{name}.md", "")
    monkeypatch.setattr(store, "MAX_LISTED", 3)
    assert notes.list_notes()[1] is False
    monkeypatch.setattr(store, "MAX_LISTED", 2)
    found, truncated = notes.list_notes()
    assert (len(found), truncated) == (2, True)


@pytest.fixture
def outside(tmp_path: Path) -> Path:
    """A folder of the user's that is not the notes."""
    folder = tmp_path / "outside"
    folder.mkdir()
    (folder / "secret.md").write_text("secret")
    (folder / "secret.png").write_bytes(PNG)
    return folder


def test_links_do_not_lead_out(notes: Notes, app_root: Path, outside: Path) -> None:
    """Neither a linked file nor a linked folder is followed outside the location."""
    notes.create("mine.md", "mine")
    folder = app_root / "core" / "ephemeral" / "notes"
    (folder / "file.md").symlink_to(outside / "secret.md")
    (folder / "dir").symlink_to(outside)
    (folder / "pic.png").symlink_to(outside / "secret.png")
    (folder / "new.md").symlink_to(outside / "not-yet.md")
    for attempt in (
        lambda: notes.read("file.md"),
        lambda: notes.read("dir/secret.md"),
        lambda: notes.check_out("file.md"),
        lambda: notes.create("dir/other.md", "x"),
        lambda: notes.read_image("pic.png"),
        lambda: notes.read_image("dir/secret.png"),
    ):
        with pytest.raises(NoteError, match="leaves the notes"):
            attempt()
    with pytest.raises(NoteExistsError):
        notes.create("new.md", "x")
    assert [note.path for note in notes.list_notes()[0]] == ["mine.md"]
    assert sorted(entry.name for entry in outside.iterdir()) == ["secret.md", "secret.png"]


def test_a_link_cannot_disguise_a_file(notes: Notes, app_root: Path) -> None:
    """Where a link ends must be a note too."""
    folder = app_root / "core" / "ephemeral" / "notes"
    notes.create("real.md", "real")
    (folder / ".env").write_text("secret")
    (folder / "env.md").symlink_to(folder / ".env")
    (folder / "loop.md").symlink_to(folder / "loop.md")
    for name in ("env.md", "loop.md"):
        with pytest.raises(NoteError):
            notes.read(name)
    (folder / "alias.md").symlink_to(folder / "real.md")
    assert notes.read("alias.md").content == "real"
    notes.check_out("alias.md")
    notes.delete("alias.md")
    assert notes.read("real.md").content == "real"


def test_pictures(notes: Notes, app_root: Path) -> None:
    """Kept beside the note, linked from it, and removed with it."""
    notes.create("ideas/today.md", "")
    notes.check_out("ideas/today.md")
    link, path = notes.add_image("ideas/today.md", "my [1] shot.png", PNG)
    assert link == "![my \\[1\\] shot](today.md.assets/my%20%5B1%5D%20shot.png)"
    assert path == "ideas/today.md.assets/my [1] shot.png"
    assert notes.add_image("ideas/today.md", "my [1] shot.png", PNG)[1].endswith("shot-2.png")
    assert notes.read_image(path) == (PNG, "image/png")
    folder = app_root / "core" / "ephemeral" / "notes" / "ideas"
    notes.delete("ideas/today.md")
    assert not (folder / "today.md.assets").exists()


def test_deleting_leaves_what_is_not_a_picture(notes: Notes, app_root: Path) -> None:
    """Someone else's file in a note's picture folder stays."""
    notes.create("a.md", "")
    notes.check_out("a.md")
    notes.add_image("a.md", "p.png", PNG)
    assets = app_root / "core" / "ephemeral" / "notes" / "a.md.assets"
    (assets / "keep.pdf").write_text("x")
    notes.delete("a.md")
    assert [entry.name for entry in assets.iterdir()] == ["keep.pdf"]


@pytest.mark.parametrize(
    ("name", "data", "error"),
    [
        ("p.png", b"not a png", NoteTypeError),
        ("p.jpg", PNG, NoteTypeError),
        ("p.svg", b"<svg/>", NoteTypeError),
        ("a/p.png", PNG, NoteError),
        (".p.png", PNG, NoteError),
        ("p.png", PNG + b"x" * (10 * 1024 * 1024), NoteTooLargeError),
    ],
)
def test_pictures_that_are_refused(notes: Notes, name: str, data: bytes, error: type) -> None:
    """By name, type, content or size."""
    notes.create("a.md", "")
    notes.check_out("a.md")
    with pytest.raises(error):
        notes.add_image("a.md", name, data)


@pytest.mark.parametrize(
    ("name", "start"),
    [("a.jpg", b"\xff\xd8\xff"), ("a.gif", b"GIF89a"), ("a.webp", b"RIFF0000WEBP")],
)
def test_each_type_is_known_by_its_first_bytes(notes: Notes, name: str, start: bytes) -> None:
    """When added and when read."""
    notes.create("a.md", "")
    notes.check_out("a.md")
    _, path = notes.add_image("a.md", name, start)
    assert notes.read_image(path)[0] == start


def test_a_picture_that_is_not_one(notes: Notes, app_root: Path) -> None:
    """A file put there by hand is checked when read."""
    (app_root / "core" / "ephemeral" / "notes").mkdir()
    (app_root / "core" / "ephemeral" / "notes" / "p.png").write_text("<script>")
    with pytest.raises(NoteTypeError):
        notes.read_image("p.png")
    with pytest.raises(NoteNotFoundError):
        notes.read_image("q.png")


def test_one_user_has_no_visibility(notes: Notes) -> None:
    """There is nothing to share with."""
    notes.create("a.md", "")
    assert not notes.has_visibility
    for attempt in (
        lambda: notes.set_visibility("a.md", SHARED),
        lambda: notes.create("b.md", "", PRIVATE),
        lambda: notes.read("a.md", SHARED),
    ):
        with pytest.raises(NoteError, match="no private or shared"):
            attempt()


def test_private_and_shared(two: tuple[Notes, Notes]) -> None:
    """A private note is its writer's alone; a shared one is everyone's."""
    ann, bob = two
    assert ann.create("mine.md", "a secret").visibility == PRIVATE
    ann.create("ours.md", "hello", SHARED)
    assert [(n.path, n.visibility) for n in ann.list_notes()[0]] == [
        ("mine.md", PRIVATE),
        ("ours.md", SHARED),
    ]
    assert [n.path for n in bob.list_notes()[0]] == ["ours.md"]
    with pytest.raises(NoteNotFoundError):
        bob.read("mine.md")
    with pytest.raises(NoteNotFoundError):
        bob.check_out("mine.md")
    assert bob.create("mine.md", "bob's own").content == "bob's own"
    assert ann.read("mine.md").content == "a secret"
    change(bob, "ours.md", "hello from bob")
    assert ann.read("ours.md").content == "hello from bob"
    with pytest.raises(NoteExistsError):
        ann.create("mine.md", "", SHARED)
    with pytest.raises(NoteError, match="private or shared"):
        ann.read("mine.md", "public")


def test_the_folder_of_a_user() -> None:
    """Readable, and apart even when the readable part is the same."""
    key = User("os:Ann Smith", "").key
    assert key.startswith("os-ann-smith-")
    assert key != User("os:ann-smith", "").key
    assert len(User("x" * 500, "").key) == 53


def test_only_the_creator_hides_or_deletes(two: tuple[Notes, Notes]) -> None:
    """Others may change a shared note, not take it away."""
    ann, bob = two
    ann.create("ours.md", "", SHARED)
    bob.check_out("ours.md")
    with pytest.raises(NoteForbiddenError, match="creator"):
        bob.delete("ours.md")
    with pytest.raises(NoteForbiddenError):
        bob.set_visibility("ours.md", PRIVATE)
    bob.check_in("ours.md")
    ann.check_out("ours.md")
    ann.delete("ours.md")


def test_a_shared_file_nobody_made_is_anyones(two: tuple[Notes, Notes]) -> None:
    """One added by hand has no creator."""
    _, bob = two
    bob.location.root.mkdir(parents=True, exist_ok=True)
    (bob.location.root / "by-hand.md").write_text("x")
    bob.check_out("by-hand.md", SHARED)
    bob.delete("by-hand.md")


def test_a_lost_record_of_creators_refuses(two: tuple[Notes, Notes]) -> None:
    """A record that can't be read must not make every note anyone's."""
    ann, bob = two
    ann.create("ours.md", "", SHARED)
    ann.location.owners.write_text("{")
    bob.check_out("ours.md")
    with pytest.raises(StorageError, match="notes_owners.json"):
        bob.delete("ours.md")


def test_changing_visibility(two: tuple[Notes, Notes]) -> None:
    """The note moves with its pictures and its check-out."""
    ann, bob = two
    ann.create("a.md", "text")
    ann.check_out("a.md")
    _, picture = ann.add_image("a.md", "p.png", PNG)
    shared = ann.set_visibility("a.md", SHARED)
    assert (shared.visibility, shared.lock.mine) == (SHARED, True)
    assert bob.read("a.md").content == "text"
    assert bob.read_image(picture)[0] == PNG
    ann.check_in("a.md")
    bob.check_out("a.md")
    with pytest.raises(NoteForbiddenError):
        bob.set_visibility("a.md", PRIVATE)
    bob.check_in("a.md")
    ann.check_out("a.md")
    assert ann.set_visibility("a.md", SHARED).visibility == SHARED
    assert ann.set_visibility("a.md", PRIVATE).visibility == PRIVATE
    with pytest.raises(NoteNotFoundError):
        bob.read("a.md")
    assert ann.read_image(picture)[0] == PNG


def test_visibility_does_not_write_over_a_note(two: tuple[Notes, Notes]) -> None:
    """Another's shared note with the same name stays."""
    ann, bob = two
    ann.create("a.md", "ann's")
    bob.create("a.md", "bob's", SHARED)
    ann.check_out("a.md", PRIVATE)
    with pytest.raises(NoteExistsError):
        ann.set_visibility("a.md", SHARED)
    assert bob.read("a.md", SHARED).content == "bob's"


def test_a_linked_note_is_not_moved(two: tuple[Notes, Notes]) -> None:
    """Moving a link would change what it points at."""
    ann, _ = two
    ann.create("real.md", "", SHARED)
    (ann.location.root / "alias.md").symlink_to(ann.location.root / "real.md")
    ann.check_out("alias.md")
    with pytest.raises(NoteForbiddenError, match="link"):
        ann.set_visibility("alias.md", PRIVATE)


def test_profile_locations(app_root: Path) -> None:
    """A profile's notes are its own, and go with it."""
    profiles.create_profile("Work")
    mine = Notes(locations.find_location("profile:work"), ANN)
    mine.create("a.md", "")
    assert mine.location.id == "profile:Work"
    assert Notes(locations.core_location(), ANN).list_notes() == ([], False)
    assert locations.location_ids() == ["core", "profile:default", "profile:Work"]
    profiles.delete_profile("Work")
    with pytest.raises(NoteNotFoundError):
        locations.find_location("profile:work")


@pytest.mark.parametrize("location", ["", "cor", "profile:", "profile:a b", "external:none", "x:y"])
def test_a_location_that_is_not_one(app_root: Path, location: str) -> None:
    """Not found, whatever the id."""
    with pytest.raises(NoteNotFoundError):
        locations.find_location(location)


def test_an_external_folder(app_root: Path, outside: Path) -> None:
    """Read-only unless registered writeable, and left as it was when forgotten."""
    locations.add_external("Docs", str(outside))
    assert locations.location_ids()[-1] == "external:Docs"
    reading = Notes(locations.find_location("external:Docs"), ANN)
    assert reading.read("secret.md").content == "secret"
    for attempt in (
        lambda: reading.create("a.md", ""),
        lambda: reading.check_out("secret.md"),
        lambda: reading.delete("secret.md"),
    ):
        with pytest.raises(NoteForbiddenError, match="read-only"):
            attempt()
    with pytest.raises(NoteExistsError):
        locations.add_external("docs", str(outside))
    locations.remove_external("Docs")
    assert (outside / "secret.md").is_file()
    with pytest.raises(NoteNotFoundError):
        locations.remove_external("Docs")


def test_a_writeable_folder_keeps_its_permissions(app_root: Path, outside: Path) -> None:
    """The owner's files stay readable by whoever could read them."""
    (outside / "secret.md").chmod(0o640)
    locations.add_external("docs", str(outside), writeable=True)
    mine = Notes(locations.external_location("docs"), ANN)
    change(mine, "secret.md", "changed")
    assert (outside / "secret.md").read_text() == "changed"
    assert stat.S_IMODE((outside / "secret.md").stat().st_mode) == 0o640
    mine.create("sub/new.md", "new")
    assert (outside / "sub" / "new.md").read_text() == "new"
    assert sorted(entry.name for entry in outside.iterdir()) == ["secret.md", "secret.png", "sub"]


@pytest.mark.parametrize("where", ["data", "vendor", "inside", "above", "link"])
def test_a_folder_may_not_touch_the_data_folder(
    app_root: Path, data_home: Path, tmp_path: Path, where: str
) -> None:
    """It holds secrets and private notes."""
    link = tmp_path / "link"
    link.symlink_to(app_root)
    folder = {
        "data": app_root,
        "vendor": data_home / "iamsupercb",
        "inside": app_root / "core",
        "above": data_home,
        "link": link,
    }[where]
    with pytest.raises(NoteForbiddenError):
        locations.add_external("bad", str(folder))


def test_a_folder_is_checked_every_time(app_root: Path, tmp_path: Path) -> None:
    """One that was fine can be swapped for a link, or written into the document by hand."""
    folder = tmp_path / "later"
    folder.mkdir()
    locations.add_external("docs", str(folder))
    folder.rmdir()
    with pytest.raises(NoteNotFoundError):
        locations.external_location("docs")
    folder.symlink_to(app_root)
    with pytest.raises(NoteForbiddenError):
        locations.external_location("docs")
    config.save_config("notes", {"external": {"x": {"path": str(app_root)}}}, paths.CORE)
    with pytest.raises(NoteForbiddenError):
        locations.external_location("x")


@pytest.mark.parametrize(("name", "path"), [("a b", "."), ("ok", "nowhere"), ("ok", "file.md")])
def test_what_cannot_be_registered(app_root: Path, tmp_path: Path, name: str, path: str) -> None:
    """A bad name, or something that is not a folder."""
    (tmp_path / "file.md").write_text("")
    with pytest.raises(NoteError):
        locations.add_external(name, str(tmp_path / path))


@pytest.mark.parametrize(
    ("failure", "error", "message"),
    [
        (FileNotFoundError(2, "No such file"), NoteNotFoundError, "gone"),
        (OSError(5, "Input/output error"), StorageError, "Input/output error"),
    ],
)
def test_a_file_that_fails_while_read(
    notes: Notes,
    monkeypatch: pytest.MonkeyPatch,
    failure: OSError,
    error: type,
    message: str,
) -> None:
    """Reported without its name."""

    def fail(*args: object) -> bytes:
        raise failure

    notes.create("patient.md", "")
    monkeypatch.setattr(store, "read_inside", fail)
    with pytest.raises(error, match=message) as raised:
        notes.read("patient.md")
    assert "patient" not in str(raised.value)


def test_a_file_without_permission(notes: Notes) -> None:
    """Refused as such."""
    notes.create("a.md", "")
    (notes.location.root / "a.md").chmod(0)
    with pytest.raises(NoteForbiddenError, match="denied"):
        notes.read("a.md")


def test_a_note_that_cannot_be_kept_private(notes: Notes, monkeypatch: pytest.MonkeyPatch) -> None:
    """It is not written, and the message doesn't name it."""
    monkeypatch.setattr(permissions, "restrict_to_owner", lambda *args, **options: False)
    with pytest.raises(StorageError, match="private") as raised:
        notes.create("patient.md", "text")
    assert "patient" not in str(raised.value)
    assert not (notes.location.root / "patient.md").exists()


def test_a_name_too_long_for_pictures(notes: Notes) -> None:
    """The folder's name would not fit."""
    name = "n" * 250 + ".md"
    notes.create(name, "")
    notes.check_out(name)
    with pytest.raises(NoteError, match="too long to hold pictures"):
        notes.add_image(name, "p.png", PNG)


def test_reading_checks_again(tmp_path: Path, outside: Path) -> None:
    """What `inside` allowed may have changed by the time it is opened."""
    root = tmp_path / "root"
    root.mkdir()
    (root / "folder.md").mkdir()
    with pytest.raises(NoteError, match="leaves the notes"):
        read_inside(root, outside / "secret.md", 10)
    with pytest.raises(NoteNotFoundError):
        read_inside(root, root / "folder.md", 10)


@pytest.mark.parametrize("record", ["[]", "null"])
def test_a_record_of_creators_that_is_no_record(two: tuple[Notes, Notes], record: str) -> None:
    """Refused like one that can't be read."""
    ann, bob = two
    ann.create("ours.md", "", SHARED)
    ann.location.owners.write_text(record)
    bob.check_out("ours.md")
    with pytest.raises(StorageError):
        bob.delete("ours.md")


def test_a_broken_check_out_record_holds_nothing(notes: Notes) -> None:
    """One that can't be read is no check-out."""
    notes.create("a.md", "")
    notes.check_out("a.md")
    for record in notes.location.locks.glob("*.json"):
        record.write_text('{"subject": 1}')
    assert notes.read("a.md").lock is None


def test_locations_that_cannot_be_changed(app_root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A failure of the data folder."""

    def fail(folder: Path) -> None:
        raise PermissionError(13, "Permission denied")

    monkeypatch.setattr(locations, "held", fail)
    with pytest.raises(StorageError, match="Permission denied"):
        locations.remove_external("docs")


def test_the_command_line_user() -> None:
    """The account the process runs as."""
    paths.use_app(APP)
    assert local_user().subject == f"os:{local_user().name}"


@pytest.mark.parametrize(
    ("content", "refusal"),
    [(b"\xff", NoteTypeError), (b"x" * (store.MAX_NOTE_BYTES + 1), NoteTooLargeError)],
    ids=["not text", "too large"],
)
def test_a_note_that_cannot_be_read_is_not_held(
    notes: Notes, content: bytes, refusal: type[Exception]
) -> None:
    """A check-out that fails keeps nothing."""
    notes.create("a.md", "")
    (notes.location.root / "a.md").write_bytes(content)
    with pytest.raises(refusal):
        notes.check_out("a.md")
    assert notes.list_notes()[0][0].lock is None


def test_no_shared_note_without_a_record_of_its_creator(two: tuple[Notes, Notes]) -> None:
    """Without a record a note is anyone's to delete, so none is put there first."""
    ann, _ = two
    ann.create("mine.md", "text")
    ann.check_out("mine.md")
    ann.location.owners.write_text("{")
    with pytest.raises(StorageError):
        ann.create("ours.md", "text", SHARED)
    with pytest.raises(StorageError):
        ann.set_visibility("mine.md", SHARED)
    assert list(ann.location.root.rglob("*.md")) == []
    assert ann.read("mine.md").visibility == PRIVATE


def failing_moves(monkeypatch: pytest.MonkeyPatch, name: str) -> None:
    """Make every move onto a path of this name fail."""
    real = Path.replace

    def replace(self: Path, target: Path) -> Path:
        if Path(target).name == name:
            raise OSError(errno.EIO, os.strerror(errno.EIO))
        return real(self, target)

    monkeypatch.setattr(Path, "replace", replace)


def test_a_record_is_taken_back_with_a_note_that_cannot_be_put_there(
    two: tuple[Notes, Notes], monkeypatch: pytest.MonkeyPatch
) -> None:
    """A note that is written or moved in vain leaves no creator behind."""
    ann, _ = two
    ann.create("kept.md", "text", SHARED)
    ann.create("mine.md", "text")
    ann.check_out("mine.md")
    before = ann.location.owners.read_text()
    for name, refused in (
        ("ours.md", lambda: ann.create("ours.md", "text", SHARED)),
        ("mine.md", lambda: ann.set_visibility("mine.md", SHARED)),
    ):
        with monkeypatch.context() as patch:
            failing_moves(patch, name)
            with pytest.raises(StorageError):
                refused()
        assert ann.location.owners.read_text() == before


def test_a_note_whose_pictures_cannot_move_still_has_its_creator(
    two: tuple[Notes, Notes], monkeypatch: pytest.MonkeyPatch
) -> None:
    """The note is shared by then."""
    ann, bob = two
    ann.create("a.md", "text")
    ann.check_out("a.md")
    ann.add_image("a.md", "p.png", PNG)
    failing_moves(monkeypatch, "a.md.assets")
    with pytest.raises(StorageError):
        ann.set_visibility("a.md", SHARED)
    bob.check_out("a.md", SHARED)
    with pytest.raises(NoteForbiddenError, match="creator"):
        bob.delete("a.md", SHARED)


def test_a_location_waits_while_the_document_is_replaced(app_root: Path, tmp_path: Path) -> None:
    """Adding one reads the document and writes it back, which must not happen across a change."""
    folder = tmp_path / "mine"
    folder.mkdir()
    adding = threading.Thread(target=locations.add_external, args=("docs", str(folder)))
    with documents.changing("notes", paths.CORE):
        adding.start()
        adding.join(0.3)
        waited = adding.is_alive()
        config.save_config("notes", {"checkout_hours": 1}, paths.CORE)
    adding.join(10)
    assert waited
    assert locations.external_names() == ["docs"]
    assert locations.load_settings().checkout_hours == 1


def test_a_link_in_the_shared_folder_gives_no_second_name(two: tuple[Notes, Notes]) -> None:
    """A note reached through it is still its creator's, and so is one made through it."""
    ann, bob = two
    ann.create("sub/plan.md", "text", SHARED)
    (ann.location.root / "alias").symlink_to(ann.location.root / "sub")
    ann.create("alias/made.md", "text", SHARED)
    for path in ("alias/plan.md", "sub/made.md"):
        bob.check_out(path, SHARED)
        for take in (bob.delete, lambda found, _: bob.set_visibility(found, PRIVATE)):
            with pytest.raises(NoteForbiddenError, match="creator"):
                take(path, SHARED)
        bob.check_in(path, SHARED)


def test_removing_a_link_keeps_the_notes_creator(two: tuple[Notes, Notes]) -> None:
    """The note is still there."""
    ann, bob = two
    ann.create("real.md", "", SHARED)
    (ann.location.root / "alias.md").symlink_to(ann.location.root / "real.md")
    ann.check_out("alias.md")
    ann.delete("alias.md")
    bob.check_out("real.md")
    with pytest.raises(NoteForbiddenError, match="creator"):
        bob.delete("real.md")


@pytest.mark.parametrize("what", ["delete", "share"])
def test_a_note_whose_name_leaves_no_room_for_pictures(two: tuple[Notes, Notes], what: str) -> None:
    """It has none, and can be shared and deleted."""
    ann, _ = two
    name = "n" * 247 + ".md"
    ann.create(name, "text")
    ann.check_out(name)
    if what == "delete":
        ann.delete(name)
        assert ann.list_notes() == ([], False)
    else:
        assert ann.set_visibility(name, SHARED).lock.mine
        assert ann.read(name).visibility == SHARED


def test_a_full_disk_is_not_a_privacy_problem(
    notes: Notes, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The reason is said, and the file is not named."""

    def full(*args: object) -> None:
        raise OSError(errno.ENOSPC, os.strerror(errno.ENOSPC))

    monkeypatch.setattr(os, "fsync", full)
    with pytest.raises(StorageError, match="No space left") as raised:
        notes.create("patient.md", "text")
    assert "private" not in str(raised.value) and "patient" not in str(raised.value)


@pytest.mark.parametrize("what", ["save", "create"])
def test_a_view_of_a_deleted_profile_brings_nothing_back(app_root: Path, what: str) -> None:
    """One opened before the deletion, as `notes edit` is while its editor runs."""
    profiles.create_profile("Work")
    mine = Notes(locations.profile_location("Work"), ANN)
    mine.create("a.md", "")
    note = mine.check_out("a.md")
    profiles.delete_profile("Work")
    with pytest.raises(NoteNotFoundError):
        if what == "save":
            mine.save("a.md", "x", note.revision)
        else:
            mine.create("b.md", "")
    assert not (app_root / "profiles" / "Work").exists()


def test_a_folder_whose_name_is_not_utf8_is_refused_in_words(
    app_root: Path, tmp_path: Path
) -> None:
    """It can't be written into the settings."""
    folder = tmp_path / os.fsdecode(b"caf\xe9")
    folder.mkdir()
    with pytest.raises(NoteError, match="UTF-8"):
        locations.add_external("docs", str(folder))
    assert locations.external_names() == []


@pytest.mark.parametrize("linked", ["the data folder", "the notes folder"])
def test_notes_are_saved_through_a_link(
    tmp_path: Path, data_home: Path, monkeypatch: pytest.MonkeyPatch, linked: str
) -> None:
    """As when the data was moved to another disk and a link left in its place."""
    if linked == "the data folder":
        (tmp_path / "linked").symlink_to(data_home)
        monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "linked"))
    paths.use_app(APP)
    if linked == "the notes folder":
        (tmp_path / "elsewhere").mkdir()
        ephemeral = paths.ephemeral_dir(paths.CORE)
        ephemeral.mkdir(parents=True, exist_ok=True)
        (ephemeral / "notes").symlink_to(tmp_path / "elsewhere")
    mine = Notes(locations.core_location(), ANN)
    mine.create("ideas/a.md", "one")
    note = mine.check_out("ideas/a.md")
    mine.save("ideas/a.md", "two", note.revision)
    assert mine.add_image("ideas/a.md", "p.png", PNG)
    assert mine.read("ideas/a.md").content == "two"


def test_a_note_is_shared_and_taken_back_through_a_link(
    tmp_path: Path, data_home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "linked").symlink_to(data_home)
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "linked"))
    paths.use_app("multitude")
    mine = Notes(locations.core_location(), ANN)
    mine.create("ideas/a.md", "one", PRIVATE)
    mine.check_out("ideas/a.md", PRIVATE)
    assert mine.set_visibility("ideas/a.md", SHARED).visibility == SHARED
    mine.check_out("ideas/a.md", SHARED)
    assert mine.set_visibility("ideas/a.md", PRIVATE).content == "one"


@pytest.mark.parametrize("visibility", [PRIVATE, SHARED])
def test_nothing_is_written_through_a_link_to_what_is_not_there(
    tmp_path: Path, visibility: str
) -> None:
    """As to a disk that isn't mounted: what is made in its place would be hidden by it later."""
    paths.use_app("multitude")
    location = locations.core_location()
    folder = location.root if visibility == SHARED else location.private_root
    folder.parent.mkdir(parents=True, exist_ok=True)
    folder.symlink_to(tmp_path / "disk" / "notes")
    mine = Notes(location, ANN)
    with pytest.raises(StorageError, match="not mounted"):
        mine.create("ideas/a.md", "one", visibility)
    assert not (tmp_path / "disk").exists()
    assert not location.owners.exists() or "ideas" not in location.owners.read_text()


def test_a_note_is_not_shared_into_what_is_not_there(
    two: tuple[Notes, Notes], tmp_path: Path
) -> None:
    ann, _ = two
    ann.create("a.md", "text")
    ann.check_out("a.md")
    ann.location.root.symlink_to(tmp_path / "disk" / "notes")
    with pytest.raises(StorageError, match="not mounted"):
        ann.set_visibility("a.md", SHARED)
    assert not (tmp_path / "disk").exists()
    assert ann.read("a.md").visibility == PRIVATE


def two_filesystems(monkeypatch: pytest.MonkeyPatch) -> None:
    """Put the private and the shared notes as far apart as on two disks: no rename crosses."""
    real = Path.replace

    def replace(self: Path, target: Path) -> Path:
        if ("notes_private" in self.parts) != ("notes_private" in Path(target).parts):
            raise OSError(errno.EXDEV, os.strerror(errno.EXDEV))
        return real(self, target)

    monkeypatch.setattr(Path, "replace", replace)


def leftovers(location: locations.Location) -> list[str]:
    """Hidden files left among the notes."""
    return [
        path.name for root in (location.root, location.private_root) for path in root.rglob(".*")
    ]


def test_a_note_and_its_pictures_cross_to_another_filesystem_and_back(
    two: tuple[Notes, Notes], monkeypatch: pytest.MonkeyPatch
) -> None:
    ann, bob = two
    ann.create("ideas/a.md", "text")
    ann.check_out("ideas/a.md")
    ann.add_image("ideas/a.md", "p.png", PNG)
    private = ann.location.private_root / ANN.key / "ideas"
    (private / "a.md.assets" / "kept" / "deeper").mkdir(parents=True)  # put there by hand
    (private / "a.md.assets" / "kept" / "deeper" / "own.txt").write_text("mine")
    (private / "a.md.assets" / "link.png").symlink_to("p.png")
    os.utime(private / "a.md", (1_000_000, 1_000_000))
    two_filesystems(monkeypatch)
    for visibility, root, gone in (
        (SHARED, ann.location.root / "ideas", private),
        (PRIVATE, private, ann.location.root / "ideas"),
    ):
        moved = ann.set_visibility("ideas/a.md", visibility)
        assert (moved.visibility, moved.content, moved.modified) == (visibility, "text", 1_000_000)
        assert moved.lock.mine
        assert ann.read_image("ideas/a.md.assets/p.png", visibility)[0] == PNG
        assert (root / "a.md.assets" / "kept" / "deeper" / "own.txt").read_text() == "mine"
        assert os.readlink(root / "a.md.assets" / "link.png") == "p.png"
        assert not (gone / "a.md").exists() and not (gone / "a.md.assets").exists()
        assert stat.S_IMODE((root / "a.md").stat().st_mode) == 0o600
        assert stat.S_IMODE((root / "a.md.assets").stat().st_mode) == 0o700
        assert leftovers(ann.location) == []
    assert bob.list_notes() == ([], False)


def test_a_linked_pictures_folder_crosses_as_the_link_it_is(
    two: tuple[Notes, Notes], monkeypatch: pytest.MonkeyPatch
) -> None:
    ann, _ = two
    ann.create("a.md", "text")
    ann.check_out("a.md")
    private = ann.location.private_root / ANN.key
    (private / "mine").mkdir()
    (private / "mine" / "p.png").write_bytes(PNG)
    (private / "a.md.assets").symlink_to(private / "mine")
    two_filesystems(monkeypatch)
    ann.set_visibility("a.md", SHARED)
    assert os.readlink(ann.location.root / "a.md.assets") == str(private / "mine")
    assert not os.path.lexists(private / "a.md.assets")
    assert (private / "mine" / "p.png").read_bytes() == PNG  # what it led to stays


@pytest.mark.parametrize("what", ["the copy", "the copy of the pictures", "the removal"])
def test_a_crossing_that_fails_leaves_the_note_where_it_was(
    two: tuple[Notes, Notes], monkeypatch: pytest.MonkeyPatch, what: str
) -> None:
    ann, bob = two
    ann.create("a.md", "text")
    ann.check_out("a.md")
    ann.add_image("a.md", "p.png", PNG)
    pictures = ann.location.private_root / ANN.key / "a.md.assets"
    two_filesystems(monkeypatch)
    real_unlink = Path.unlink

    def stuck(self: Path, missing_ok: bool = False) -> None:
        if self.name == "a.md" and "notes_private" in self.parts:
            raise OSError(errno.EIO, os.strerror(errno.EIO))
        real_unlink(self, missing_ok)

    real_fsync = os.fsync
    calls = []

    def full_at_the_copy(handle: int) -> None:
        calls.append(handle)
        if len(calls) == 2:  # the record of the creator is written first, then the copy
            raise OSError(errno.ENOSPC, os.strerror(errno.ENOSPC))
        real_fsync(handle)

    if what == "the copy":
        monkeypatch.setattr(os, "fsync", full_at_the_copy)
    elif what == "the removal":
        monkeypatch.setattr(Path, "unlink", stuck)
    else:
        os.mkfifo(pictures / "pipe")  # which a rename would take, and a copy can't
    with pytest.raises(StorageError) as raised:
        ann.set_visibility("a.md", SHARED)
    assert "a.md" not in str(raised.value)
    assert ann.read("a.md").visibility == PRIVATE
    assert ann.read_image("a.md.assets/p.png", PRIVATE)[0] == PNG
    assert bob.list_notes() == ([], False)
    assert not (ann.location.root / "a.md.assets").exists()
    assert leftovers(ann.location) == []
    assert json.loads(ann.location.owners.read_text()) == {}
