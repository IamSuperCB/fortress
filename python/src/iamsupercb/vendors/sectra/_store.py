"""What the Sectra stores (worklists, teaching files) share: checking values and writing files."""

import contextlib
import unicodedata
from collections.abc import Iterator
from pathlib import Path

from iamsupercb import paths
from iamsupercb.locks import locked
from iamsupercb.permissions import make_private_dirs, staged
from iamsupercb.vendors.sectra.launcher.request import has_forbidden_characters

MAX_NAME_LENGTH = 100
MAX_VALUE_LENGTH = 200  # one identifier of a study


def directory(kind: str, profile: str | None) -> Path:
    """The folder of one of the stores in a profile, or in the active one. It may not exist."""
    return paths.ephemeral_dir(profile) / "sectra" / kind


def has_control_characters(value: str, *, allowed: str = "") -> bool:
    """Whether `value` holds a control character or a lone surrogate, other than those `allowed`."""
    return any(
        unicodedata.category(character) in ("Cc", "Cs") and character not in allowed
        for character in value
    )


def identifier_problem(value: str) -> str | None:
    """Why a launch could not use `value` as an identifier, or None."""
    if len(value) > MAX_VALUE_LENGTH:
        return f"at most {MAX_VALUE_LENGTH} characters."
    if has_forbidden_characters(value):
        return "must not contain &, =, #, whitespace or control characters."
    return None


@contextlib.contextmanager
def changing(folder: Path) -> Iterator[None]:
    """Make a store's folder, for its owner only, and hold its lock, so that no change is lost.
    The profile's own folder is never made: one that was deleted stays deleted.

    Raises:
        OSError: If the folder or its lock file cannot be made or opened.
    """
    # `<profile>/ephemeral/sectra/<kind>`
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
