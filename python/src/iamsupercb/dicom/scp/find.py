"""C-FIND: answering a query from the archive."""

from collections.abc import Iterator
from typing import TYPE_CHECKING

from iamsupercb.dicom import status
from iamsupercb.dicom.errors import InvalidQueryError
from iamsupercb.dicom.repo import files
from iamsupercb.dicom.scp.retrieval import level_of
from iamsupercb.dicom.sop_classes import PATIENT, UNIQUE_KEYS, model_of
from iamsupercb.log import get_logger

if TYPE_CHECKING:
    from pydicom.dataset import Dataset
    from pynetdicom.events import Event

logger = get_logger(__name__)


def _response(identifier: "Dataset", header: "Dataset", level: str, keys: list[str]) -> "Dataset":
    """What was asked for, from one instance that matched."""
    from pydicom.dataset import Dataset

    response = Dataset()
    if "SpecificCharacterSet" in header:
        response.SpecificCharacterSet = header.SpecificCharacterSet
    for element in identifier:
        if element.tag in (0x00080005, 0x00080052) or element.tag.element == 0:
            continue
        if element.tag in header:
            response[element.tag] = header[element.tag]
        else:  # asked for, and not there
            response.add_new(element.tag, element.VR, [] if element.VR == "SQ" else None)
    for key in keys:
        if key in header:
            setattr(response, key, header[key].value)
    response.QueryRetrieveLevel = level
    return response


def _answers(event: "Event") -> Iterator["Dataset"]:
    """One answer for each thing at the level asked for."""
    session = event.assoc.scp_session
    model = model_of(event.context.abstract_syntax)
    identifier = event.identifier
    level = level_of(identifier, model)
    levels = list(UNIQUE_KEYS)
    top = 0 if model == PATIENT else 1
    keys = [UNIQUE_KEYS[name] for name in levels[top : levels.index(level) + 1]]
    used = [element.tag for element in identifier] + keys + ["SpecificCharacterSet"]
    seen, unreadable = set(), False
    for header in session.route.archive.find(identifier):
        # What can't be decoded is answered as if it weren't there.
        unreadable = files.drop_unreadable(header, used) or unreadable
        identity = tuple(str(header.get(key, "")) for key in keys)
        if identity not in seen:
            seen.add(identity)
            response = _response(identifier, header, level, keys)
            response.RetrieveAETitle = session.route.ae_title
            yield response
    if unreadable:
        logger.warning("a C-FIND left out values of the archive that can't be read")


def handle_find(event: "Event") -> Iterator[tuple[int, "Dataset | None"]]:
    """Answer a query."""
    try:
        for response in _answers(event):
            if event.is_cancelled:
                yield status.CANCEL, None
                return
            yield status.PENDING, response
    except InvalidQueryError as error:
        logger.warning("a C-FIND was refused: %s", error)
        yield status.IDENTIFIER_MISMATCH, None
    except Exception as error:  # noqa: BLE001 - whatever failed may quote the query
        logger.warning("a C-FIND failed (%s)", type(error).__name__)
        yield status.UNABLE_TO_PROCESS, None
