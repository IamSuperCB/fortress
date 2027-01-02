"""Drawing a frame: the modality LUT, a window, and colour."""

import logging
import struct
import sys
import tracemalloc
from importlib.util import find_spec
from io import BytesIO
from pathlib import Path

import pytest
from pydicom import dcmread, uid
from pydicom.dataset import Dataset

from dicom.datasets import instance, lookup_table, undefined_length
from iamsupercb.dicom.errors import DicomError
from iamsupercb.dicom.render import render_file, render_frame, render_png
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


def signed(*values: int, syntax: str = uid.ImplicitVRLittleEndian) -> Dataset:
    """A one-row, 16-bit image of signed values."""
    dataset = instance(rows=1, columns=len(values), syntax=syntax, PixelRepresentation=1)
    dataset.PixelData = struct.pack(f"<{len(values)}h", *values)
    return dataset


def from_file(folder: Path, dataset: Dataset) -> Dataset:
    """As it is read back from a file."""
    path = folder / "image.dcm"
    path.write_bytes(files.encode(dataset))
    return files.read(path)


def shades(dataset: Dataset, **options: object) -> list:
    """The pixels of the drawn image."""
    image = render_frame(dataset, **options)
    width, height = image.size
    return [image.getpixel((column, row)) for row in range(height) for column in range(width)]


@needs_imaging
@pytest.mark.parametrize("value", ["abc", "1\\2"])
def test_a_frame_count_that_is_no_number(tmp_path: Path, value: str) -> None:
    """Refused, and not a crash."""
    dataset = gray(1, 2)
    dataset.add_new(0x00280008, "LO", value)
    path = tmp_path / "image.dcm"
    path.write_bytes(files.encode(dataset).replace(b"\x28\x00\x08\x00LO", b"\x28\x00\x08\x00IS"))
    with pytest.raises(DicomError, match="NumberOfFrames is not a number"):
        render_frame(files.read(path))


@needs_imaging
@pytest.mark.parametrize(("rows", "columns", "samples"), [(65535, 65535, 1), (4000, 4000, 3)])
def test_an_image_too_large_to_draw(rows: int, columns: int, samples: int) -> None:
    """Refused by what it says of itself, before anything is decoded: a small file can claim, or
    unpack to, gigabytes."""
    dataset = gray(1, 2)
    dataset.Rows, dataset.Columns, dataset.SamplesPerPixel = rows, columns, samples
    with pytest.raises(DicomError, match="at most 40,000,000 are drawn"):
        render_frame(dataset)


@needs_imaging
def test_a_size_that_is_two_numbers() -> None:
    """Said to be so, and not that the pixels are at fault."""
    dataset = gray(1, 2)
    dataset.Rows = [1, 1]
    with pytest.raises(DicomError, match="its size is not given in numbers"):
        render_frame(dataset)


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
@pytest.mark.parametrize("syntax", [uid.ImplicitVRLittleEndian, uid.ExplicitVRLittleEndian])
def test_a_signed_table_in_a_sequence_without_a_length(tmp_path: Path, syntax: str) -> None:
    """Its first value is below zero, as the pixels are signed, and is read so."""
    dataset = signed(-2048, -1, 0, 2047, syntax=syntax)
    undefined_length(dataset, "ModalityLUTSequence", lookup_table(-2048))
    read = from_file(tmp_path, dataset)
    assert shades(read) == [0, 127, 128, 255]
    assert read.ModalityLUTSequence[0].LUTDescriptor == [4096, -2048, 16]


@pytest.mark.parametrize("outer", [True, False], ids=["without a length", "with a length"])
def test_a_signed_table_a_sequence_deeper(tmp_path: Path, outer: bool) -> None:
    """Whether or not the sequence around it is written with its length."""
    inner = Dataset()
    undefined_length(inner, "ModalityLUTSequence", lookup_table(-2048))
    dataset = signed(-1, 1)
    undefined_length(dataset, "ReferencedImageSequence", inner)
    dataset["ReferencedImageSequence"].is_undefined_length = outer
    read = from_file(tmp_path, dataset)
    table = read.ReferencedImageSequence[0].ModalityLUTSequence[0]
    assert table.LUTDescriptor == [4096, -2048, 16]


