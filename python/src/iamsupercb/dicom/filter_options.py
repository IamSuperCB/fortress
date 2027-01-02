"""The filters the archive commands take, and the query they make."""

from collections.abc import Mapping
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

#: The attribute each filter option is about, by the name a command takes it under.
_KEYWORDS = {
    "patient_id": "PatientID",
    "patient_name": "PatientName",
    "study_instance_uid": "StudyInstanceUID",
    "series_instance_uid": "SeriesInstanceUID",
    "sop_instance_uid": "SOPInstanceUID",
    "modality": "Modality",
    "study_date": "StudyDate",
}


def command_filters(parameters: Mapping[str, object]) -> dict[str, str | None]:
    """A command's filters by attribute keyword, as `query_from` takes them, out of all of its
    parameters (`locals()`)."""
    return {keyword: parameters[name] for name, keyword in _KEYWORDS.items()}


#: The kinds of value that go in plain ASCII, whatever character set a query declares.
_ASCII_ONLY = frozenset({"CS", "DA", "UI"})


def query_from(filters: dict[str, str | None]) -> "Dataset":
    """The query of the filters given, by attribute keyword. An empty filter is refused, as is
    one that can't be sent."""
    from pydicom.dataset import Dataset

    from iamsupercb.dicom.repo import matching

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
        element = query[keyword]
        # A patient name of `=` is an empty name, which is no condition at all.
        if not any(matching.values(element.value)):
            raise InvalidQueryError(f"the {keyword} filter is empty")
        if element.VR in _ASCII_ONLY and not value.isascii():
            raise InvalidQueryError(f"the {keyword} filter holds a character that is not ASCII")
    return query
