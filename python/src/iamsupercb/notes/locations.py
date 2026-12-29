"""Where notes are kept: the core, a profile, or a folder of the owner's that is registered."""

import contextlib
import os
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from iamsupercb import config, documents, paths, profiles
from iamsupercb.errors import (
    ConfigNotFoundError,
    NoteError,
    NoteExistsError,
    NoteForbiddenError,
    NoteNotFoundError,
    ProfileError,
    StorageError,
)
from iamsupercb.notes.locks import held

DOCUMENT = "notes"
CORE_ID = "core"
_PROFILE = "profile:"
_EXTERNAL = "external:"


class ExternalFolder(BaseModel):
    """A folder outside the data folder that holds notes."""

    model_config = ConfigDict(extra="forbid")

    path: str = Field(min_length=1)
    writeable: bool = False


class NotesSettings(BaseModel):
    """The core document `notes`."""

    model_config = ConfigDict(extra="forbid")

    checkout_hours: float = Field(8, gt=0, le=720)
    external: dict[str, ExternalFolder] = {}


@dataclass(frozen=True)
class Location:
    """One place notes live, and where the app keeps what it knows about them."""

    id: str
    #: The shared notes, or all of them where there is no visibility.
    root: Path
    #: The app's folder for check-outs.
    locks: Path
    writeable: bool = True
    #: A folder per user for private notes, where an app has them.
    private_root: Path | None = None
    #: The record of who created each shared note.
    owners: Path | None = None
    #: A folder of the owner's, whose files keep their own permissions.
    external: bool = False


def load_settings() -> NotesSettings:
    """The notes settings, or the defaults while there is no document."""
    try:
        value = config.load_config(DOCUMENT, paths.CORE)
    except ConfigNotFoundError:
        return NotesSettings()
    return documents.parse(DOCUMENT, NotesSettings, value)


def _kept(location_id: str, ephemeral: Path) -> Location:
    """A location inside the data folder."""
    several = paths.app_name() in paths.MULTI_USER_APPS
    return Location(
        id=location_id,
        root=ephemeral / "notes",
        locks=ephemeral / "notes_locks",
        private_root=ephemeral / "notes_private" if several else None,
        owners=ephemeral / "notes_owners.json" if several else None,
    )


def core_location() -> Location:
    """The notes the app has once."""
    return _kept(CORE_ID, paths.ephemeral_dir(paths.CORE))


def profile_location(name: str) -> Location:
    """One profile's notes."""
    try:
        folder = profiles.resolve(name)
    except ProfileError as error:
        raise NoteNotFoundError(str(error)) from None
    return _kept(f"{_PROFILE}{folder}", paths.ephemeral_dir(folder))


def _holds(folder: Path, other: Path) -> bool:
    """Whether `other` is `folder` or below it, however either is spelled."""
    return folder.exists() and any(
        p.exists() and os.path.samefile(p, folder) for p in (other, *other.parents)
    )


def _usable_folder(path: str) -> Path:
    """An external folder that exists and is apart from the data folder."""
    try:
        data = (paths.base_dir() / paths.VENDOR).resolve()
        folder = Path(path).expanduser().resolve(strict=True)
        if not folder.is_dir():
            raise NoteNotFoundError("that is not a folder")
        overlaps = _holds(folder, data) or _holds(data, folder)
    except (OSError, RuntimeError):
        raise NoteNotFoundError("that folder is not there") from None
    try:
        str(folder).encode()
    except UnicodeEncodeError:
        raise NoteError("that folder's name is not UTF-8, so it can't be recorded") from None
    if overlaps:
        # The data folder holds secrets and private notes.
        raise NoteForbiddenError(
            "a notes folder can't hold or be inside the iamsupercb data folder"
        )
    return folder


def external_location(name: str) -> Location:
    """A registered folder, checked again each time."""
    entry = load_settings().external.get(name)
    if entry is None:
        raise NoteNotFoundError(f"there is no notes location {_EXTERNAL}{name}")
    return Location(
        id=f"{_EXTERNAL}{name}",
        root=_usable_folder(entry.path),
        locks=paths.ephemeral_dir(paths.CORE) / "notes_locks",
        writeable=entry.writeable,
        external=True,
    )


def external_names() -> list[str]:
    """The registered folders' names."""
    return sorted(name for name in load_settings().external if paths.is_name(name))


def find_location(location_id: str) -> Location:
    """The location an id names."""
    if location_id == CORE_ID:
        return core_location()
    if location_id.startswith(_PROFILE):
        name = location_id.removeprefix(_PROFILE)
        if paths.is_name(name):
            return profile_location(name)
    if location_id.startswith(_EXTERNAL):
        return external_location(location_id.removeprefix(_EXTERNAL))
    raise NoteNotFoundError(f"there is no notes location {location_id!r}")


def location_ids() -> list[str]:
    """Every location's id."""
    return [
        CORE_ID,
        *(f"{_PROFILE}{name}" for name in profiles.profile_names()),
        *(f"{_EXTERNAL}{name}" for name in external_names()),
    ]


@contextlib.contextmanager
def changing_settings() -> Iterator[None]:
    """Alone with the document, across processes. Don't take it twice."""
    try:
        with held(paths.ephemeral_dir(paths.CORE) / "notes_locks"):
            yield
    except OSError as error:
        raise StorageError(f"the locations could not be changed: {error.strerror}") from error


def _change(edit) -> None:
    """Read, change and write the document without another process in between."""
    with changing_settings():
        settings = load_settings()
        edit(settings.external)
        config.save_config(DOCUMENT, settings.model_dump(), paths.CORE)


def add_external(name: str, path: str, writeable: bool = False) -> None:
    """Register a folder of notes."""
    if not paths.is_name(name):
        raise NoteError(f"{name!r} is not a valid name: use letters, digits, _ and -")
    folder = _usable_folder(path)

    def edit(external: dict[str, ExternalFolder]) -> None:
        if name.casefold() in (known.casefold() for known in external):
            raise NoteExistsError(f"there is a location named {name} already")
        external[name] = ExternalFolder(path=str(folder), writeable=writeable)

    _change(edit)


def remove_external(name: str) -> None:
    """Forget a folder. It and its notes stay where they are."""

    def edit(external: dict[str, ExternalFolder]) -> None:
        if external.pop(name, None) is None:
            raise NoteNotFoundError(f"there is no notes location {_EXTERNAL}{name}")

    _change(edit)
