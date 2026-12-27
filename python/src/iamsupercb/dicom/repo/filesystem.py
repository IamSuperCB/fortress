"""The layout with every instance in one folder: `<archive>/<SOPInstanceUID>.dcm`."""

import contextlib
import os
from collections.abc import Iterator
from pathlib import Path
from typing import TYPE_CHECKING

from iamsupercb.dicom.errors import DicomNotFoundError, DicomStoreError
from iamsupercb.dicom.repo import files, matching
from iamsupercb.dicom.repo.index import ArchiveIndex, is_instance
from iamsupercb.errors import StorageError
from iamsupercb.locks import locked
from iamsupercb.log import get_logger
from iamsupercb.permissions import make_private_dirs, staged

if TYPE_CHECKING:
    from pydicom.dataset import Dataset

#: Held while an archive is changed, so that two processes can't each remove the other's copy.
LOCK_NAME = ".lock"

logger = get_logger(__name__)


def unwritable(error: StorageError) -> str:
    """Why a file could not be written, without its name."""
    reason = getattr(error.__cause__, "strerror", None)
    if reason:
        return f"the archive can't be written: {reason}"
    return "the archive can't keep its files private"


@contextlib.contextmanager
def reading() -> Iterator[None]:
    """Report a failure to look into an archive without any path. A missing file passes."""
    try:
        yield
    except FileNotFoundError:
        raise
    except OSError as error:
        raise DicomStoreError(f"the archive can't be read: {error.strerror}") from None


class FilesystemRepo:
    """Instances in one folder, each named by its SOP Instance UID."""

    #: How many folders down the instances are.
    depth = 0

    def __init__(self, root: Path, within: Path | None = None) -> None:
        self.root = root
        #: A folder above the archive that must be there already, as a profile's.
        self.within = within
        self.index = ArchiveIndex(root, self.depth)

    def _target(self, dataset: "Dataset", uid: str) -> Path:
        """Where an instance belongs."""
        return self.root / f"{uid}.dcm"

    def _check_target(self, target: Path) -> None:
        """Refuse to write where the file would not be found again: in this layout, nowhere."""

    def _copies(self, uid: str) -> list[Path]:
        """Every file that holds an instance."""
        path = self.root / f"{uid}.dcm"
        return [path] if path.is_file() else []

    def _every_file(self) -> Iterator[Path]:
        """Every instance's file."""
        waiting = [(self.root, 0)]
        while waiting:
            folder, level = waiting.pop()
            try:
                entries = sorted(os.scandir(folder), key=lambda entry: entry.name)
            except (FileNotFoundError, NotADirectoryError):
                continue
            for entry in entries:
                if level == self.depth:
                    if is_instance(entry):
                        yield Path(entry.path)
                elif not entry.name.startswith(".") and entry.is_dir(follow_symlinks=False):
                    waiting.append((Path(entry.path), level + 1))

    @contextlib.contextmanager
    def _changing(self) -> Iterator[None]:
        """Alone with the archive, reporting a failure without any path."""
        try:
            make_private_dirs(self.root, self.within)
            with locked(self.root / LOCK_NAME):
                yield
        except OSError as error:
            raise DicomStoreError(f"the archive can't be changed: {error.strerror}") from None
        except StorageError as error:
            raise DicomStoreError(unwritable(error)) from None

    def _remove(self, path: Path) -> None:
        """Remove a file, and the folders it leaves empty."""
        path.unlink(missing_ok=True)
        for folder in path.parents[: self.depth]:
            try:
                folder.rmdir()
            except OSError:  # not empty
                break

    def store(self, dataset: "Dataset", data: bytes | None = None) -> None:
        """Keep an instance, replacing one with the same SOP Instance UID. `data` is the file to
        keep when there is one already, so that it isn't encoded again."""
        uid = files.uid_of(dataset, "SOPInstanceUID")
        target = self._target(dataset, uid)
        data = files.encode(dataset) if data is None else data
        with self._changing():
            self._check_target(target)
            old = self._copies(uid)
            make_private_dirs(target.parent, self.within)
            with staged(target, data) as temp:
                temp.replace(target)
            # Sent again under another study or series: the instance moves.
            for path in old:
                if path != target:
                    self._remove(path)

    def _locate(self, uid: str) -> Path:
        """The file of an instance, the newest if a failure ever left two."""
        with reading():
            copies = self._copies(uid) if files.is_uid(uid) else []
            if not copies:
                raise DicomNotFoundError("there is no such instance in the archive")
            return max(copies, key=lambda path: path.stat().st_mtime_ns)

    def retrieve(self, uid: str) -> "Dataset":
        """A whole instance."""
        try:
            return files.read(self._locate(uid))
        except FileNotFoundError:
            raise DicomNotFoundError("there is no such instance in the archive") from None

    def find(self, query: "Dataset") -> Iterator["Dataset"]:
        """The headers, without pixels, of the instances a query matches."""
        wanted = matching.conditions(query)
        unreadable = 0
        with reading():
            candidates = self.index.candidates(wanted) if self.root.is_dir() else []
            # Each candidate is read, so the answer is what reading every file would give.
            for path in self._every_file() if candidates is None else candidates:
                try:
                    header = files.read(path, headers_only=True)
                    matched = matching.matches(header, wanted)
                except FileNotFoundError:
                    continue
                except Exception:  # noqa: BLE001 - a broken file or element can fail in any way
                    unreadable += 1
                    continue
                if matched:
                    yield header
        if unreadable:
            logger.warning("%d file(s) in the archive can't be read", unreadable)

    def exists(self, uid: str) -> bool:
        """Whether an instance is kept."""
        with reading():
            return files.is_uid(uid) and bool(self._copies(uid))

    def _version_of(self, copies: list[Path]) -> object:
        """What tells these files from any stored after them."""
        found = [(path, path.stat()) for path in sorted(copies)]
        return tuple((path, info.st_ino, info.st_size, info.st_mtime_ns) for path, info in found)

    def version(self, uid: str) -> object:
        """What changes whenever the instance is stored again."""
        with reading():
            try:
                return self._version_of(self._copies(uid) if files.is_uid(uid) else [])
            except FileNotFoundError:
                return ()

    def delete(self, uid: str, unchanged_since: object = None) -> bool:
        """Remove an instance, unless it was stored again since its `version` was taken."""
        missing = DicomNotFoundError("there is no such instance in the archive")
        # Looked for only once, under the lock: in the layout by study that takes a while.
        with reading():
            if not (files.is_uid(uid) and self.root.is_dir()):
                raise missing
        with self._changing():
            with reading():
                copies = self._copies(uid)
            if not copies:
                raise missing
            if unchanged_since is not None and self._version_of(copies) != unchanged_since:
                return False
            for path in copies:
                self._remove(path)
        return True
