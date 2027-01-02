"""Reading and writing the files of an archive, and the UIDs that name them."""

import re
from collections.abc import Iterable
from contextlib import suppress
from io import BytesIO
from pathlib import Path
from typing import TYPE_CHECKING, Any, BinaryIO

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


def _pass_on_signedness(dataset: "Dataset") -> None:
    """Have the items of every sequence know that the pixels are signed, which decides how values
    such as a lookup table's first one are read from implicit VR. pydicom (3.0.2) does not tell the
    items of a sequence written without a length, nor those of any sequence further down."""
    from pydicom.datadict import dictionary_has_tag, dictionary_VR

    for tag in list(dataset.keys()):
        with suppress(Exception):  # a broken sequence is left to fail where it is used
            vr = dataset.get_item(tag).VR
            if vr is None and dictionary_has_tag(tag):  # implicit VR, not yet decoded
                vr = dictionary_VR(tag)
            if vr == "SQ":
                element = dataset[tag]
                dataset[tag] = element  # assigning it is what passes this on
                for item in element.value:
                    _pass_on_signedness(item)


def _signed_without_vrs(dataset: "Dataset") -> bool:
    """Whether the instance was read from implicit VR and says its pixels are signed."""
    try:
        return bool(dataset.original_encoding[0]) and dataset.get("PixelRepresentation") == 1
    except Exception:  # noqa: BLE001 - a broken element can fail in any way
        return False


def read(
    path: Path | BinaryIO, *, headers_only: bool = False, tags: tuple[str, ...] | None = None
) -> "Dataset":
    """The instance in a file, which may be open already. An open one read for its headers only
    is left where the pixels begin."""
    from pydicom import dcmread

    quiet()
    try:
        dataset = dcmread(
            path, stop_before_pixels=headers_only, specific_tags=list(tags) if tags else None
        )
    except FileNotFoundError:
        raise
    except Exception:  # noqa: BLE001 - a broken file can fail in any way, and may quote values
        raise DicomError("a file can't be read as DICOM") from None
    if _signed_without_vrs(dataset):
        _pass_on_signedness(dataset)
    return dataset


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
