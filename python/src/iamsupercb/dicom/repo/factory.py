"""Each profile's archive, with its layout recorded once."""

import json
from collections.abc import Iterable, Iterator
from enum import StrEnum
from pathlib import Path
from typing import TYPE_CHECKING

from iamsupercb import paths, profiles
from iamsupercb.dicom.errors import (
    DicomConflictError,
    DicomError,
    DicomNotFoundError,
    DicomStoreError,
)
from iamsupercb.dicom.repo.filesystem import LOCK_NAME, FilesystemRepo, Held, unwritable
from iamsupercb.dicom.repo.hierarchical import HierarchicalRepo
from iamsupercb.dicom.repo.protocol import DicomRepo
from iamsupercb.dicom.repo.transfer import Transferred, transfer
from iamsupercb.errors import StorageError
from iamsupercb.locks import locked
from iamsupercb.log import get_logger
from iamsupercb.permissions import make_private_dirs, staged

if TYPE_CHECKING:
    from pydicom.dataset import Dataset

#: The file that records an archive's layout.
MARKER_NAME = ".iamsupercb-repo.json"

logger = get_logger(__name__)


class RepoType(StrEnum):
    """How an archive lays out its files."""

    FILESYSTEM = "filesystem"
    HIERARCHICAL = "hierarchical"


DEFAULT_TYPE = RepoType.HIERARCHICAL
_LAYOUTS = {RepoType.FILESYSTEM: FilesystemRepo, RepoType.HIERARCHICAL: HierarchicalRepo}


def archive_dir(scope: paths.Scope = None) -> Path:
    """The folder of a profile's archive, which may not exist yet."""
    return paths.ephemeral_dir(scope) / "dicom" / "archive"


def profile_archive_dir(name: str) -> Path:
    """The folder of an existing profile's archive."""
    return archive_dir(profiles.resolve(name))


def recorded_type(root: Path) -> RepoType | None:
    """The layout an archive says it has."""
    try:
        return RepoType(json.loads((root / MARKER_NAME).read_text(encoding="utf-8"))["type"])
    except FileNotFoundError:
        return None
    except (OSError, ValueError, TypeError, KeyError):
        raise DicomError("the archive's record of its layout can't be read") from None


def _layout_of_contents(root: Path) -> RepoType | None:
    """The layout of an archive that has files but no record, so that none are hidden."""
    for entry in root.iterdir():
        if entry.name.startswith("."):
            continue
        if entry.is_dir():
            return RepoType.HIERARCHICAL
        if entry.name.endswith(".dcm"):
            return RepoType.FILESYSTEM
    return None


def open_repo(
    root: Path, requested: RepoType | None = None, within: Path | None = None
) -> DicomRepo:
    """The archive in a folder, made if missing. Its recorded layout wins over `requested`.
    `within` is a folder it may not make: a profile that was deleted stays deleted."""
    if within is not None and not within.is_dir():
        raise DicomStoreError("the profile of this archive is gone")
    try:
        make_private_dirs(root, within)
        with locked(root / LOCK_NAME):
            found = recorded_type(root)
            if found is None:
                found = _layout_of_contents(root) or requested or DEFAULT_TYPE
                marker = root / MARKER_NAME
                with staged(marker, json.dumps({"type": found.value})) as temp:
                    temp.replace(marker)
    except OSError as error:
        raise DicomStoreError(f"the archive can't be opened: {error.strerror}") from None
    except StorageError as error:
        raise DicomStoreError(unwritable(error)) from None
    if requested is not None and found != requested:
        logger.warning("an archive laid out as %s stays so, though %s was asked", found, requested)
    return _LAYOUTS[found](root, within)


def open_existing_repo(root: Path, within: Path | None = None) -> FilesystemRepo | None:
    """The archive in a folder, or None if there is none. Nothing is written."""
    try:
        if not root.is_dir():
            return None
        found = recorded_type(root) or _layout_of_contents(root) or DEFAULT_TYPE
    except OSError as error:
        raise DicomStoreError(f"the archive can't be opened: {error.strerror}") from None
    return _LAYOUTS[found](root, within)


class LazyArchive:
    """An archive that is made only when something is stored in it."""

    def __init__(
        self, root: Path, requested: RepoType | None = None, within: Path | None = None
    ) -> None:
        self.root = root
        self.requested = requested
        self.within = within

    def _existing(self) -> DicomRepo:
        """The archive, to read from."""
        found = open_existing_repo(self.root, self.within)
        if found is None:
            raise DicomNotFoundError("there is no such instance in the archive")
        return found

    def store(
        self, dataset: "Dataset", data: bytes | None = None, replace: bool = True
    ) -> Path | None:
        """Keep an instance, making the archive if this is its first."""
        return open_repo(self.root, self.requested, self.within).store(dataset, data, replace)

    def look(self, uids: Iterable[str]) -> Held:
        """Where each of these instances is: nowhere, if there is no archive."""
        found = open_existing_repo(self.root)
        return found.look(uids) if found is not None else lambda uid: []

    def retrieve(self, uid: str, held: Held | None = None) -> "Dataset":
        """A whole instance."""
        return self._existing().retrieve(uid, held)

    def find(self, query: "Dataset") -> Iterator["Dataset"]:
        """The headers of the instances a query matches."""
        found = open_existing_repo(self.root)
        if found is not None:
            yield from found.find(query)

    def exists(self, uid: str, held: Held | None = None) -> bool:
        """Whether an instance is kept. With `held`, whether that look saw it."""
        found = open_existing_repo(self.root)
        return found is not None and found.exists(uid, held)

    def version(self, uid: str, held: Held | None = None) -> object:
        """What changes whenever the instance is stored again."""
        return self._existing().version(uid, held)

    def delete(self, uid: str, unchanged_since: object = None, held: Held | None = None) -> bool:
        """Remove an instance, unless it was stored again since its `version` was taken."""
        return self._existing().delete(uid, unchanged_since, held)


def archive_of(scope: paths.Scope = None, requested: RepoType | None = None) -> LazyArchive:
    """A profile's archive. A store makes its folders, but never the profile's."""
    profile = paths.ephemeral_dir(scope).parent
    return LazyArchive(archive_dir(scope), requested, within=profile)


def transfer_between_profiles(
    source: str,
    destination: str,
    query: "Dataset",
    *,
    move: bool = False,
    overwrite: bool = False,
    dry_run: bool = False,
) -> Transferred:
    """Copy or move what a query matches from one profile's archive to another's."""
    origin = profile_archive_dir(source)
    target = profile_archive_dir(destination)
    # A move onto itself would delete every instance it had just "copied".
    if origin.resolve() == target.resolve():
        raise DicomConflictError("the source and destination are the same archive")
    return transfer(
        archive_of(profiles.resolve(source)),
        archive_of(profiles.resolve(destination)),
        query,
        move=move,
        overwrite=overwrite,
        dry_run=dry_run,
    )
