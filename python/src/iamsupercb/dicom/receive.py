"""Keeping an instance that a peer sends, for the listener and for C-GET."""

import shutil
from pathlib import Path
from typing import TYPE_CHECKING

from iamsupercb.dicom import status
from iamsupercb.dicom.errors import DicomError
from iamsupercb.dicom.repo import files
from iamsupercb.log import get_logger

if TYPE_CHECKING:
    from pynetdicom.events import Event

    from iamsupercb.dicom.repo.factory import LazyArchive

logger = get_logger(__name__)


def _free_bytes(folder: Path) -> int:
    """The space left on the disk a folder is or would be on."""
    existing = next(parent for parent in (folder, *folder.parents) if parent.exists())
    return shutil.disk_usage(existing).free


def keep(event: "Event", archive: "LazyArchive", min_free_bytes: int = 0) -> int:
    """Store what a C-STORE carries, in the syntax it arrived in, and answer with a status."""
    from pynetdicom.dsutils import encode_file_meta

    uid = "?"
    try:
        dataset = event.dataset
        dataset.file_meta = meta = event.file_meta
        uid = files.uid_of(dataset, "SOPInstanceUID")
        sop_class = str(event.context.abstract_syntax)
        if str(dataset.get("SOPClassUID", "")) != sop_class:
            raise DicomError("its SOP Class is not the one that was negotiated")
        # The request may name another instance; the file says what it holds.
        meta.MediaStorageSOPClassUID = sop_class
        meta.MediaStorageSOPInstanceUID = uid
        # The data set goes to disk byte for byte as it came.
        data = b"".join(
            (bytes(128), b"DICM", encode_file_meta(meta), event.encoded_dataset(include_meta=False))
        )
        if min_free_bytes and _free_bytes(archive.root) - len(data) < min_free_bytes:
            logger.warning("instance %s was refused: too little free disk space", uid)
            return status.OUT_OF_RESOURCES
        archive.store(dataset, data)
    except DicomError as error:
        logger.warning("instance %s was not stored: %s", uid, error)
        return status.STORE_REJECTED
    except Exception as error:  # noqa: BLE001 - a peer's data can fail in any way, and be quoted
        logger.warning("instance %s was not stored (%s)", uid, type(error).__name__)
        return status.STORE_REJECTED
    return status.SUCCESS
