"""C-FIND: asking another system what it holds."""

from copy import deepcopy
from typing import TYPE_CHECKING

from iamsupercb.dicom import status
from iamsupercb.dicom.repo import files
from iamsupercb.dicom.scu.association import Remote, declare_characters, open_association
from iamsupercb.dicom.scu.settings import ScuSettings
from iamsupercb.dicom.sop_classes import LEVEL_KEYS, check_level, resolve_query_uid

if TYPE_CHECKING:
    from pydicom.dataset import Dataset


def c_find(
    settings: ScuSettings,
    remote: Remote,
    query: "Dataset",
    model: str,
    level: str,
    calling: str | None = None,
) -> tuple[int | None, list["Dataset"], bool]:
    """The final status, what matches a query at a level, and whether any of what the remote
    sent couldn't be read and was left out."""
    from pynetdicom.presentation import build_context

    sop_class = resolve_query_uid(model, "find")
    level = check_level(level, model)
    identifier = deepcopy(query)
    # Asked for empty, so that they come back.
    for keyword in LEVEL_KEYS[level]:
        if keyword not in identifier:
            setattr(identifier, keyword, "")
    identifier.QueryRetrieveLevel = level
    declare_characters(identifier)
    found, code, unreadable = [], None, False
    with open_association(settings, remote, [build_context(sop_class)], calling) as association:
        for response, match in association.send_c_find(identifier, sop_class):
            code = status.status_code(response)
            if code not in (status.PENDING, status.PENDING_WARNING):
                continue
            if match is None:  # the library could not decode it
                unreadable = True
                continue
            unreadable = files.drop_unreadable(match) or unreadable
            found.append(match)
    return code, found, unreadable
