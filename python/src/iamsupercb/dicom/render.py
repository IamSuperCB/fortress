"""Drawing a frame of an image instance. Needs the imaging extra."""

import os
from collections.abc import Callable
from io import BytesIO
from pathlib import Path
from struct import unpack
from typing import TYPE_CHECKING, Any, BinaryIO

from iamsupercb.dicom.errors import DicomError
from iamsupercb.dicom.netlog import quiet
from iamsupercb.dicom.repo import files
from iamsupercb.dicom.transcode import can_decode, syntax_name
from iamsupercb.log import get_logger

if TYPE_CHECKING:
    from PIL.Image import Image
    from pydicom.dataset import Dataset

_GRAY = ("MONOCHROME1", "MONOCHROME2")
#: The most a frame that is drawn may hold: rows by columns by samples. Drawing takes up to some
#: 30 bytes for each, so about 1 GB at this limit; a mammogram holds about 30 million.
MAX_VALUES = 40_000_000
logger = get_logger(__name__)


def _libraries() -> tuple[Any, Any]:
    """numpy and Pillow's images."""
    try:
        import numpy
        from PIL import Image
    except ImportError:
        raise DicomError(
            "drawing needs the imaging extra: pip install iamsupercb[imaging]"
        ) from None
    return numpy, Image


def _window(values: Any, center: float, width: float, function: str) -> Any:
    """Values as 0 to 1 through a window, as DICOM PS3.3 C.11.2 defines it."""
    import numpy

    if function == "SIGMOID":
        return 1 / (1 + numpy.exp(-4 * (values - center) / width))
    if function == "LINEAR_EXACT":
        return numpy.clip((values - center) / width + 0.5, 0, 1)
    if width <= 1:  # a threshold
        return (values > center - 0.5).astype("float64")
    return numpy.clip((values - (center - 0.5)) / (width - 1) + 0.5, 0, 1)


def _first(value: Any) -> float:
    """An element's value, or the first of several."""
    from pydicom.multival import MultiValue

    return float(value[0] if isinstance(value, MultiValue) else value)


def _voi_table(dataset: "Dataset", values: Any) -> Any:
    """Values as 0 to 1 through the first VOI LUT."""
    import numpy
    from pydicom.dataset import Dataset
    from pydicom.pixels import apply_voi

    item = dataset.VOILUTSequence[0]
    entries, first, bits = item.LUTDescriptor
    entries = entries or 65536
    if first >= 32768 and values.min() < 0:
        first -= 65536  # written without a sign, for values that have one
    table = Dataset()
    # pydicom counts the entries in their own type, which wraps those of 8 bits after 256
    table.add_new(0x00283002, "SS", [entries, first, 16 if bits == 8 else bits])
    table["LUTData"] = item["LUTData"]
    holder = Dataset()
    holder.file_meta = dataset.file_meta
    holder.VOILUTSequence = [table]
    # kept within the table's reach, so that finding an entry can't overflow
    within = numpy.clip(numpy.floor(values), first, first + entries - 1).astype("int64")
    return numpy.clip(apply_voi(within, holder) / (2**bits - 1), 0, 1)


#: What a functional group may hold in place of the image's own tags, by its sequence.
_FRAME_GROUPS = {
    "PixelValueTransformationSequence": ("RescaleSlope", "RescaleIntercept"),
    "FrameVOILUTSequence": ("WindowCenter", "WindowWidth", "VOILUTFunction"),
}
#: The image's own tags that say how its values are shown.
_SHOWN_BY = (
    "ModalityLUTSequence",
    "RescaleSlope",
    "RescaleIntercept",
    "VOILUTSequence",
    "WindowCenter",
    "WindowWidth",
    "VOILUTFunction",
)


