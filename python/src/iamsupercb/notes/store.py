"""One user's view of the notes in one location."""

import contextlib
import errno
import hashlib
import json
import os
import re
import secrets
import shutil
import stat
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass, replace
from pathlib import Path
from urllib.parse import quote

from iamsupercb import osinfo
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
from iamsupercb.fastapi.limits import MAX_IMAGE_BYTES
from iamsupercb.notes import locks
from iamsupercb.notes.locations import Location, load_settings
from iamsupercb.notes.safepath import (
    ASSETS,
    IMAGE_TYPES,
    MAX_NAME_BYTES,
    image_parts,
    inside,
    note_parts,
    read_inside,
    split,
    suffix_of,
)
from iamsupercb.permissions import make_private_dirs, staged

MAX_NOTE_BYTES = 1024 * 1024
MAX_LISTED = 2000
PRIVATE = "private"
SHARED = "shared"

#: How each kind of picture begins.
_SIGNATURES: dict[str, Callable[[bytes], bool]] = {
    "image/png": lambda data: data.startswith(b"\x89PNG\r\n\x1a\n"),
    "image/jpeg": lambda data: data.startswith(b"\xff\xd8\xff"),
    "image/gif": lambda data: data.startswith((b"GIF87a", b"GIF89a")),
    "image/webp": lambda data: data[:4] == b"RIFF" and data[8:12] == b"WEBP",
}


@dataclass(frozen=True)
class User:
    """Someone who reads and writes notes."""

    subject: str
    name: str

    @property
    def key(self) -> str:
        """The name of the folder of this user's private notes."""
        readable = re.sub(r"[^a-z0-9]+", "-", self.subject.lower()).strip("-")[:40]
        return f"{readable}-{hashlib.sha256(self.subject.encode()).hexdigest()[:12]}"


def local_user() -> User:
    """The command line's user: the same person as signing in with the account's password."""
    name = osinfo.process_username()
    return User(f"os:{name}", name)


@dataclass(frozen=True)
class Lock:
    """A check-out as its reader sees it."""

    user: str
    expires: float
    mine: bool


@dataclass(frozen=True)
class NoteInfo:
    """A note in a list."""

    path: str
    visibility: str | None
    size: int
    modified: float
    lock: Lock | None


@dataclass(frozen=True)
class Note:
    """A note and its content."""

    path: str
    visibility: str | None
    content: str
    #: What a change must name, to show what it started from.
    revision: str
    modified: float
    lock: Lock | None


@contextlib.contextmanager
def _files() -> Iterator[None]:
    """Report a filesystem failure without any file's name, which may say something private."""
    try:
        yield
    except PermissionError:
        raise NoteForbiddenError("permission to that file is denied") from None
    except FileNotFoundError:
        raise NoteNotFoundError("that file is gone") from None
    except (FileExistsError, NotADirectoryError):
        raise NoteExistsError("a file is where a folder should be") from None
    except OSError as error:
        raise StorageError(f"the notes could not be accessed: {error.strerror}") from None


def _revision(data: bytes) -> str:
    """The revision of a note's content."""
    return hashlib.sha256(data).hexdigest()


def _encode(content: str) -> bytes:
    """A note's text as the bytes of its file."""
    try:
        data = content.encode()
    except UnicodeEncodeError:
        raise NoteError("the text holds half a character") from None
    if len(data) > MAX_NOTE_BYTES:
        raise NoteTooLargeError(f"a note is at most {MAX_NOTE_BYTES // (1024 * 1024)} MiB")
    return data


