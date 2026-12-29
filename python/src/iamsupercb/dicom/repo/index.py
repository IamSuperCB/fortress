"""A cache of what an archive holds, in SQLite. The files are the record, never this."""

import contextlib
import os
import sqlite3
import stat
import time
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING

from iamsupercb.dicom.repo import files, matching
from iamsupercb.log import get_logger

if TYPE_CHECKING:
    from pydicom.dataset import Dataset

INDEX_NAME = ".iamsupercb-index.sqlite"
#: The attributes the index can narrow a query by, and can list without opening a file.
COLUMNS = (
    "PatientID",
    "PatientName",
    "StudyInstanceUID",
    "SeriesInstanceUID",
    "SOPInstanceUID",
    "Modality",
    "StudyDate",
    "AccessionNumber",
    "StudyDescription",
    "SeriesDescription",
    "SeriesNumber",
    "InstanceNumber",
)
_VERSION = 3
#: Only shown, so one that can't be read is left empty rather than losing the whole file.
_SHOWN = frozenset(
    {"AccessionNumber", "StudyDescription", "SeriesDescription", "SeriesNumber", "InstanceNumber"}
)
# Anything this young is looked at again: a change in the same instant would not show.
_YOUNG_NS = 2_000_000_000

logger = get_logger(__name__)

#: A file and its indexed attributes, by keyword, or None where the file can't be read.
Entry = tuple[Path, dict[str, str] | None]


def values_of(header: "Dataset") -> dict[str, str]:
    """A header's indexed attributes, each as one string."""
    found = {}
    for column in COLUMNS:
        try:
            text = "\\".join(matching.values(header.get(column))) if column in header else ""
            # A value can decode to half a character, which is not text: that raises here.
            text.encode()
        except Exception:
            if column not in _SHOWN:
                raise
            text = ""
        found[column] = text
    return found


def is_instance(entry: os.DirEntry) -> bool:
    """Whether a folder entry is an instance's file, not a temporary or hidden one."""
    return entry.name.endswith(".dcm") and not entry.name.startswith(".") and entry.is_file()