@needs_imaging
def test_a_table_over_the_whole_16_bit_range(tmp_path: Path) -> None:
    """Finding a value's entry takes more than 16 bits."""
    dataset = signed(-32768, -1, 0, 32767, syntax=uid.ExplicitVRLittleEndian)
    dataset.ModalityLUTSequence = [lookup_table(-32768, range(65536))]
    assert shades(from_file(tmp_path, dataset)) == [0, 127, 128, 255]


@needs_imaging
def test_a_voi_table_after_a_rescale_below_zero(tmp_path: Path) -> None:
    """Its first value is below zero though the stored pixels have no sign."""
    dataset = gray(
        0,
        1024,
        2048,
        4095,
        syntax=uid.ImplicitVRLittleEndian,
        RescaleSlope=1,
        RescaleIntercept=-1024,
    )
    dataset.VOILUTSequence = [lookup_table(-1024, range(0, 65536, 16))]
    read = from_file(tmp_path, dataset)
    assert shades(read) == [0, 64, 128, 255]
    assert read.VOILUTSequence[0].LUTDescriptor[1] == 64512  # the instance is as it was


@needs_imaging
def test_a_voi_table_that_starts_below_pixels_without_a_sign() -> None:
    """The sum that finds a value's entry is not done in the pixels' own type."""
    table = lookup_table(-2048, range(0, 65536, 16))
    assert shades(gray(0, 2047, VOILUTSequence=[table])) == [128, 255]


@needs_imaging
def test_a_voi_table_that_starts_high() -> None:
    """With no value below zero, a large first value means what it says."""
    table = lookup_table(40000, [0, 65535], signed=False)
    assert shades(gray(39999, 40000, 40001, VOILUTSequence=[table])) == [0, 0, 255]


@needs_imaging
def test_a_voi_table_of_more_than_256_entries_of_8_bits() -> None:
    """Its entries are counted to the end, though each of them is a byte."""
    table = lookup_table(0, [value // 16 for value in range(4096)], signed=False)
    table.LUTDescriptor = [4096, 0, 8]
    assert shades(gray(0, 1024, 2048, 4095, VOILUTSequence=[table])) == [0, 64, 128, 255]


@needs_imaging
def test_large_32_bit_values_keep_their_sign() -> None:
    """As a dose grid's are."""
    dataset = instance(rows=1, columns=3, bits=32)
    dataset.PixelData = struct.pack("<3I", 0, 2_000_000_000, 4_000_000_000)
    assert shades(dataset) == [0, 128, 255]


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
        (lambda: gray(1, 2, ModalityLUTSequence=[Dataset()]), {}, "tags can't be applied"),
    ],
)
def test_what_cannot_be_drawn(made, options: dict, reason: str) -> None:
    """A reason, and no value of the instance."""
    with pytest.raises(DicomError, match=reason) as raised:
        render_frame(made(), **options)
    assert "TEST" not in str(raised.value)


@needs_imaging
def test_the_log_says_what_kind_of_failure(caplog: pytest.LogCaptureFixture) -> None:
    """Its type, and never its message, which may quote the instance."""
    with caplog.at_level(logging.WARNING), pytest.raises(DicomError):
        render_frame(gray(1, 2, ModalityLUTSequence=[Dataset()]))
    assert "an image can't be drawn (AttributeError)" in caplog.text
    assert "LUTDescriptor" not in caplog.text


def test_without_the_imaging_extra(monkeypatch: pytest.MonkeyPatch) -> None:
    """It says what to install."""
    monkeypatch.setitem(sys.modules, "numpy", None)
    with pytest.raises(DicomError, match=r"pip install iamsupercb\[imaging\]"):
        render_frame(instance())


def functional(
    rescale: tuple[int, int] | None = None, window: tuple[int, int] | None = None
) -> Dataset:
    """A functional group, as an enhanced image keeps its rescale and window."""
    group = Dataset()
    if rescale:
        item = Dataset()
        item.RescaleSlope, item.RescaleIntercept = rescale
        group.PixelValueTransformationSequence = [item]
    if window:
        item = Dataset()
        item.WindowCenter, item.WindowWidth = window
        group.FrameVOILUTSequence = [item]
    return group


