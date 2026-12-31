"""C-MOVE: asking another system to send what it holds to a third."""

from copy import deepcopy
from typing import TYPE_CHECKING

from iamsupercb.dicom.remote import validate_ae_title
from iamsupercb.dicom.scu.association import (
    Outcome,
    Remote,
    declare_characters,
    open_association,
    tally_suboperations,
)
from iamsupercb.dicom.scu.settings import ScuSettings
from iamsupercb.dicom.sop_classes import check_level, resolve_query_uid

if TYPE_CHECKING:
    from pydicom.dataset import Dataset


def c_move(
    settings: ScuSettings,
    remote: Remote,
    query: "Dataset",
    model: str,
    level: str,
    destination: str,
    calling: str | None = None,
) -> Outcome:
    """Have a remote send what a query names to a destination it knows."""
    from pynetdicom.presentation import build_context

    sop_class = resolve_query_uid(model, "move")
    identifier = deepcopy(query)
    identifier.QueryRetrieveLevel = check_level(level, model)
    declare_characters(identifier)
    destination = validate_ae_title(destination)
    with open_association(settings, remote, [build_context(sop_class)], calling) as association:
        return tally_suboperations(association.send_c_move(identifier, destination, sop_class))