def _for_frame(dataset: "Dataset", frame: int) -> "Dataset":
    """What says how a frame's values are shown. An enhanced image keeps its rescale and window in
    functional groups, one shared by all frames and one of each frame, and not at the top."""
    from pydicom.dataset import Dataset

    found = []
    for keyword, index in (
        ("SharedFunctionalGroupsSequence", 0),
        ("PerFrameFunctionalGroupsSequence", frame),
    ):
        groups = dataset.get(keyword) or []
        if index < len(groups):
            for sequence, keywords in _FRAME_GROUPS.items():
                if items := groups[index].get(sequence):
                    found.append((items[0], keywords))
    if not found:
        return dataset
    holder = Dataset()
    holder.file_meta = dataset.file_meta
    for keyword in _SHOWN_BY:
        if keyword in dataset:
            holder[keyword] = dataset[keyword]
    for item, keywords in found:  # the frame's own comes after the shared one, so it wins
        for keyword in keywords:
            if keyword in item:
                holder[keyword] = item[keyword]
    return holder


def _gray(dataset: "Dataset", array: Any, window: tuple[float, float] | None) -> Any:
    """A grayscale frame as 0 to 1: the modality LUT, then a window."""
    from pydicom.pixels import apply_modality_lut

    numpy, _ = _libraries()
    # wide whole numbers: in the pixels' own type, finding a table's entry overflows or wraps
    values = apply_modality_lut(array.astype("int64"), dataset).astype("float64")
    function = str(dataset.get("VOILUTFunction", "") or "LINEAR").upper()
    if window is not None:
        return _window(values, window[0], window[1], function)
    if dataset.get("VOILUTSequence"):
        return _voi_table(dataset, values)
    if dataset.get("WindowCenter") not in (None, "") and dataset.get("WindowWidth") not in (
        None,
        "",
    ):
        return _window(values, _first(dataset.WindowCenter), _first(dataset.WindowWidth), function)
    low, high = values.min(), values.max()
    return (values - low) / (high - low) if high > low else numpy.zeros_like(values)


def _refused(why: str, error: Exception) -> DicomError:
    """The reason an image can't be drawn. Only the failure's type is logged: its message may
    quote the instance."""
    logger.warning("an image can't be drawn (%s)", type(error).__name__)
    return DicomError(f"the image can't be drawn: {why}")


def _check_size(dataset: "Dataset") -> None:
    """Refuse an image too large to draw, before its pixels are decoded."""
    try:
        values = 1
        for keyword in ("Rows", "Columns", "SamplesPerPixel"):
            values *= int(dataset.get(keyword) or 1)
    except Exception as error:  # noqa: BLE001 - text, or more than one number
        raise _refused("its size is not given in numbers", error) from None
    if values > MAX_VALUES:
        raise DicomError(
            f"the image can't be drawn: a frame of it holds {values:,} values, and at most "
            f"{MAX_VALUES:,} are drawn"
        )


def _syntax(dataset: "Dataset") -> Any:
    """The transfer syntax a data set was read in, or None if it names none."""
    meta = getattr(dataset, "file_meta", None)
    return meta.get("TransferSyntaxUID") if meta else None