class Notes:
    """One user's view of one location."""

    def __init__(
        self, location: Location, user: User, clock: Callable[[], float] = time.time
    ) -> None:
        self.location = location
        self.user = user
        self._clock = clock

    @property
    def has_visibility(self) -> bool:
        """Whether notes here are private or shared."""
        return self.location.private_root is not None

    def _visibilities(self) -> tuple[str | None, ...]:
        """Where to look, in order."""
        return (PRIVATE, SHARED) if self.has_visibility else (None,)

    def _check_visibility(self, visibility: str | None) -> None:
        """Refuse a visibility this location doesn't have."""
        if visibility is not None and visibility not in self._visibilities():
            raise NoteError(
                "a note is private or shared"
                if self.has_visibility
                else "notes here have no private or shared"
            )

    def _root(self, visibility: str | None) -> Path:
        """The folder of this user's view of one visibility."""
        if visibility == PRIVATE:
            return self.location.private_root / self.user.key
        return self.location.root

    def _find(self, path: str, visibility: str | None) -> tuple[str | None, Path]:
        """Where a note is, taking the user's private one first."""
        parts = note_parts(path)
        self._check_visibility(visibility)
        for each in (visibility,) if visibility else self._visibilities():
            file = inside(self._root(each), parts, note_parts)
            if file.is_file():
                return each, file
        raise NoteNotFoundError(f"there is no note {path}")

    def _lock(self, file: Path) -> Lock | None:
        """The check-out of a note."""
        found = locks.read(self.location.locks, file, self._clock())
        if found is None:
            return None
        return Lock(found.name, found.expires, found.subject == self.user.subject)

    def _note(self, path: str, visibility: str | None, file: Path) -> Note:
        """A note as it is now."""
        data = read_inside(self._root(visibility), file, MAX_NOTE_BYTES)
        try:
            content = data.decode()
        except UnicodeDecodeError:
            raise NoteTypeError("that note is not UTF-8 text") from None
        return Note(
            path, visibility, content, _revision(data), file.stat().st_mtime, self._lock(file)
        )

    @contextlib.contextmanager
    def _changing(self) -> Iterator[None]:
        """Alone with the location's notes, if they may be changed."""
        if not self.location.writeable:
            raise NoteForbiddenError(f"{self.location.id} is read-only")
        with _files(), locks.held(self.location.locks):
            yield

    def _require_checkout(self, file: Path) -> None:
        """Refuse a change by someone who has not checked the note out."""
        lock = self._lock(file)
        if lock is None:
            raise NoteLockedError("check the note out first")
        if not lock.mine:
            raise NoteLockedError(f"the note is checked out by {lock.user}")

    def _owners(self) -> dict[str, str]:
        """Who created each shared note."""
        try:
            owners = json.loads(self.location.owners.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return {}
        except (OSError, ValueError):
            owners = None
        # Refuse rather than forget: anyone could then delete anyone's note.
        if not isinstance(owners, dict):
            raise StorageError(f"{self.location.owners.name} can't be read")
        return owners

    def _set_owner(self, path: str, subject: str | None) -> None:
        """Record or forget a shared note's creator."""
        owners = self._owners()
        if subject is None:
            owners.pop(path, None)
        else:
            owners[path] = subject
        with staged(self.location.owners, json.dumps(owners)) as temp:
            temp.replace(self.location.owners)

    @contextlib.contextmanager
    def _claiming(self, path: str) -> Iterator[None]:
        """Record this user as a shared note's creator before the note is put there, as one with
        no record is anyone's. The record is taken back if the note can't be put there."""
        before = self._owners().get(path)
        self._set_owner(path, self.user.subject)
        try:
            yield
        except BaseException:
            with contextlib.suppress(StorageError, OSError):  # what failed first is what to say
                self._set_owner(path, before)
            raise

    def _owned_as(self, file: Path) -> str:
        """What a shared note's creator is recorded under: where its file really is, so that a
        link in the folder gives it no second name, which nobody would have created."""
        return file.relative_to(self._root(SHARED).resolve()).as_posix()

    def _require_creator(self, path: str) -> None:
        """Only its creator takes a shared note away. One with no record is anyone's."""
        creator = self._owners().get(path)
        if creator is not None and creator != self.user.subject:
            raise NoteForbiddenError("only the note's creator can do that")

    def _make_folder(self, folder: Path, root: Path) -> None:
        """Make the folder a file goes in. `root` is the notes folder that holds it, by name."""
        # A link to a disk that isn't mounted: what is made there lands beside the disk, and is
        # hidden by it later. `folder` has its links followed, so `root` is what shows them.
        if any(part.is_symlink() and not part.exists() for part in (root, *root.parents)):
            raise StorageError(
                "the notes folder is a link to something that is not there, such as a disk "
                "that is not mounted"
            )
        if self.location.external:
            folder.mkdir(parents=True, exist_ok=True)
            return
        # Not the core's or the profile's own folder: a deleted profile stays deleted. Links are
        # followed in it as they are in `folder`, which may have been reached through one.
        scope = self.location.locks.parent.parent
        real, folder = scope.resolve(), folder.resolve()
        if folder.is_relative_to(real):
            make_private_dirs(folder, within=real)
        elif scope.is_dir():  # the notes folder itself is a link that leads out of it
            make_private_dirs(folder)
        else:
            raise NoteNotFoundError("there are no notes here any more")

    def _write(self, file: Path, data: bytes, visibility: str | None) -> None:
        """Replace a file whole."""
        self._make_folder(file.parent, self._root(visibility))
        if not self.location.external:
            with _private(file, data) as temp:
                temp.replace(file)
            return
        # The owner's own folder: keep who may read a file, and let the umask rule a new one.
        temp = file.with_name(f".{secrets.token_hex(8)}.tmp")
        try:
            handle = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o666)
            with os.fdopen(handle, "wb") as opened:
                if file.exists():
                    with contextlib.suppress(OSError):  # a filesystem without permissions
                        os.fchmod(handle, stat.S_IMODE(file.stat().st_mode))
                opened.write(data)
                opened.flush()
                os.fsync(handle)
            temp.replace(file)
        finally:
            temp.unlink(missing_ok=True)

    def list_notes(self) -> tuple[list[NoteInfo], bool]:
        """The notes, and whether there were too many to list them all."""
        found: list[NoteInfo] = []
        with _files():
            for visibility in self._visibilities():
                root = self._root(visibility)
                for folder, folders, files in os.walk(root):  # links to folders aren't entered
                    folders[:] = sorted(
                        name
                        for name in folders
                        if not name.startswith(".") and not name.casefold().endswith(ASSETS)
                    )
                    for name in sorted(files):
                        path = (Path(folder) / name).relative_to(root).as_posix()
                        try:
                            file = inside(root, note_parts(path), note_parts)
                            info = file.stat()
                        except (NoteError, OSError):
                            continue  # not a note, or gone
                        if not stat.S_ISREG(info.st_mode):
                            continue
                        if len(found) >= MAX_LISTED:
                            return _sorted(found), True
                        found.append(
                            NoteInfo(
                                path, visibility, info.st_size, info.st_mtime, self._lock(file)
                            )
                        )
        return _sorted(found), False

    def read(self, path: str, visibility: str | None = None) -> Note:
        """A note."""
        with _files():
            visibility, file = self._find(path, visibility)
            return self._note(path, visibility, file)

    def create(self, path: str, content: str, visibility: str | None = None) -> Note:
        """A new note, private unless asked otherwise where there is a choice."""
        parts = note_parts(path)
        self._check_visibility(visibility)
        visibility = visibility or self._visibilities()[0]
        data = _encode(content)
        with self._changing():
            for each in self._visibilities():
                if os.path.lexists(self._root(each).joinpath(*parts)):
                    raise NoteExistsError(f"there is a note {path} already")
            file = inside(self._root(visibility), parts, note_parts)
            shared = visibility == SHARED
            with self._claiming(self._owned_as(file)) if shared else contextlib.nullcontext():
                self._write(file, data, visibility)
            return self._note(path, visibility, file)

    def save(self, path: str, content: str, revision: str, visibility: str | None = None) -> Note:
        """Change a note that is checked out, unless it has changed since `revision`."""
        data = _encode(content)
        with self._changing():
            visibility, file = self._find(path, visibility)
            self._require_checkout(file)
            if _revision(read_inside(self._root(visibility), file, MAX_NOTE_BYTES)) != revision:
                raise NoteConflictError("the note has changed since you read it")
            self._write(file, data, visibility)
            return self._note(path, visibility, file)

    def delete(self, path: str, visibility: str | None = None) -> None:
        """Remove a note that is checked out, and its pictures."""
        with self._changing():
            visibility, file = self._find(path, visibility)
            self._require_checkout(file)
            if visibility == SHARED:
                self._require_creator(self._owned_as(file))
            named = self._root(visibility).joinpath(*note_parts(path))
            linked = named.is_symlink()
            named.unlink()  # a link goes, and what it points at stays
            if pictures := _pictures_of(named):
                _remove_pictures(pictures)
            if visibility == SHARED and not linked:  # the note of a removed link is still there
                self._set_owner(self._owned_as(file), None)
            locks.clear(self.location.locks, file)

    def set_visibility(self, path: str, visibility: str) -> Note:
        """Share a private note, or take back a shared one you created."""
        if not self.has_visibility:
            raise NoteError("notes here have no private or shared")
        parts = note_parts(path)
        self._check_visibility(visibility)
        with self._changing():
            new_root = self._root(visibility)
            target = inside(new_root, parts, note_parts)
            current = SHARED if visibility == PRIVATE else PRIVATE
            if not inside(self._root(current), parts, note_parts).is_file() and target.is_file():
                return self._note(path, visibility, target)  # it is there already
            current, file = self._find(path, current)
            self._require_checkout(file)
            if current == SHARED:
                self._require_creator(self._owned_as(file))
            named = self._root(current).joinpath(*parts)
            if named.is_symlink():
                raise NoteForbiddenError("that note is a link, which only its owner can move")
            pictures = _pictures_of(named)
            new_named = new_root.joinpath(*parts)
            new_pictures = _pictures_of(new_named)
            if os.path.lexists(new_named) or (new_pictures and os.path.lexists(new_pictures)):
                raise NoteExistsError(f"there is a {visibility} note {path} already")
            self._make_folder(new_named.parent, new_root)
            shared = visibility == SHARED
            with self._claiming(self._owned_as(target)) if shared else contextlib.nullcontext():
                _move(named, new_named, pictures, new_pictures)
            if pictures and pictures.is_dir():  # a move across filesystems has taken them
                pictures.replace(new_pictures)
            locks.move(self.location.locks, file, target)
            if visibility == PRIVATE:  # only now that it is no longer there for others
                self._set_owner(self._owned_as(file), None)
            return self._note(path, visibility, target)

    def add_image(
        self, path: str, name: str, data: bytes, visibility: str | None = None
    ) -> tuple[str, str]:
        """Attach a picture to a checked-out note: its Markdown link and its path."""
        if "/" in name:
            raise NoteError("a picture's name holds no `/`")
        image_parts(name)
        if len(data) > MAX_IMAGE_BYTES:
            raise NoteTooLargeError(f"a picture is at most {MAX_IMAGE_BYTES // (1024 * 1024)} MiB")
        if not _SIGNATURES[IMAGE_TYPES[suffix_of(name)]](data):
            raise NoteTypeError("the file is not the kind of picture its name says")
        with self._changing():
            visibility, file = self._find(path, visibility)
            self._require_checkout(file)
            *folders, note_name = note_parts(path)
            assets = note_name + ASSETS
            if len(assets.encode()) > MAX_NAME_BYTES:
                raise NoteError("the note's name is too long to hold pictures")
            root = self._root(visibility)
            stem, suffix = Path(name).stem, Path(name).suffix
            candidate, number = name, 1
            while os.path.lexists(root.joinpath(*folders, assets, candidate)):
                number += 1
                candidate = f"{stem}-{number}{suffix}"
            image = "/".join((*folders, assets, candidate))
            self._write(inside(root, split(image), image_parts), data, visibility)
        label = re.sub(r"([\[\]\\])", r"\\\1", stem)
        return f"![{label}]({quote(f'{assets}/{candidate}')})", image

    def read_image(self, path: str, visibility: str | None = None) -> tuple[bytes, str]:
        """A picture's content and type. `path` is from the top of the location."""
        parts = image_parts(path)
        self._check_visibility(visibility)
        with _files():
            for each in (visibility,) if visibility else self._visibilities():
                file = inside(self._root(each), parts, image_parts)
                if file.is_file():
                    data = read_inside(self._root(each), file, MAX_IMAGE_BYTES)
                    media_type = IMAGE_TYPES[suffix_of(parts[-1])]
                    if not _SIGNATURES[media_type](data):
                        raise NoteTypeError("the file is not the kind of picture its name says")
                    return data, media_type
        raise NoteNotFoundError(f"there is no picture {path}")

    def check_out(self, path: str, visibility: str | None = None) -> Note:
        """Take a note to change it, or keep it longer."""
        hours = load_settings().checkout_hours
        with self._changing():
            visibility, file = self._find(path, visibility)
            lock = self._lock(file)
            if lock is not None and not lock.mine:
                raise NoteLockedError(f"the note is checked out by {lock.user}")
            expires = self._clock() + hours * 3600
            # Read first: a note that can't be read is not held.
            note = self._note(path, visibility, file)
            locks.write(
                self.location.locks,
                file,
                locks.Checkout(self.user.subject, self.user.name, expires),
            )
            return replace(note, lock=Lock(self.user.name, expires, True))

    def check_in(self, path: str, visibility: str | None = None, *, force: bool = False) -> Note:
        """Let a note go. `force` takes it from someone else, which only the command line does."""
        with self._changing():
            visibility, file = self._find(path, visibility)
            lock = self._lock(file)
            if lock is not None and not lock.mine and not force:
                raise NoteLockedError(f"the note is checked out by {lock.user}")
            locks.clear(self.location.locks, file)
            return self._note(path, visibility, file)


