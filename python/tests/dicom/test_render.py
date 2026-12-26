"""Drawing a frame: the modality LUT, a window, and colour."""

import struct
import sys
from importlib.util import find_spec
from io import BytesIO

import pytest
from pydicom import dcmread, uid
from pydicom.dataset import Dataset

from dicom.datasets import instance
from iamsupercb.dicom.errors import DicomError
from iamsupercb.dicom.render import render_frame, render_png
from iamsupercb.dicom.repo import files
from iamsupercb.dicom.transcode import transcode

needs_imaging = pytest.mark.skipif(
    find_spec("numpy") is None or find_spec("PIL") is None, reason="needs the imaging extra"
)


def gray(*values: int, **attributes: object) -> Dataset:
    """A one-row, 16-bit image of the values given."""
    dataset = instance(rows=1, columns=len(values), **attributes)
    dataset.PixelData = struct.pack(f"<{len(values)}H", *values)
    return dataset


def shades(dataset: Dataset, **options: object) -> list:
    """The pixels of the drawn image."""
    image = render_frame(dataset, **options)
    width, height = image.size
    return [image.getpixel((column, row)) for row in range(height) for column in range(width)]


@needs_imaging
def test_without_a_window_the_range_is_used() -> None:
    """Darkest to brightest; a flat image is black."""
    assert shades(gray(1000, 1500, 2000)) == [0, 128, 255]
    assert shades(gray(7, 7)) == [0, 0]
    assert render_frame(gray(1, 2)).mode == "L"


@needs_imaging
def test_a_window() -> None:
    """The one asked for, then the instance's own, after the rescale."""
    values = (0, 100, 150, 200, 300)
    assert shades(gray(*values), window=(150, 101)) == [0, 1, 129, 255, 255]
    own = gray(*values, WindowCenter=[150, 0], WindowWidth=[101, 1])
    assert shades(own) == [0, 1, 129, 255, 255]
    assert shades(own, window=(50, 1)) == [0, 255, 255, 255, 255]
    rescaled = gray(1024, 1124, 1174, RescaleSlope=1, RescaleIntercept=-1024)
    # 1024, 1124 and 1174 are stored; 0, 100 and 150 are meant.
    assert shades(rescaled, window=(150, 101)) == [0, 1, 129]


@needs_imaging
def test_the_window_functions() -> None:
    """As the standard defines them."""
    values = (0, 100, 200)
    exact = gray(*values, VOILUTFunction="LINEAR_EXACT")
    assert shades(exact, window=(100, 200)) == [0, 128, 255]
    low, middle, high = shades(gray(*values, VOILUTFunction="SIGMOID"), window=(100, 200))
    assert (low, middle, high) == (30, 128, 225)


@needs_imaging
def test_lookup_tables() -> None:
    """A VOI LUT in the instance, and a modality LUT."""
    table = Dataset()
    table.LUTDescriptor = [4, 0, 8]
    table.add_new(0x00283006, "OW", struct.pack("<4H", 0, 10, 200, 255))
    assert shades(gray(0, 1, 2, 3, VOILUTSequence=[table])) == [0, 10, 200, 255]
    modality = Dataset()
    modality.LUTDescriptor = [3, 0, 16]
    modality.add_new(0x00283006, "OW", struct.pack("<3H", 500, 0, 1000))
    assert shades(gray(0, 1, 2, ModalityLUTSequence=[modality])) == [128, 0, 255]


@needs_imaging
def test_monochrome1_is_inverted() -> None:
    """Its smallest value is white."""
    assert shades(gray(0, 5, 10, PhotometricInterpretation="MONOCHROME1")) == [255, 128, 0]


@needs_imaging
def test_colour() -> None:
    """RGB as it is, YBR turned into RGB, deep colour scaled down, and palettes."""
    rgb = instance(rows=1, columns=2, bits=8, samples=3)
    rgb.PixelData = bytes([255, 0, 0, 0, 0, 255])
    assert shades(rgb) == [(255, 0, 0), (0, 0, 255)]
    rgb.PhotometricInterpretation = "YBR_FULL"
    rgb.PixelData = bytes([255, 128, 128, 0, 128, 128])
    assert shades(rgb) == [(255, 255, 255), (0, 0, 0)]
    deep = instance(rows=1, columns=1, samples=3)
    deep.PixelData = struct.pack("<3H", 65535, 0x8000, 0)
    assert shades(deep) == [(255, 128, 0)]

    palette = gray(0, 1, PhotometricInterpretation="PALETTE COLOR")
    for color, entries in (("Red", (65535, 0)), ("Green", (0, 0)), ("Blue", (0, 65535))):
        setattr(palette, f"{color}PaletteColorLookupTableDescriptor", [2, 0, 16])
        setattr(palette, f"{color}PaletteColorLookupTableData", struct.pack("<2H", *entries))
    assert shades(palette) == [(255, 0, 0), (0, 0, 255)]


@needs_imaging
def test_frames() -> None:
    """Counted from 0."""
    dataset = gray(0, 9, 9, 0, NumberOfFrames=2)
    dataset.Columns = 2
    assert shades(dataset) == [0, 255]
    assert shades(dataset, frame=1) == [255, 0]
    for frame in (2, -1):
        with pytest.raises(DicomError, match="there is no frame"):
            render_frame(dataset, frame=frame)


@needs_imaging
@pytest.mark.parametrize("syntax", [uid.ImplicitVRLittleEndian, uid.RLELossless])
def test_the_same_from_any_syntax(syntax: str) -> None:
    """As read from a file."""
    dataset = instance(rows=8, columns=8)
    transcode(dataset, syntax)
    drawn = shades(dcmread(BytesIO(files.encode(dataset))))
    assert drawn == shades(instance(rows=8, columns=8))


@needs_imaging
def test_a_png() -> None:
    """Which holds no attribute of the instance."""
    data = render_png(instance())
    assert data.startswith(b"\x89PNG")
    assert b"TEST" not in data


@needs_imaging
@pytest.mark.parametrize(
    ("made", "options", "reason"),
    [
        (lambda: Dataset(), {}, "holds no image"),
        (lambda: gray(1, 2), {"window": (1, 0)}, "more than 0"),
        (lambda: instance(syntax=uid.MPEG2MPML), {}, "can't be decoded here"),
        (lambda: gray(1, 2, PhotometricInterpretation="HSV"), {}, "can't be drawn"),
        (lambda: gray(1, 2, Rows=100), {}, "does not fit its description"),
    ],
)
def test_what_cannot_be_drawn(made, options: dict, reason: str) -> None:
    """A reason, and no value of the instance."""
    with pytest.raises(DicomError, match=reason) as raised:
        render_frame(made(), **options)
    assert "TEST" not in str(raised.value)


def test_without_the_imaging_extra(monkeypatch: pytest.MonkeyPatch) -> None:
    """It says what to install."""
    monkeypatch.setitem(sys.modules, "numpy", None)
    with pytest.raises(DicomError, match=r"pip install iamsupercb\[imaging\]"):
        render_frame(instance())
