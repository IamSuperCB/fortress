"""What the stores (worklists, teaching files) share: where they are, checking values and writing
files. The values are what a Sectra launch is made from, so they are checked as one is."""

import contextlib
import unicodedata
from collections.abc import Iterator
from pathlib import Path

from iamsupercb import paths
from iamsupercb.locks import locked
from iamsupercb.log import get_logger
from iamsupercb.permissions import make_private_dirs, staged
from iamsupercb.values import value_problem

MAX_NAME_LENGTH = 100

logger = get_logger(__name__)
_told: set[Path] = set()  # former folders already warned about


def directory(kind: str, profile: str | None) -> Path:
    """The folder of one of the stores in a profile, or in the active one. It may not exist.

    Earlier versions kept the stores under `sectra/`: one that is still there is moved here, whole.

    Raises:
        OSError: If it is there and can't be moved, so that it is never taken to be empty.
    """
    ephemeral = paths.ephemeral_dir(profile)
    folder = ephemeral / "informatics" / kind
    former = ephemeral / "sectra" / kind
    if former.is_dir() and not folder.exists():
        make_private_dirs(folder.parent, within=ephemeral.parent)
        try:
            former.rename(folder)
        except OSError:
            if not folder.is_dir():  # else another request has just moved it
                raise
    elif former not in _told and any(former.glob("*.json")):
        # A 0.3.2 or earlier process that ran after the move. Once is enough: this is asked often.
        _told.add(former)
        logger.warning(
            "%s holds files written by an earlier version after its files moved to %s: they are "
            "not read",
            former,
            folder,
        )
    return folder


def has_control_characters(value: str, *, allowed: str = "") -> bool:
    """Whether `value` holds a control character or a lone surrogate, other than those `allowed`."""
    return any(
        unicodedata.category(character) in ("Cc", "Cs") and character not in allowed
        for character in value
    )


def identifier(field: str, value: str | None, refusal: type[Exception]) -> str | None:
    """`value` as a store keeps an identifier: trimmed, or None if it is blank.

    A value a launch could not use is refused with `refusal`, which names the `field` and never
    the value.
    """
    cleaned = (value or "").strip()
    if problem := value_problem(cleaned):
        raise refusal(f"{field}: {problem}.")
    return cleaned or None


@contextlib.contextmanager
def changing(folder: Path) -> Iterator[None]:
    """Make a store's folder, for its owner only, and hold its lock, so that no change is lost.
    The profile's own folder is never made: one that was deleted stays deleted.

    Raises:
        OSError: If the folder or its lock file cannot be made or opened.
    """
    # `<profile>/ephemeral/informatics/<kind>`
    make_private_dirs(folder, within=folder.parents[2])
    with locked(folder / ".mutex"):
        yield


def write_private(path: Path, text: str) -> None:
    """Replace `path` with `text`, whole or not at all, readable by the server's account only.

    Raises:
        StorageError: If it cannot be written or kept private; `path` is then as it was.
        OSError: If it cannot be moved into place.
    """
    with staged(path, text) as temp:
        temp.replace(path)
