"""C-GET: fetching from another system into the profile's archive."""

from copy import deepcopy
from typing import TYPE_CHECKING, Any

from iamsupercb.dicom import receive
from iamsupercb.dicom.contexts import query_context
from iamsupercb.dicom.errors import InvalidValueError
from iamsupercb.dicom.scu.association import (
    Outcome,
    Remote,
    declare_characters,
    open_association,
    tally_suboperations,
)
from iamsupercb.dicom.scu.settings import ScuSettings
from iamsupercb.dicom.sop_classes import check_level, resolve_query_uid
from iamsupercb.dicom.transfer_syntaxes import resolve_transfer_syntaxes, without_deflated

if TYPE_CHECKING:
    from pydicom.dataset import Dataset

    from iamsupercb.dicom.repo.factory import LazyArchive


def _storage_contexts(syntaxes: list[str]) -> tuple[list[Any], list[Any]]:
    """The contexts to be sent instances on, and the roles that make this side the receiver."""
    from pynetdicom import StoragePresentationContexts, build_role
    from pynetdicom.presentation import build_context

    contexts, roles = [], []
    for storage in StoragePresentationContexts:
        contexts.append(build_context(storage.abstract_syntax, syntaxes))
        roles.append(build_role(storage.abstract_syntax, scp_role=True))
    return contexts, roles


def c_get(
    settings: ScuSettings,
    remote: Remote,
    query: "Dataset",
    model: str,
    level: str,
    archive: "LazyArchive",
    calling: str | None = None,
) -> Outcome:
    """Fetch what a query names, and keep it in an archive."""
    from pynetdicom import evt

    sop_class = resolve_query_uid(model, "get")
    identifier = deepcopy(query)
    identifier.QueryRetrieveLevel = check_level(level, model)
    declare_characters(identifier)
    syntaxes = without_deflated(resolve_transfer_syntaxes(settings.transfer_syntaxes))
    if not syntaxes:
        raise InvalidValueError(
            "nothing is fetched in a Deflated syntax, which is inflated without a limit: list "
            "another in transfer_syntaxes"
        )
    contexts, roles = _storage_contexts(syntaxes)
    with open_association(
        settings,
        remote,
        [query_context(sop_class), *contexts],
        calling,
        ext_neg=roles,
        evt_handlers=[(evt.EVT_C_STORE, lambda event: receive.keep(event, archive))],
    ) as association:
        return tally_suboperations(association.send_c_get(identifier, sop_class))
