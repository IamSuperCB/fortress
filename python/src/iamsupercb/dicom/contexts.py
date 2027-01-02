"""The presentation contexts to ask a peer for, and those it accepted."""

from collections.abc import Collection, Iterable
from typing import TYPE_CHECKING

from iamsupercb.dicom.transcode import LITTLE_ENDIAN, LOSSLESS_COMPRESSED, can_encode
from iamsupercb.dicom.transfer_syntaxes import MAX_REQUESTED_CONTEXTS, without_deflated
from iamsupercb.log import get_logger

if TYPE_CHECKING:
    from pynetdicom.association import Association
    from pynetdicom.presentation import PresentationContext

logger = get_logger(__name__)


def query_context(sop_class: str) -> "PresentationContext":
    """What to ask for to echo or to query: the usual syntaxes, less the deflated one, as the
    answers come in whichever the other side picks."""
    from pynetdicom import DEFAULT_TRANSFER_SYNTAXES
    from pynetdicom.presentation import build_context

    return build_context(sop_class, without_deflated(DEFAULT_TRANSFER_SYNTAXES))


def store_contexts(
    pairs: Iterable[tuple[str, str]], allowed: Collection[str]
) -> list["PresentationContext"]:
    """What to ask for to send files, given each one's SOP class and transfer syntax: one
    context to convert into for each SOP class, and one for each syntax a file is in."""
    from pynetdicom.presentation import build_context

    found = dict.fromkeys((str(sop_class), str(syntax)) for sop_class, syntax in pairs)
    convertible = [
        syntax
        for syntax in (*LITTLE_ENDIAN, *LOSSLESS_COMPRESSED)
        if syntax in allowed and can_encode(syntax)
    ]
    wanted = []
    if convertible:
        classes = dict.fromkeys(sop_class for sop_class, _ in found)
        wanted += [(sop_class, convertible) for sop_class in classes]
    wanted += [(sop_class, [syntax]) for sop_class, syntax in found if syntax in allowed]
    if len(wanted) > MAX_REQUESTED_CONTEXTS:
        logger.warning(
            "only %d of %d presentation contexts can be asked for",
            MAX_REQUESTED_CONTEXTS,
            len(wanted),
        )
    return [
        build_context(sop_class, syntaxes)
        for sop_class, syntaxes in wanted[:MAX_REQUESTED_CONTEXTS]
    ]


def accepted_syntaxes(association: "Association") -> dict[str, set[str]]:
    """The syntaxes a peer accepted for each SOP class."""
    accepted: dict[str, set[str]] = {}
    for context in association.accepted_contexts:
        accepted.setdefault(str(context.abstract_syntax), set()).add(
            str(context.transfer_syntax[0])
        )
    return accepted
