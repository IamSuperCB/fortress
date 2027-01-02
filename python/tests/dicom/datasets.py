"""Synthetic instances. No real patient data is ever used."""

import struct
from collections.abc import Sequence
from pathlib import Path

import pytest
from pydicom.dataset import Dataset, FileMetaDataset
from pydicom.sequence import Sequence as Items
from pydicom.uid import ExplicitVRLittleEndian

SECONDARY_CAPTURE = "1.2.840.10008.5.1.4.1.1.7"


def instance(
    sop: str = "1.2.3.1.1",
    study: str = "1.2.3",
    series: str = "1.2.3.1",
    *,
    syntax: str = ExplicitVRLittleEndian,
    rows: int = 4,
    columns: int = 5,
    bits: int = 16,
    samples: int = 1,
    frames: int = 1,
    **attributes: object,
) -> Dataset:
    """An image instance with a small ramp for pixels."""
    dataset = Dataset()
    dataset.file_meta = FileMetaDataset()
    dataset.file_meta.TransferSyntaxUID = syntax
    dataset.SOPClassUID = SECONDARY_CAPTURE
    dataset.SOPInstanceUID = sop
    dataset.StudyInstanceUID = study
    dataset.SeriesInstanceUID = series
    dataset.PatientID = "TEST-1"
    dataset.PatientName = "Test^Patient"
    dataset.Modality = "OT"
    dataset.StudyDate = "20260101"
    dataset.Rows, dataset.Columns = rows, columns
    dataset.SamplesPerPixel = samples
    dataset.PhotometricInterpretation = "RGB" if samples == 3 else "MONOCHROME2"
    if samples == 3:
        dataset.PlanarConfiguration = 0
    dataset.BitsAllocated = dataset.BitsStored = bits
    dataset.HighBit = bits - 1
    dataset.PixelRepresentation = 0
    if frames > 1:
        dataset.NumberOfFrames = frames
    size = rows * columns * samples * frames * bits // 8
    dataset.PixelData = bytes(number % 251 for number in range(size))
    dataset["PixelData"].VR = "OW" if bits > 8 else "OB"
    for keyword, value in attributes.items():
        setattr(dataset, keyword, value)
    return dataset


def walks_of(monkeypatch: pytest.MonkeyPatch) -> list[Path]:
    """From now on, each archive whose series folders are gone through, once for each time."""
    from iamsupercb.dicom.repo import hierarchical

    walked: list[Path] = []
    real = hierarchical._folders

    def folders(path: Path | str):
        walked.append(Path(path))  # the archive's own folder, and then each study's
        return real(path)

    monkeypatch.setattr(hierarchical, "_folders", folders)
    return walked


def lookup_table(
    first: int, entries: Sequence[int] = range(4096), *, signed: bool = True
) -> Dataset:
    """An item of a LUT sequence, whose 16-bit entries are for the values from `first` on."""
    table = Dataset()
    descriptor = [len(entries) % 65536, first, 16]
    table.add_new(0x00283002, "SS" if signed else "US", descriptor)
    table.add_new(0x00283006, "OW", struct.pack(f"<{len(entries)}H", *entries))
    return table


def undefined_length(dataset: Dataset, keyword: str, *items: Dataset) -> None:
    """Give a data set a sequence that is written without its length, as many systems do."""
    setattr(dataset, keyword, Items(items))
    dataset[keyword].is_undefined_length = True


def query(**attributes: object) -> Dataset:
    """A query for the attributes given."""
    dataset = Dataset()
    for keyword, value in attributes.items():
        setattr(dataset, keyword, value)
    return dataset


def uids(found: object) -> list[str]:
    """The SOP Instance UIDs of what was found, in order."""
    return sorted(str(dataset.SOPInstanceUID) for dataset in found)