@contextlib.contextmanager
def _private(path: Path, data: bytes) -> Iterator[Path]:
    """`staged`, whose failure doesn't name the file, which may say something private."""
    try:
        with staged(path, data) as temp:
            yield temp
    except StorageError as error:
        if isinstance(cause := error.__cause__, OSError):
            raise StorageError(f"the note could not be written: {cause.strerror}") from None
        raise StorageError("the data folder can't keep that file private") from None


def _copy(source: Path, target: Path) -> None:
    """Copy a file, a link or a folder to a name that is free, keeping each file's date."""
    if source.is_symlink():
        target.symlink_to(os.readlink(source))
    elif source.is_dir():
        target.mkdir(mode=0o700)
        for entry in source.iterdir():
            _copy(entry, target / entry.name)
    elif source.is_file():
        found = source.stat()
        with _private(target, source.read_bytes()) as temp:
            os.utime(temp, ns=(found.st_atime_ns, found.st_mtime_ns))
            temp.replace(target)
    else:  # reading a pipe would never end
        raise StorageError("a pipe or a device can't be moved to another filesystem")


def _discard(path: Path) -> None:
    """Remove a copy that is not to stay, if it is there."""
    if path.is_dir() and not path.is_symlink():
        shutil.rmtree(path, ignore_errors=True)
    else:
        path.unlink(missing_ok=True)


