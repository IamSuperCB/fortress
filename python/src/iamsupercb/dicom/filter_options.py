"""The filters the archive commands take, and the query they make."""

from typing import TYPE_CHECKING, Annotated

import typer

from iamsupercb.dicom.errors import InvalidQueryError
from iamsupercb.dicom.netlog import quiet

if TYPE_CHECKING:
    from pydicom.dataset import Dataset


def _filter(flag: str, what: str) -> object:
    """An option that filters on one attribute."""
    return typer.Option(flag, help=f"Only this {what}; * and ? are wildcards.")


PatientID = Annotated[str | None, _filter("--patient-id", "patient ID")]
PatientName = Annotated[str | None, _filter("--patient-name", "patient name")]
StudyUID = Annotated[str | None, _filter("--study-instance-uid", "study")]
SeriesUID = Annotated[str | None, _filter("--series-instance-uid", "series")]
InstanceUID = Annotated[str | None, _filter("--sop-instance-uid", "instance")]
Modality = Annotated[str | None, _filter("--modality", "modality")]
StudyDate = Annotated[str | None, _filter("--study-date", "study date (YYYYMMDD)")]


def query_from(filters: dict[str, str | None]) -> "Dataset":
    """The query of the filters given, by attribute keyword. An empty filter is refused."""
    from pydicom.dataset import Dataset

    quiet()
    query = Dataset()
    for keyword, value in filters.items():
        if value is None:
            continue
        # Nothing to match would match everything: an unset variable in a script must not
        # turn "move this patient" into "move everything".
        if not all(part.strip() for part in value.split("\\")):
            raise InvalidQueryError(f"the {keyword} filter is empty")
        setattr(query, keyword, value)
    return query
