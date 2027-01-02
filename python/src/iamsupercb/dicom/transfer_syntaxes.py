"""The transfer syntaxes an instance can be stored and sent in."""

from collections.abc import Iterable
from typing import TYPE_CHECKING

from iamsupercb.dicom.errors import InvalidValueError

if TYPE_CHECKING:
    from pydicom.uid import UID

#: The most presentation contexts one association can ask for.
MAX_REQUESTED_CONTEXTS = 128


def all_transfer_syntaxes() -> list["UID"]:
    """Every transfer syntax the network library knows."""
    from pydicom.uid import UID
    from pynetdicom import ALL_TRANSFER_SYNTAXES

    return [UID(uid) for uid in ALL_TRANSFER_SYNTAXES]


def parse_transfer_syntax(value: str) -> "UID":
    """A transfer syntax from its UID, name or keyword."""
    wanted = value.strip().casefold()
    for uid in all_transfer_syntaxes():
        if wanted in (uid.casefold(), uid.name.casefold(), uid.keyword.casefold()):
            return uid
    raise InvalidValueError(f"{value!r} is not a transfer syntax: see `dicom syntaxes`")


def normalize_transfer_syntaxes(values: Iterable[str]) -> list[str]:
    """The UIDs of the syntaxes named, in order and once each."""
    return list(dict.fromkeys(str(parse_transfer_syntax(value)) for value in values))


def check_transfer_syntaxes(values: Iterable[str]) -> list[str]:
    """`normalize_transfer_syntaxes` for a field of a model. A refusal doesn't quote what was
    sent, as the web answers with it."""
    try:
        return normalize_transfer_syntaxes(values)
    except InvalidValueError:
        raise InvalidValueError("not a transfer syntax: see `dicom syntaxes`") from None


def without_deflated(uids: Iterable[str]) -> list[str]:
    """The syntaxes that are not deflated. The network library inflates what comes in a deflated
    one without a limit, so that a little sent can be gigabytes here."""
    from pydicom.uid import UID

    return [uid for uid in uids if not UID(uid).is_deflated]


def resolve_transfer_syntaxes(values: Iterable[str]) -> list[str]:
    """The UIDs of the syntaxes named, or of every one if none is."""
    return normalize_transfer_syntaxes(values) or [str(uid) for uid in all_transfer_syntaxes()]
