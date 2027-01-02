"""The layout by study and series: `<archive>/<Study>/<Series>/<SOPInstanceUID>.dcm`."""

import os
import stat
from collections import defaultdict
from collections.abc import Iterable, Iterator
from pathlib import Path
from typing import TYPE_CHECKING

from iamsupercb.dicom.errors import DicomStoreError
from iamsupercb.dicom.repo import files
from iamsupercb.dicom.repo.filesystem import FilesystemRepo, Held

if TYPE_CHECKING:
    from pydicom.dataset import Dataset


def _behind_a_link(path: Path) -> bool:
    """Whether a file's study or series folder is a link. Queries don't enter one, and what it
    leads to is not the archive's to change."""
    return path.parent.is_symlink() or path.parent.parent.is_symlink()


def _folders(path: Path | str) -> Iterator[str]:
    """The folders in one that may be a study's or a series': neither hidden nor links. A folder
    that can't be read holds none."""
    try:
        with os.scandir(path) as entries:
            for entry in entries:
                if not entry.name.startswith(".") and entry.is_dir(follow_symlinks=False):
                    yield entry.path
    except OSError:
        return


def _holds(series: str, name: str) -> bool:
    """Whether a series folder has a file of this name. A folder that can't be listed holds
    none. One that can be listed and not entered holds what it lists, out of reach: that is an
    error, rather than a reason to keep a second copy."""
    try:
        return stat.S_ISREG(os.stat(f"{series}/{name}").st_mode)
    except (FileNotFoundError, NotADirectoryError):
        return False
    except PermissionError:
        try:
            listed = name in os.listdir(series)
        except OSError:
            return False
        if listed:
            raise
        return False


class HierarchicalRepo(FilesystemRepo):
    """Instances in folders by study and series. There is no patient level, as a PatientID
    is personal data and can change."""

    depth = 2

    def _target(self, dataset: "Dataset", uid: str) -> Path:
        """Where an instance belongs."""
        study = files.uid_of(dataset, "StudyInstanceUID")
        series = files.uid_of(dataset, "SeriesInstanceUID")
        return self.root / study / series / f"{uid}.dcm"

    def _check_target(self, target: Path) -> None:
        """Refuse to write where the file would not be found again."""
        if _behind_a_link(target):
            raise DicomStoreError(
                "the folder of that study or series is a link, which the archive doesn't write to"
            )

    def _copies(self, uid: str) -> list[Path]:
        """Every file that holds an instance. Each series folder is asked, and there can be
        thousands, so this works on names: a `Path` for each cost more than the asking."""
        name = f"{uid}.dcm"
        return sorted(
            Path(series, name)
            for study in _folders(self.root)
            for series in _folders(study)
            if _holds(series, name)
        )

    def look(self, uids: Iterable[str]) -> Held:
        """What `_copies` would say of each of these instances. Each series folder is listed
        once for all of them, and asked again only about what was listed in it."""
        names = {f"{uid}.dcm" for uid in uids if files.is_uid(uid)}
        places: defaultdict[str, list[str]] = defaultdict(list)
        for study in _folders(self.root):
            for series in _folders(study):
                try:
                    listed = names.intersection(os.listdir(series))
                except OSError:  # each is asked about, as when there is only one
                    listed = names
                for name in listed:
                    places[name].append(series)

        def held(uid: str) -> list[Path]:
            name = f"{uid}.dcm"
            return sorted(
                Path(series, name) for series in places.get(name, ()) if _holds(series, name)
            )

        return held
