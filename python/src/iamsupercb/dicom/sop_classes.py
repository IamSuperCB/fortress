"""The query and retrieve SOP classes, and what each query level asks for."""

from iamsupercb.dicom.errors import InvalidQueryError

PATIENT = "patient"
STUDY = "study"
_ROOT = "1.2.840.10008.5.1.4.1.2"
#: The SOP class of each operation in each information model.
QUERY_SOP_CLASSES = {
    PATIENT: {"find": f"{_ROOT}.1.1", "move": f"{_ROOT}.1.2", "get": f"{_ROOT}.1.3"},
    STUDY: {"find": f"{_ROOT}.2.1", "move": f"{_ROOT}.2.2", "get": f"{_ROOT}.2.3"},
}
#: The attributes a query at each level asks to have back.
LEVEL_KEYS = {
    "PATIENT": ("PatientID", "PatientName", "PatientBirthDate", "PatientSex"),
    "STUDY": (
        "PatientID",
        "PatientName",
        "StudyInstanceUID",
        "StudyDate",
        "StudyTime",
        "AccessionNumber",
        "StudyDescription",
    ),
    "SERIES": (
        "StudyInstanceUID",
        "SeriesInstanceUID",
        "SeriesNumber",
        "Modality",
        "SeriesDescription",
    ),
    "IMAGE": (
        "StudyInstanceUID",
        "SeriesInstanceUID",
        "SOPInstanceUID",
        "SOPClassUID",
        "InstanceNumber",
    ),
}


def resolve_query_uid(model: str, operation: str) -> str:
    """The SOP class of `find`, `move` or `get` in the `patient` or `study` model."""
    try:
        return QUERY_SOP_CLASSES[model.lower()][operation.lower()]
    except KeyError:
        raise InvalidQueryError(
            "a query is find, move or get in the patient or study model"
        ) from None


def check_level(level: str, model: str = STUDY) -> str:
    """A query level of an information model, in capitals."""
    found = level.upper()
    if found not in LEVEL_KEYS or (model.lower() == STUDY and found == "PATIENT"):
        raise InvalidQueryError(f"the {model} model has no {found} level")
    return found