def _copy_whole(source: Path, target: Path) -> None:
    """Copy to a name that is free, which holds nothing until it holds all of `source`."""
    temp = target.with_name(f".{secrets.token_hex(8)}.tmp")
    try:
        _copy(source, temp)
        temp.replace(target)
    finally:
        _discard(temp)  # only there still if the copy failed


def _move(note: Path, new_note: Path, pictures: Path | None, new_pictures: Path | None) -> None:
    """Move a note to a name that is free. No rename reaches another filesystem: there the note and
    its pictures are both copied before either original is removed, so that a full disk leaves them
    together where they were. Otherwise the pictures are the caller's to move."""
    try:
        note.replace(new_note)
        return
    except OSError as error:
        if error.errno != errno.EXDEV:
            raise
    carried = pictures if pictures and pictures.is_dir() else None
    copies: list[Path] = []
    try:
        _copy_whole(note, new_note)
        copies.append(new_note)
        if carried:
            _copy_whole(carried, new_pictures)
            copies.append(new_pictures)
        note.unlink()
    except BaseException:
        for copy in copies:
            _discard(copy)
        raise
    if carried and carried.is_symlink():
        carried.unlink()
    elif carried:
        shutil.rmtree(carried)  # should this stop halfway, the whole copy stays


def _sorted(found: list[NoteInfo]) -> list[NoteInfo]:
    """Notes by path."""
    return sorted(found, key=lambda note: (note.path.casefold(), note.path, note.visibility or ""))


def _pictures_of(note: Path) -> Path | None:
    """The folder a note's pictures are in, or `None` when its name is too long for there to be
    one. Looking for such a name fails."""
    name = note.name + ASSETS
    return note.with_name(name) if len(name.encode()) <= MAX_NAME_BYTES else None


def _remove_pictures(folder: Path) -> None:
    """Remove a note's pictures, leaving anything else someone put there."""
    if folder.is_symlink() or not folder.is_dir():
        return
    for entry in folder.iterdir():
        if suffix_of(entry.name) in IMAGE_TYPES and (entry.is_symlink() or entry.is_file()):
            entry.unlink()
    if not any(folder.iterdir()):
        folder.rmdir()
