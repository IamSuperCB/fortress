"""Drawing a frame of an image instance. Needs the imaging extra."""

from io import BytesIO
from typing import TYPE_CHECKING, Any

from iamsupercb.dicom.errors import DicomError
from iamsupercb.dicom.netlog import quiet
from iamsupercb.dicom.transcode import can_decode, syntax_name

if TYPE_CHECKING:
    from PIL.Image import Image
    from pydicom.dataset import Dataset

_GRAY = ("MONOCHROME1", "MONOCHROME2")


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


def _gray(dataset: "Dataset", array: Any, window: tuple[float, float] | None) -> Any:
    """A grayscale frame as 0 to 1: the modality LUT, then a window."""
    from pydicom.pixels import apply_modality_lut, apply_voi

    numpy, _ = _libraries()
    values = apply_modality_lut(array, dataset).astype("float64")
    function = str(dataset.get("VOILUTFunction", "") or "LINEAR").upper()
    if window is not None:
        return _window(values, window[0], window[1], function)
    if dataset.get("VOILUTSequence"):
        bits = dataset.VOILUTSequence[0].LUTDescriptor[2]
        looked_up = apply_voi(apply_modality_lut(array, dataset), dataset)
        return numpy.clip(looked_up.astype("float64") / (2**bits - 1), 0, 1)
    if dataset.get("WindowCenter") not in (None, "") and dataset.get("WindowWidth") not in (
        None,
        "",
    ):
        return _window(values, _first(dataset.WindowCenter), _first(dataset.WindowWidth), function)
    low, high = values.min(), values.max()
    return (values - low) / (high - low) if high > low else numpy.zeros_like(values)


def render_frame(
    dataset: "Dataset", frame: int = 0, window: tuple[float, float] | None = None
) -> "Image":
    """A frame as an 8-bit grayscale or RGB image. `window` is a center and a width."""
    numpy, images = _libraries()
    quiet()
    if "PixelData" not in dataset:
        raise DicomError("the instance holds no image")
    if window is not None and window[1] <= 0:
        raise DicomError("a window's width is more than 0")
    frames = int(dataset.get("NumberOfFrames") or 1)
    if not 0 <= frame < frames:
        raise DicomError(f"there is no frame {frame}: the instance has {frames}, counted from 0")
    meta = getattr(dataset, "file_meta", None)
    syntax = meta.get("TransferSyntaxUID") if meta else None
    if syntax is None or not can_decode(syntax):
        raise DicomError(
            f"{syntax_name(syntax) if syntax else 'an unnamed syntax'} can't be decoded here"
        )
    try:
        from pydicom.pixels import apply_color_lut, pixel_array

        array = pixel_array(dataset, index=frame)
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
        shade = _gray(dataset, array, window)
        if photometric == "MONOCHROME1":
            shade = 1 - shade
        return images.fromarray(numpy.round(shade * 255).astype("uint8"))
    except DicomError:
        raise
    except Exception:  # noqa: BLE001 - broken pixel data fails in any way, and may quote values
        raise DicomError(
            "the image can't be drawn: its pixel data does not fit its description"
        ) from None


def render_png(
    dataset: "Dataset", frame: int = 0, window: tuple[float, float] | None = None
) -> bytes:
    """A frame as a PNG file."""
    buffer = BytesIO()
    render_frame(dataset, frame, window).save(buffer, format="PNG")
    return buffer.getvalue()