class ArchiveIndex:
    """The index of the files `depth` folders below `root`."""

    def __init__(self, root: Path, depth: int, clock: Callable[[], int] = time.time_ns) -> None:
        self.root = root
        self.depth = depth
        self.path = root / INDEX_NAME
        self._clock = clock

    def candidates(self, wanted: matching.Conditions) -> list[Path] | None:
        """The files that may match, brought up to date first, or None if every file may."""
        found = self.entries(wanted)
        return None if found is None else [path for path, _ in found]

    def entries(self, wanted: matching.Conditions) -> list[Entry] | None:
        """The same files with what the index holds of each, or None if it can't be used."""
        for attempt in (1, 2):
            try:
                with contextlib.closing(self._connect()) as database:
                    database.execute("BEGIN IMMEDIATE")
                    with database:
                        self._refresh(database)
                        return self._select(database, wanted)
            except sqlite3.OperationalError:  # locked by another process, or not writable
                break
            except sqlite3.DatabaseError:  # corrupt: make it again
                if attempt == 1:
                    with contextlib.suppress(OSError):
                        self.path.unlink()
                    continue
                break
            except (OSError, UnicodeError):  # as from a file name that is not UTF-8
                break
        logger.warning("the archive index can't be used, so every file is read")
        return None

    def _connect(self) -> sqlite3.Connection:
        """Open the index, owner-only, with its tables."""
        # It holds names and IDs, and SQLite would make it readable by others.
        os.close(os.open(self.path, os.O_WRONLY | os.O_CREAT, 0o600))
        database = sqlite3.connect(self.path, timeout=5, isolation_level=None)
        try:
            if database.execute("PRAGMA user_version").fetchone()[0] != _VERSION:
                columns = ", ".join(f"{name} TEXT" for name in COLUMNS)
                database.executescript(f"""
                    BEGIN;
                    DROP TABLE IF EXISTS folders;
                    DROP TABLE IF EXISTS files;
                    CREATE TABLE folders (path TEXT PRIMARY KEY, mtime INTEGER);
                    CREATE TABLE files (
                        folder TEXT, name TEXT, mtime INTEGER, size INTEGER, inode INTEGER,
                        readable INTEGER, {columns}, PRIMARY KEY (folder, name));
                    PRAGMA user_version = {_VERSION};
                    COMMIT;
                """)
        except BaseException:
            database.close()
            raise
        return database

    def _refresh(self, database: sqlite3.Connection) -> None:
        """Make the index say what the folders hold now."""
        now = self._clock()
        folders = dict(database.execute("SELECT path, mtime FROM folders"))
        children: dict[str, list[str]] = {}
        for folder in folders:
            if folder:
                children.setdefault(folder.rpartition("/")[0], []).append(folder)
        known: dict[str, dict[str, tuple[int, int, int]]] = {}
        for folder, name, *seen in database.execute(
            "SELECT folder, name, mtime, size, inode FROM files"
        ):
            known.setdefault(folder, {})[name] = tuple(seen)

        found: set[str] = set()
        waiting = [("", 0)]
        while waiting:
            folder, level = waiting.pop()
            path = self.root / folder
            try:
                modified = path.stat().st_mtime_ns
                old = now - modified >= _YOUNG_NS
                if old and folders.get(folder) == modified:
                    names = list(known.get(folder, ()))
                    below = children.get(folder, [])
                else:
                    names, below = self._list(path, folder, level)
            except (FileNotFoundError, NotADirectoryError):
                continue
            found.add(folder)
            here = known.get(folder, {})
            present = {name for name in names if self._look(database, folder, name, here, now)}
            database.executemany(
                "DELETE FROM files WHERE folder = ? AND name = ?",
                [(folder, name) for name in here.keys() - present],
            )
            database.execute(
                "INSERT OR REPLACE INTO folders VALUES (?, ?)", (folder, modified if old else -1)
            )
            waiting.extend((each, level + 1) for each in below)

        gone = [(folder,) for folder in (folders.keys() | known.keys()) - found]
        database.executemany("DELETE FROM folders WHERE path = ?", gone)
        database.executemany("DELETE FROM files WHERE folder = ?", gone)

    def _list(self, path: Path, folder: str, level: int) -> tuple[list[str], list[str]]:
        """The instance files of a folder, and the folders below it."""
        names, below = [], []
        with os.scandir(path) as entries:
            for entry in entries:
                if level == self.depth:
                    if is_instance(entry):
                        names.append(entry.name)
                elif not entry.name.startswith(".") and entry.is_dir(follow_symlinks=False):
                    below.append(f"{folder}/{entry.name}" if folder else entry.name)
        return names, below

    def _look(
        self,
        database: sqlite3.Connection,
        folder: str,
        name: str,
        here: dict[str, tuple[int, int, int]],
        now: int,
    ) -> bool:
        """Read a file again if it may have changed, and say whether it is still there."""
        path = self.root / folder / name
        try:
            info = path.stat()
        except FileNotFoundError:
            return False
        if not stat.S_ISREG(info.st_mode):
            return False
        old = now - info.st_mtime_ns >= _YOUNG_NS
        if old and here.get(name) == (info.st_mtime_ns, info.st_size, info.st_ino):
            return True
        try:
            row = list(values_of(files.read(path, headers_only=True, tags=COLUMNS)).values())
            readable = 1
        except FileNotFoundError:
            return False
        except Exception:  # noqa: BLE001 - whatever is wrong with it, find will say
            row, readable = [""] * len(COLUMNS), 0
        database.execute(
            f"INSERT OR REPLACE INTO files VALUES ({', '.join('?' * (6 + len(COLUMNS)))})",
            (
                folder,
                name,
                # An unreadable file is tried again next time.
                info.st_mtime_ns if old and readable else -1,
                info.st_size,
                info.st_ino,
                readable,
                *row,
            ),
        )
        return True

    def _select(self, database: sqlite3.Connection, wanted: matching.Conditions) -> list[Entry]:
        """The files whose indexed attributes meet the conditions on them."""
        from pydicom.datadict import tag_for_keyword

        columns = {tag_for_keyword(name): index for index, name in enumerate(COLUMNS)}
        narrowing = [(columns[tag], patterns) for tag, patterns in wanted if tag in columns]
        found = []
        for folder, name, readable, *row in database.execute(
            f"SELECT folder, name, readable, {', '.join(COLUMNS)} FROM files ORDER BY folder, name"
        ):
            # An unreadable file is left in, so that find can warn of it.
            if not readable:
                found.append((self.root / folder / name, None))
            elif all(
                matching.any_match(patterns, row[column].split("\\") if row[column] else [])
                for column, patterns in narrowing
            ):
                found.append((self.root / folder / name, dict(zip(COLUMNS, row, strict=True))))
        return found
