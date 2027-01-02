"""Copying and moving instances from one archive to another."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

from iamsupercb.dicom.errors import DicomError
from iamsupercb.dicom.repo import files
from iamsupercb.dicom.repo.protocol import DicomRepo
from iamsupercb.log import get_logger

if TYPE_CHECKING:
    from pydicom.dataset import Dataset

logger = get_logger(__name__)


@dataclass
class Transferred:
    """What a copy or a move did."""

    copied: int = 0
    skipped: int = 0
    failed: int = 0
    removed: int = 0

    def __str__(self) -> str:
        return (
            f"copied={self.copied} skipped={self.skipped} "
            f"failed={self.failed} removed={self.removed}"
        )


def transfer(
    source: DicomRepo,
    destination: DicomRepo,
    query: "Dataset",
    *,
    move: bool = False,
    overwrite: bool = False,
    dry_run: bool = False,
) -> Transferred:
    """Copy what a query matches. A move removes only what the destination has just stored, and
    keeps what was stored again in the source in the meantime."""
    done = Transferred()
    # All found first: the source changes during a move. A dict keeps order and drops repeats.
    found = dict.fromkeys(str(header.get("SOPInstanceUID", "")) for header in source.find(query))
    # Each archive is looked through once for all of them, not for every question about each.
    usable = [uid for uid in found if files.is_uid(uid)]
    in_source, in_destination = source.look(usable), destination.look(usable)
    for uid in found:
        if not files.is_uid(uid):
            done.failed += 1
            logger.warning("an instance without a usable SOP Instance UID was left where it is")
            continue
        try:
            if not overwrite and destination.exists(uid, in_destination):
                done.skipped += 1
                continue
            if dry_run:
                done.copied += 1
                done.removed += move
                continue
            # Taken before the read, so that whatever arrives from here on stays.
            seen = source.version(uid, in_source) if move else None
            stored = destination.store(source.retrieve(uid, in_source), replace=overwrite)
            if stored is None:  # it arrived after the destination was looked through
                done.skipped += 1
                continue
            if not (stored.is_file() or destination.exists(uid)):
                raise DicomError("the destination does not report it present")
            done.copied += 1
            if not move:
                continue
            if source.delete(uid, unchanged_since=seen, held=in_source):
                done.removed += 1
            else:
                done.failed += 1
                logger.warning(
                    "instance %s was stored again while it moved, so the source keeps it", uid
                )
        except DicomError as error:
            done.failed += 1
            logger.warning("instance %s was not moved or copied: %s", uid, error)
    return done
