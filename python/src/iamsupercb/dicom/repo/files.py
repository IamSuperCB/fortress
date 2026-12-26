"""Reading and writing the files of an archive, and the UIDs that name them."""

import re
from collections.abc import Iterable
from io import BytesIO
from pathlib import Path
from typing import TYPE_CHECKING, Any

from iamsupercb.dicom.errors import DicomError, DicomStoreError
from iamsupercb.dicom.netlog import quiet

if TYPE_CHECKING:
    from pydicom.dataset import Dataset

MAX_UID_CHARS = 64
# Digits separated by single dots: `..` must never reach a path.
_UID = re.compile(r"[0-9]+(?:\.[0-9]+)*")


def is_uid(value: object) -> bool:
    """Whether a value may name a file or folder of an archive."""
    return (
        isinstance(value, str) and len(value) <= MAX_UID_CHARS and _UID.fullmatch(value) is not None
    )


def uid_of(dataset: "Dataset", keyword: str) -> str:
    """An instance's UID, if it is one an archive accepts."""
    try:
        value = dataset.get(keyword)
    except Exception:  # noqa: BLE001 - a peer's element can be broken in any way
        value = None
    if not is_uid(value):
        raise DicomStoreError(f"the instance has no usable {keyword}")
    return str(value)


def drop_unreadable(dataset: "Dataset", tags: Iterable[Any] | None = None) -> bool:
    """Remove the elements that can't be decoded, at any depth, so that the rest can be used, and
    say whether there were any. `tags`, or keywords, limit which are tried."""
    found = False
    for tag in list(dataset.keys()) if tags is None else tags:
        if tag not in dataset:
            continue
        try:
            element = dataset[tag]
        except Exception:  # noqa: BLE001 - decoded on first use, where one can fail in any way
            del dataset[tag]
            found = True
            continue
        if element.VR == "SQ":
            for item in element.value:
                found = drop_unreadable(item) or found
    return found


def read(
    path: Path, *, headers_only: bool = False, tags: tuple[str, ...] | None = None
) -> "Dataset":
    """The instance in a file."""
    from pydicom import dcmread

    quiet()
    try:
        return dcmread(
            path, stop_before_pixels=headers_only, specific_tags=list(tags) if tags else None
        )
    except FileNotFoundError:
        raise
    except Exception:  # noqa: BLE001 - a broken file can fail in any way, and may quote values
        raise DicomError("a file can't be read as DICOM") from None


def encode(dataset: "Dataset") -> bytes:
    """An instance as the bytes of a DICOM file, in its own transfer syntax."""
    from pydicom import dcmwrite
    from pydicom.dataset import FileMetaDataset
    from pydicom.uid import ExplicitVRBigEndian, ExplicitVRLittleEndian, ImplicitVRLittleEndian

    quiet()
    sop_class = uid_of(dataset, "SOPClassUID")
    sop_instance = uid_of(dataset, "SOPInstanceUID")
    meta = getattr(dataset, "file_meta", None)
    if meta is None:
        meta = dataset.file_meta = FileMetaDataset()
    if "TransferSyntaxUID" not in meta:
        implicit, little = dataset.original_encoding
        if implicit:
            meta.TransferSyntaxUID = ImplicitVRLittleEndian
        elif little is False:
            meta.TransferSyntaxUID = ExplicitVRBigEndian
        else:
            meta.TransferSyntaxUID = ExplicitVRLittleEndian
    meta.MediaStorageSOPClassUID = sop_class
    meta.MediaStorageSOPInstanceUID = sop_instance
    buffer = BytesIO()
    try:
        dcmwrite(buffer, dataset, enforce_file_format=True)
    except Exception:  # noqa: BLE001 - the message may quote values
        raise DicomStoreError("the instance can't be encoded") from None
    return buffer.getvalue()