def _drawn(
    dataset: "Dataset",
    frame: int,
    window: tuple[float, float] | None,
    pixels: Callable[[], Any],
) -> "Image":
    """A frame of an image, whose tags `dataset` holds and whose pixels `pixels` gives."""
    numpy, images = _libraries()
    if window is not None and window[1] <= 0:
        raise DicomError("a window's width is more than 0")
    try:
        frames = int(dataset.get("NumberOfFrames") or 1)
    except Exception as error:  # noqa: BLE001 - text, or more than one number
        raise _refused("its NumberOfFrames is not a number", error) from None
    if not 0 <= frame < frames:
        raise DicomError(f"there is no frame {frame}: the instance has {frames}, counted from 0")
    syntax = _syntax(dataset)
    if syntax is None or not can_decode(syntax):
        raise DicomError(
            f"{syntax_name(syntax) if syntax else 'an unnamed syntax'} can't be decoded here"
        )
    _check_size(dataset)
    try:
        from pydicom.pixels import apply_color_lut

        array = pixels()
    except Exception as error:  # noqa: BLE001 - broken pixel data fails in any way
        raise _refused("its pixel data does not fit its description", error) from None
    try:
        photometric = dataset.PhotometricInterpretation
        if photometric == "PALETTE COLOR":
            colors = apply_color_lut(array, dataset)
            bits = dataset.RedPaletteColorLookupTableDescriptor[2]
            return images.fromarray((colors >> (bits - 8)).astype("uint8"))
        if dataset.SamplesPerPixel == 3:
            shift = max(int(dataset.BitsStored) - 8, 0)
            return images.fromarray((array >> shift).astype("uint8"))
        if photometric not in _GRAY:
            raise DicomError(f"{photometric} images can't be drawn")
        shade = _gray(_for_frame(dataset, frame), array, window)
        if photometric == "MONOCHROME1":
            shade = 1 - shade
        return images.fromarray(numpy.round(shade * 255).astype("uint8"))
    except DicomError:
        raise
    except Exception as error:  # noqa: BLE001 - a broken table or tag can fail in any way
        raise _refused("its lookup tables, window or colour tags can't be applied", error) from None


def render_frame(
    dataset: "Dataset", frame: int = 0, window: tuple[float, float] | None = None
) -> "Image":
    """A frame as an 8-bit grayscale or RGB image. `window` is a center and a width."""
    _libraries()
    quiet()
    if "PixelData" not in dataset:
        raise DicomError("the instance holds no image")
    from pydicom.pixels import pixel_array

    return _drawn(dataset, frame, window, lambda: pixel_array(dataset, index=frame))


def _frames_apart(header: "Dataset", file: BinaryIO) -> bool:
    """Whether one frame can be taken from a file without the rest: its pixel element, which
    `file` is at, is as its header says. pydicom does not check that when it reads from a file,
    so a short one would be drawn from whatever follows it."""
    syntax = _syntax(header)
    # A deflated file is unpacked whole anyway, and the file is not where its pixels are.
    if syntax is None or not can_decode(syntax) or syntax.is_deflated:
        return False
    head = file.read(8 if syntax.is_implicit_VR else 12)
    order = "<" if syntax.is_little_endian else ">"
    if len(head) < 8 or unpack(f"{order}HH", head[:4]) != (0x7FE0, 0x0010):
        return False
    (length,) = unpack(f"{order}L", head[-4:])
    if syntax.is_encapsulated:
        return length == 0xFFFFFFFF
    from pydicom.pixels.utils import get_expected_length

    try:
        expected = get_expected_length(header)
    except Exception:  # noqa: BLE001 - a tag that is missing or broken: reading it all says so
        return False
    if not isinstance(expected, int):  # pydicom multiplies a number of frames that is text
        return False
    there = os.fstat(file.fileno()).st_size - file.tell()
    return length in (expected, expected + expected % 2) and length <= there


def render_file(path: Path, frame: int = 0) -> "Image":
    """A frame of the image in a file. Only the header and that frame are read where the file is
    laid out as its header says, and otherwise all of it, as `render_frame` needs."""
    _libraries()
    quiet()
    try:
        file = path.open("rb")
    except FileNotFoundError:
        raise
    except OSError:
        raise DicomError("a file can't be read as DICOM") from None
    # One open file for both reads, so that an instance stored again between them is not mixed.
    with file:
        header = files.read(file, headers_only=True)
        if _frames_apart(header, file):
            from pydicom.pixels import pixel_array

            return _drawn(header, frame, None, lambda: pixel_array(file, index=frame))
    return render_frame(files.read(path), frame)


def _png(image: "Image") -> bytes:
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def render_png(
    dataset: "Dataset", frame: int = 0, window: tuple[float, float] | None = None
) -> bytes:
    """A frame as a PNG file."""
    return _png(render_frame(dataset, frame, window))


def render_png_file(path: Path, frame: int = 0) -> bytes:
    """A frame of the image in a file as a PNG file, read as `render_file` reads."""
    return _png(render_file(path, frame))
