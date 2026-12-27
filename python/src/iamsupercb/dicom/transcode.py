"""Converting an instance from one transfer syntax to another, without losing anything."""

from collections.abc import Collection
from copy import deepcopy
from typing import TYPE_CHECKING, Any

from iamsupercb.dicom.errors import DicomError
from iamsupercb.dicom.netlog import quiet

if TYPE_CHECKING:
    from pydicom.dataset import Dataset

_IMPLICIT = "1.2.840.10008.1.2"
_EXPLICIT = "1.2.840.10008.1.2.1"
_DEFLATED = "1.2.840.10008.1.2.1.99"
_BIG_ENDIAN = "1.2.840.10008.1.2.2"
_RLE = "1.2.840.10008.1.2.5"
_JPEG_LS = "1.2.840.10008.1.2.4.80"
_JPEG_2000 = "1.2.840.10008.1.2.4.90"

#: Uncompressed little endian, which are one and the same for conversion.
LITTLE_ENDIAN = (_EXPLICIT, _IMPLICIT)
#: The compressions that lose nothing and can be made here, in the order they are chosen.
LOSSLESS_COMPRESSED = (_RLE, _JPEG_LS, _JPEG_2000)
# The syntaxes whose pixel data is not encapsulated.
_NATIVE = (_IMPLICIT, _EXPLICIT, _DEFLATED, _BIG_ENDIAN)
# The bytes of one value of each kind of element that is written in the byte order.
_WORDS = {"OW": 2, "OF": 4, "OL": 4, "OD": 8, "OV": 8}


def _has_numpy() -> bool:
    """Whether the imaging extra's arrays are installed."""
    try:
        import numpy  # noqa: F401
    except ImportError:
        return False
    return True


def syntax_name(syntax: str) -> str:
    """A transfer syntax's name, or its UID if it has none."""
    from pydicom.uid import UID

    return UID(syntax).name or str(syntax)


def can_decode(syntax: str) -> bool:
    """Whether this install can turn pixels in a syntax into uncompressed ones."""
    if syntax in _NATIVE:
        return True
    from pydicom.pixels import get_decoder

    try:
        available = get_decoder(syntax).is_available
    except NotImplementedError:
        return False
    # Only RLE is decoded without arrays.
    return available and (syntax == _RLE or _has_numpy())


def can_encode(syntax: str) -> bool:
    """Whether this install can make a syntax without losing anything."""
    if syntax in LITTLE_ENDIAN or syntax == _RLE:
        return True
    if syntax not in LOSSLESS_COMPRESSED or not _has_numpy():
        return False
    from pydicom.pixels import get_encoder

    return get_encoder(syntax).is_available


def choose_syntax(current: str, accepted: Collection[str]) -> str | None:
    """The syntax to send an instance in: its own, a free relabel, or a lossless one."""
    if current in accepted:
        return str(current)
    if not can_decode(current):
        return None
    # For uncompressed pixels this relabels; for compressed ones it decompresses.
    for target in LITTLE_ENDIAN:
        if target in accepted:
            return target
    return next(
        (each for each in LOSSLESS_COMPRESSED if each in accepted and can_encode(each)), None
    )


def _swap(dataset: "Dataset") -> None:
    """Turn the values of a big endian dataset, and of its sequences, to little endian."""
    bits = dataset.get("BitsAllocated", 0)
    # Going through the elements also decodes each number in the order it was written.
    for element in dataset:
        if element.VR == "SQ":
            for item in element.value:
                _swap(item)
            continue
        width = _WORDS.get(element.VR)
        if width is None or not element.value:
            continue
        if element.tag == 0x7FE00010 and bits > 8:
            width = bits // 8
        data = element.value
        if len(data) % width:
            raise DicomError("an element is not a whole number of words")
        swapped = bytearray(len(data))
        for offset in range(width):
            swapped[offset::width] = data[width - 1 - offset :: width]
        element.value = bytes(swapped)


def _by_pixel(dataset: "Dataset") -> None:
    """Store colour planes pixel by pixel, which is what every codec here expects."""
    samples = dataset.get("SamplesPerPixel", 1)
    if samples < 2 or dataset.get("PlanarConfiguration") != 1 or "PixelData" not in dataset:
        return
    data = dataset.PixelData
    size = dataset.BitsAllocated // 8
    plane = dataset.Rows * dataset.Columns * size
    frame = plane * samples
    out = bytearray(data)
    for start in range(0, frame * int(dataset.get("NumberOfFrames") or 1), frame):
        for sample in range(samples):
            offset = start + sample * plane
            for byte in range(size):
                out[start + sample * size + byte : start + frame : samples * size] = data[
                    offset + byte : offset + plane : size
                ]
    dataset.PixelData = bytes(out)
    dataset.PlanarConfiguration = 0