@needs_imaging
def test_the_rescale_and_window_of_a_functional_group(tmp_path: Path) -> None:
    """The same picture as from an image that has them at the top."""
    values = (1024, 1124, 1174, 1324)
    plain = gray(*values, RescaleSlope=1, RescaleIntercept=-1024)
    plain.WindowCenter, plain.WindowWidth = 150, 101
    enhanced = gray(*values, NumberOfFrames=1)
    enhanced.SharedFunctionalGroupsSequence = [functional((1, -1024), (150, 101))]
    assert shades(enhanced) == shades(plain) == [0, 1, 129, 255]
    assert shades(enhanced, window=(50, 1)) == shades(plain, window=(50, 1))
    assert shades(from_file(tmp_path, enhanced)) == shades(plain)


@needs_imaging
def test_a_frames_own_group_comes_before_the_shared_one() -> None:
    """Each frame may have a window of its own."""
    dataset = instance(rows=1, columns=2, frames=2)
    dataset.PixelData = struct.pack("<4H", 100, 200, 100, 200)
    dataset.SharedFunctionalGroupsSequence = [functional(window=(150, 101))]
    dataset.PerFrameFunctionalGroupsSequence = [Dataset(), functional(window=(50, 1))]
    assert shades(dataset, frame=0) == [1, 255]
    assert shades(dataset, frame=1) == [255, 255]


def written(folder: Path, dataset: Dataset) -> Path:
    """A file of an instance."""
    path = folder / "image.dcm"
    path.write_bytes(files.encode(dataset))
    return path


@needs_imaging
@pytest.mark.parametrize(
    "syntax",
    [
        uid.ImplicitVRLittleEndian,
        uid.ExplicitVRLittleEndian,
        uid.ExplicitVRBigEndian,
        uid.DeflatedExplicitVRLittleEndian,
        uid.RLELossless,
    ],
    ids=lambda syntax: syntax.name,
)
def test_a_frame_from_a_file_is_the_frame_from_the_data_set(tmp_path: Path, syntax: str) -> None:
    """Whether it is taken alone or, as from a deflated file, with all the rest."""
    plain = uid.ExplicitVRLittleEndian if syntax == uid.RLELossless else syntax
    dataset = instance(syntax=plain, frames=3, rows=16, columns=16)
    if syntax == uid.RLELossless:
        transcode(dataset, syntax)
    path = written(tmp_path, dataset)
    whole = files.read(path)
    for frame in range(3):
        assert render_file(path, frame).tobytes() == render_frame(whole, frame).tobytes()
    with pytest.raises(DicomError, match="there is no frame 3"):
        render_file(path, 3)


@needs_imaging
def test_only_the_frame_drawn_is_read(tmp_path: Path) -> None:
    """A file can hold hundreds."""
    path = written(tmp_path, instance(frames=64, rows=256, columns=256))
    render_file(path)  # what is imported and made once
    tracemalloc.start()
    try:
        render_file(path, 5)
        _, most = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert most < path.stat().st_size / 2


@needs_imaging
@pytest.mark.parametrize(
    "syntax", [uid.ImplicitVRLittleEndian, uid.ExplicitVRLittleEndian], ids=["implicit", "explicit"]
)
def test_pixels_cut_short_are_not_filled_from_what_follows(tmp_path: Path, syntax: str) -> None:
    """A file is longer than its pixel data may be, and what is after them is not a picture."""
    dataset = instance(syntax=syntax, rows=5, columns=5)
    dataset.PixelData = bytes(range(10))
    dataset.add_new(0xFFFCFFFC, "OB", bytes(400))  # padding, which may end a file
    with pytest.raises(DicomError, match="does not fit its description"):
        render_file(written(tmp_path, dataset))


@needs_imaging
def test_a_frame_count_that_is_no_number_in_a_file(tmp_path: Path) -> None:
    """Which also keeps the pixels' length from being worked out."""
    dataset = gray(1, 2)
    dataset.add_new(0x00280008, "LO", "abc")
    path = tmp_path / "image.dcm"
    path.write_bytes(files.encode(dataset).replace(b"\x28\x00\x08\x00LO", b"\x28\x00\x08\x00IS"))
    with pytest.raises(DicomError, match="NumberOfFrames is not a number"):
        render_file(path)


def test_a_file_that_is_gone(tmp_path: Path) -> None:
    """Said as such, for the caller to answer."""
    with pytest.raises(FileNotFoundError):
        render_file(tmp_path / "gone.dcm")
