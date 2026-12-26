"""C-GET: sending what a request names back on the same association."""

from collections.abc import Iterator
from typing import TYPE_CHECKING

from iamsupercb.dicom import status
from iamsupercb.dicom.contexts import accepted_syntaxes
from iamsupercb.dicom.errors import DicomError, InvalidQueryError
from iamsupercb.dicom.scp.retrieval import (
    find_instances,
    names_what_to_retrieve,
    stream_local_retrievals,
)
from iamsupercb.dicom.sop_classes import model_of
from iamsupercb.log import get_logger

if TYPE_CHECKING:
    from pydicom.dataset import Dataset
    from pynetdicom.events import Event

logger = get_logger(__name__)


def handle_get(event: "Event") -> Iterator[int | tuple[int, "Dataset | None"]]:
    """Send what was asked for: first how many, then each."""
    try:
        archive = event.assoc.scp_session.route.archive
        identifier = event.identifier
        if not names_what_to_retrieve(identifier, model_of(event.context.abstract_syntax)):
            raise InvalidQueryError("it does not name what it wants exactly")
        uids = list(find_instances(archive, identifier))
    except Exception as error:  # noqa: BLE001 - whatever failed may quote the request
        reason = error if isinstance(error, DicomError) else type(error).__name__
        logger.warning("a C-GET was refused: %s", reason)
        invalid = isinstance(error, InvalidQueryError)
        yield 1
        yield status.IDENTIFIER_MISMATCH if invalid else status.UNABLE_TO_PROCESS, None
        return
    yield len(uids)
    yield from stream_local_retrievals(event, archive, uids, lambda: accepted_syntaxes(event.assoc))
