"""C-MOVE: sending what a request names to a destination listed on the AE title."""

from collections.abc import Iterator
from typing import TYPE_CHECKING, Any

from iamsupercb.dicom.contexts import accepted_syntaxes, store_contexts
from iamsupercb.dicom.errors import DicomError, InvalidQueryError
from iamsupercb.dicom.scp.retrieval import (
    find_instances,
    names_what_to_retrieve,
    stream_local_retrievals,
)
from iamsupercb.dicom.sop_classes import model_of
from iamsupercb.dicom.tls import build_client_context
from iamsupercb.dicom.transfer_syntaxes import resolve_transfer_syntaxes
from iamsupercb.log import get_logger

if TYPE_CHECKING:
    from pynetdicom.events import Event

logger = get_logger(__name__)


def _association(
    event: "Event", instances: dict[str, tuple[str, str]], stored: list[Any]
) -> tuple[str, int, dict[str, Any]]:
    """How to reach the destination a request names, as the AE title that was called.
    `stored` receives the association once it is accepted."""
    from pynetdicom import evt
    from pynetdicom.presentation import build_context
    from pynetdicom.sop_class import Verification

    route = event.assoc.scp_session.route
    name = str(event.move_destination).strip()
    destination = next(d for d in route.entry.move_destinations if d.ae_title == name)
    pairs = [(sop_class, syntax) for sop_class, syntax in instances.values()]
    contexts = store_contexts(pairs, resolve_transfer_syntaxes(destination.transfer_syntaxes))
    options: dict[str, Any] = {
        # An association must ask for something, even if nothing can then be sent.
        "contexts": contexts or [build_context(Verification)],
        "calling_ae_title": route.ae_title,
        "evt_handlers": [(evt.EVT_ACCEPTED, lambda accepted: stored.append(accepted.assoc))],
    }
    if destination.tls:  # and never without it
        settings = route.settings
        context = build_client_context(
            settings.tls_cafile, settings.tls_certfile, settings.tls_keyfile
        )
        options["tls_args"] = (context, destination.host)
    return destination.host, destination.port, options


def _refuse(reason: object) -> DicomError:
    """Log why a C-MOVE can't be done, and make the error to raise. Raising before anything is
    yielded is answered `0xC514`, unable to process, and nothing is dialled."""
    logger.warning("a C-MOVE was refused: %s", reason)
    return DicomError("the request can't be processed")


def handle_move(event: "Event") -> Iterator[Any]:
    """Send what was asked for elsewhere: first where, then how many, then each."""
    try:
        route = event.assoc.scp_session.route
        name = str(event.move_destination).strip()
        if name not in {d.ae_title for d in route.entry.move_destinations}:
            logger.warning("a C-MOVE to %r was refused: it is not a listed destination", name)
            yield None, None  # the library answers 0xA801, move destination unknown
            return
        identifier = event.identifier
        if not names_what_to_retrieve(identifier, model_of(event.context.abstract_syntax)):
            raise InvalidQueryError("it does not name what it wants exactly")
        instances = find_instances(route.archive, identifier)
        stored: list[Any] = []
        host, port, options = _association(event, instances, stored)
    except DicomError as error:
        raise _refuse(error) from None
    except Exception as error:  # noqa: BLE001 - whatever failed may quote the request
        raise _refuse(type(error).__name__) from None
    yield host, port, options
    yield len(instances)
    yield from stream_local_retrievals(
        event,
        route.archive,
        list(instances),
        lambda: accepted_syntaxes(stored[0]) if stored else {},
    )
