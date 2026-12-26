"""What C-GET and C-MOVE share: deciding what was asked for, and sending it."""

from collections.abc import Callable, Iterator, Mapping
from typing import TYPE_CHECKING

from iamsupercb.dicom import status
from iamsupercb.dicom.errors import DicomError, InvalidQueryError
from iamsupercb.dicom.repo import files, matching
from iamsupercb.dicom.sop_classes import UNIQUE_KEYS, check_level
from iamsupercb.dicom.transcode import choose_syntax, transcode
from iamsupercb.log import get_logger

if TYPE_CHECKING:
    from pydicom.dataset import Dataset
    from pynetdicom.events import Event

    from iamsupercb.dicom.repo.factory import LazyArchive

logger = get_logger(__name__)


def level_of(identifier: "Dataset", model: str) -> str:
    """The query level a request names."""
    return check_level(str(identifier.get("QueryRetrieveLevel") or ""), model)


def names_what_to_retrieve(identifier: "Dataset", model: str) -> bool:
    """Whether a request names something exactly. A wildcard or nothing would be everything."""
    try:
        key = UNIQUE_KEYS[level_of(identifier, model)]
    except InvalidQueryError:
        return False
    applied = dict(matching.conditions(identifier))
    # The matching must really narrow by the key: a caller can declare it a sequence, or send
    # only separators, and then nothing would be matched on and everything would.
    if key not in identifier or int(identifier[key].tag) not in applied:
        return False
    for tag in applied:
        if any(set("*?") & set(value) for value in matching.values(identifier[tag].value)):
            return False
    return all(matching.values(identifier[key].value))


def find_instances(archive: "LazyArchive", identifier: "Dataset") -> dict[str, tuple[str, str]]:
    """For each instance a request matches, its SOP class and transfer syntax."""
    found = {}
    for header in archive.find(identifier):
        uid = str(header.get("SOPInstanceUID", ""))
        if files.is_uid(uid):
            meta = getattr(header, "file_meta", None) or {}
            found[uid] = (
                str(header.get("SOPClassUID", "")),
                str(meta.get("TransferSyntaxUID", "")),
            )
    return found


def convert_for_peer(dataset: "Dataset", accepted: Mapping[str, set[str]]) -> None:
    """Put an instance into a syntax the peer accepted for its SOP class."""
    syntaxes = accepted.get(str(dataset.get("SOPClassUID", "")))
    if not syntaxes:
        raise DicomError("the peer accepts no instance of this kind")
    meta = getattr(dataset, "file_meta", None) or {}
    target = choose_syntax(str(meta.get("TransferSyntaxUID", "")), syntaxes)
    if target is None:
        raise DicomError("the peer accepts no syntax it can be sent in")
    transcode(dataset, target)


def stream_local_retrievals(
    event: "Event",
    archive: "LazyArchive",
    uids: list[str],
    accepted: Callable[[], Mapping[str, set[str]]],
) -> Iterator[tuple[int, "Dataset | None"]]:
    """Each instance, converted for the peer. One that can't be sent is counted as failed."""
    from pydicom.dataset import Dataset

    for uid in uids:
        if event.is_cancelled:
            yield status.CANCEL, None
            return
        try:
            dataset = archive.retrieve(uid)
            convert_for_peer(dataset, accepted())
        except Exception as error:  # noqa: BLE001 - a file fails in many ways, and may be quoted
            reason = error if isinstance(error, DicomError) else type(error).__name__
            logger.warning("instance %s can't be sent: %s", uid, reason)
            # Without a SOP class the library can't send it, and counts it as failed.
            dataset = Dataset()
            dataset.SOPInstanceUID = uid
        yield status.PENDING, dataset
