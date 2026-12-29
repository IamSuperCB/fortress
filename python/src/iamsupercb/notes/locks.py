"""Check-outs: who is changing a note, one record for each."""

import contextlib
import hashlib
import json
import os
from collections.abc import Iterator
from dataclasses import asdict, dataclass
from pathlib import Path

from iamsupercb.locks import locked
from iamsupercb.permissions import make_private_dirs, staged


@dataclass(frozen=True)
class Checkout:
    """A note held by one user until a time."""

    subject: str
    name: str
    expires: float


@contextlib.contextmanager
def held(folder: Path) -> Iterator[None]:
    """Take turns with every other process and thread that changes these notes. The folder is
    `<core or profile>/ephemeral/<name>`."""
    # The core's or the profile's own folder is not made: a deleted profile stays deleted.
    make_private_dirs(folder, within=folder.parent.parent)
    with locked(folder / ".lock"):
        yield


def _record(folder: Path, file: Path) -> Path:
    """The record of a note, which is known by where its file really is."""
    return folder / f"{hashlib.sha256(os.fsencode(file)).hexdigest()}.json"


def read(folder: Path, file: Path, now: float) -> Checkout | None:
    """Who has a note now, if anyone."""
    try:
        found = Checkout(**json.loads(_record(folder, file).read_text(encoding="utf-8")))
        return found if found.expires > now else None
    except (OSError, ValueError, TypeError):
        return None


def write(folder: Path, file: Path, checkout: Checkout) -> None:
    """Record who has a note."""
    record = _record(folder, file)
    with staged(record, json.dumps(asdict(checkout))) as temp:
        temp.replace(record)


def clear(folder: Path, file: Path) -> None:
    """Let a note go."""
    _record(folder, file).unlink(missing_ok=True)


def move(folder: Path, old: Path, new: Path) -> None:
    """Keep a check-out with a note that moves."""
    with contextlib.suppress(FileNotFoundError):
        _record(folder, old).replace(_record(folder, new))