def _decompress(dataset: "Dataset") -> None:
    """Uncompress the pixels of an instance."""
    from pydicom.pixels import get_decoder

    if dataset.file_meta.TransferSyntaxUID != _RLE:
        # Colours stay as they were stored: turning YBR into RGB is not exact.
        dataset.decompress(as_rgb=False, generate_instance_uid=False)
        # Every pixel now has colour values of its own, which the library's label denies.
        if dataset.get("PhotometricInterpretation") == "YBR_FULL_422":
            dataset.PhotometricInterpretation = "YBR_FULL"
        return
    # `decompress` needs arrays, which RLE doesn't.
    frames, described = [], {}
    for frame, properties in get_decoder(_RLE).iter_buffer(dataset):
        frames.append(bytes(frame))
        described = properties
    data = b"".join(frames)
    dataset.PixelData = data + b"\x00" * (len(data) % 2)
    element = dataset["PixelData"]
    element.is_undefined_length = False
    element.VR = "OB" if dataset.BitsAllocated <= 8 else "OW"
    if dataset.SamplesPerPixel > 1:
        dataset.PlanarConfiguration = described["planar_configuration"]
    dataset.PhotometricInterpretation = described["photometric_interpretation"]
    for keyword in ("ExtendedOffsetTable", "ExtendedOffsetTableLengths"):
        if keyword in dataset:
            del dataset[keyword]
    dataset.file_meta.TransferSyntaxUID = _EXPLICIT
    _by_pixel(dataset)


def _check_spare_bits(dataset: "Dataset") -> None:
    """Refuse pixels whose unused bits hold something: the JPEG codecs drop those bits."""
    import numpy

    allocated, stored = dataset.BitsAllocated, dataset.BitsStored
    if stored >= allocated:
        return
    values = dataset.Rows * dataset.Columns * dataset.SamplesPerPixel
    values *= int(dataset.get("NumberOfFrames") or 1)
    words = numpy.frombuffer(dataset.PixelData, dtype=f"<u{allocated // 8}", count=values)
    spare = words >> stored
    padding = spare == 0
    if dataset.PixelRepresentation:  # or a negative value's sign, carried on
        ones = (1 << (allocated - stored)) - 1
        padding |= (spare == ones) & ((words >> (stored - 1)) & 1 == 1)
    if not padding.all():
        raise DicomError("bits beside its pixel values hold other data, which would be lost")


def _values(dataset: "Dataset") -> Any:
    """Every pixel value, as its stored bits."""
    from pydicom.pixels import pixel_array

    array = pixel_array(dataset, raw=True)
    return array.view(f"u{array.dtype.itemsize}") & ((1 << dataset.BitsStored) - 1)


def _compress(dataset: "Dataset", target: str) -> None:
    """Compress the pixels, refusing rather than change one."""
    _by_pixel(dataset)
    if target == _RLE:  # which keeps every byte
        dataset.compress(target, generate_instance_uid=False)
        return
    import numpy

    _check_spare_bits(dataset)
    before = _values(dataset)
    dataset.compress(target, generate_instance_uid=False)
    # The codec is not taken at its word.
    if not numpy.array_equal(_values(dataset), before):
        raise DicomError("it would not keep every pixel value")


def transcode(dataset: "Dataset", target: str) -> None:
    """Convert an instance in place, keeping its pixels and its SOP Instance UID. An instance
    that can't be converted is left as it was."""
    quiet()
    meta = getattr(dataset, "file_meta", None)
    current = meta.get("TransferSyntaxUID") if meta else None
    if current is None:
        raise DicomError("the instance does not say which transfer syntax it is in")
    if target == current:
        return

    def refused(reason: str) -> DicomError:
        return DicomError(
            f"{syntax_name(current)} can't be converted to {syntax_name(target)}: {reason}"
        )

    if target not in (*LITTLE_ENDIAN, *LOSSLESS_COMPRESSED):
        raise refused("only uncompressed and lossless compression are made here")
    if not can_decode(current):
        raise refused(f"{syntax_name(current)} can't be decoded here")
    if not can_encode(target):
        raise refused(f"{syntax_name(target)} can't be made here: see the imaging extra")
    if target in LOSSLESS_COMPRESSED and "PixelData" not in dataset:
        raise refused("there is no pixel data to compress")
    try:
        work = deepcopy(dataset)
        if current not in _NATIVE and "PixelData" in work:
            _decompress(work)
        elif current == _BIG_ENDIAN:
            _swap(work)
        # Relabels between the uncompressed syntaxes; the writer does the encoding.
        work.file_meta.TransferSyntaxUID = target if target in LITTLE_ENDIAN else _EXPLICIT
        if target in LOSSLESS_COMPRESSED:
            _compress(work, target)
    except DicomError as error:
        raise refused(str(error)) from None
    except Exception:  # noqa: BLE001 - a codec fails in many ways, and may quote values
        raise refused("its pixel data can't be converted") from None
    dataset.clear()
    dataset.update(work)
    dataset.file_meta = work.file_meta
