"""What a path inside a notes location may be, and that nothing leaves the location."""

import os
import stat
import unicodedata
from collections.abc import Callable
from pathlib import Path

from iamsupercb.errors import NoteError, NoteNotFoundError, NoteTooLargeError, NoteTypeError

MAX_PATH_CHARS = 1024
MAX_NAME_BYTES = 255
NOTE_TYPES = frozenset({".md", ".txt"})
IMAGE_TYPES = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".gif": "image/gif",
    ".webp": "image/webp",
}
#: A note's pictures are in a folder named after its file with this ending.
ASSETS = ".assets"

# Characters some filesystem can't hold, besides the control characters.
_BAD_CHARACTERS = frozenset('<>:"\\|?*')
_DEVICES = frozenset(
    {"con", "prn", "aux", "nul"}
    | {f"{port}{number}" for port in ("com", "lpt") for number in "123456789¹²³"}
)

type Check = Callable[[str], list[str]]


def _check_name(name: str) -> None:
    """Refuse a file or folder name that is hidden, or that some system can't hold."""
    if not name or name.startswith("."):
        raise NoteError("a name can't be empty or start with a dot")
    if name.endswith((".", " ")):
        raise NoteError("a name can't end with a dot or a space")
    if any(c in _BAD_CHARACTERS or unicodedata.category(c) in ("Cc", "Cs") for c in name):
        raise NoteError("a name can't hold < > : \" \\ | ? * or control characters")
    if name.split(".")[0].rstrip().casefold() in _DEVICES:
        raise NoteError(f"{name} is the name of a device")
    if len(name.encode()) > MAX_NAME_BYTES:
        raise NoteError("a name in that path is too long")


def split(path: str) -> list[str]:
    """The parts of a relative, `/`-separated path that is safe to use."""
    if len(path) > MAX_PATH_CHARS:
        raise NoteError("that path is too long")
    parts = path.split("/")
    for part in parts:
        _check_name(part)
    return parts


def suffix_of(name: str) -> str:
    """A file name's ending, in lower case."""
    return Path(name).suffix.casefold()


def note_parts(path: str) -> list[str]:
    """The parts of a note's path."""
    parts = split(path)
    if any(part.casefold().endswith(ASSETS) for part in parts[:-1]):
        raise NoteError("a folder ending in .assets holds a note's pictures, not notes")
    if suffix_of(parts[-1]) not in NOTE_TYPES:
        raise NoteTypeError("a note is a .md or .txt file")
    return parts


def image_parts(path: str) -> list[str]:
    """The parts of a picture's path."""
    parts = split(path)
    if suffix_of(parts[-1]) not in IMAGE_TYPES:
        raise NoteTypeError("a picture is a .png, .jpg, .jpeg, .gif or .webp file")
    return parts


def inside(root: Path, parts: list[str], check: Check) -> Path:
    """The real file a path names, refusing a link that leads anywhere it shouldn't."""
    try:
        real_root = root.resolve()
        target = real_root.joinpath(*parts).resolve()
    except (OSError, RuntimeError):  # a loop of links
        raise NoteError("that path can't be followed") from None
    if not target.is_relative_to(real_root):
        raise NoteError("that path leaves the notes")
    # A link must end at the same kind of file, not at a hidden one.
    check(target.relative_to(real_root).as_posix())
    return target


def read_inside(root: Path, file: Path, limit: int) -> bytes:
    """The content of a file `inside` gave, checked again once it is open."""
    # `O_NONBLOCK`: a pipe with a note's name must not hang the reader.
    handle = os.open(file, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        # A folder on the way may have been swapped for a link since the path was checked.
        if not Path(os.readlink(f"/proc/self/fd/{handle}")).is_relative_to(root.resolve()):
            raise NoteError("that path leaves the notes")
        if not stat.S_ISREG(os.fstat(handle).st_mode):
            raise NoteNotFoundError("that is not a file")
        with os.fdopen(handle, "rb", closefd=False) as opened:
            data = opened.read(limit + 1)
    finally:
        os.close(handle)
    if len(data) > limit:
        raise NoteTooLargeError(f"that file is over {limit // (1024 * 1024)} MiB")
    return data
