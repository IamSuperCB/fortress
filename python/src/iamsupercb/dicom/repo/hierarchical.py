"""The layout by study and series: `<archive>/<Study>/<Series>/<SOPInstanceUID>.dcm`."""

from pathlib import Path
from typing import TYPE_CHECKING

from iamsupercb.dicom.repo import files
from iamsupercb.dicom.repo.filesystem import FilesystemRepo

if TYPE_CHECKING:
    from pydicom.dataset import Dataset


class HierarchicalRepo(FilesystemRepo):
    """Instances in folders by study and series. There is no patient level, as a PatientID
    is personal data and can change."""

    depth = 2

    def _target(self, dataset: "Dataset", uid: str) -> Path:
        """Where an instance belongs."""
        study = files.uid_of(dataset, "StudyInstanceUID")
        series = files.uid_of(dataset, "SeriesInstanceUID")
        return self.root / study / series / f"{uid}.dcm"

    def _copies(self, uid: str) -> list[Path]:
        """Every file that holds an instance."""
        return sorted(path for path in self.root.glob(f"*/*/{uid}.dcm") if path.is_file())
