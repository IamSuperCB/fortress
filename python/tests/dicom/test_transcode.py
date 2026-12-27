"""Conversion keeps every pixel value, and refuses what it can't do that way."""

import struct
from io import BytesIO
from types import SimpleNamespace

import pytest
from pydicom import dcmread, uid
from pydicom.dataset import Dataset
from pydicom.encaps import encapsulate

from dicom.datasets import instance
from iamsupercb.dicom import transcode as module
from iamsupercb.dicom.contexts import accepted_syntaxes, store_contexts
from iamsupercb.dicom.errors import DicomError
from iamsupercb.dicom.render import render_frame
from iamsupercb.dicom.repo import files
from iamsupercb.dicom.transcode import can_decode, can_encode, choose_syntax, transcode

EXPLICIT = uid.ExplicitVRLittleEndian
IMPLICIT = uid.ImplicitVRLittleEndian
RLE = uid.RLELossless
JLS = uid.JPEGLSLossless
J2K = uid.JPEG2000Lossless
# JPEG 2000 needs at least this much of a picture, and JPEG-LS some room to gain.
SIDE = 64


@pytest.fixture(params=[RLE, JLS, J2K], ids=["rle", "jpeg-ls", "j2k"])
def target(request: pytest.FixtureRequest) -> str:
    """Each compression made here, where this install can make it."""
    if not can_encode(request.param):
        pytest.skip("needs the imaging extra")
    return request.param


def round_trip(dataset: Dataset) -> Dataset:
    """An instance written to a file and read back."""
    return dcmread(BytesIO(files.encode(dataset)))


def picture(*first: int, stored: int = 16, signed: bool = False, **options: object) -> Dataset:
    """A 16-bit instance that starts with the given words; the rest fit in the bits stored."""
    dataset = instance(rows=SIDE, columns=SIDE, **options)
    rest = [number % (1 << (stored - 1)) for number in range(len(first), SIDE * SIDE)]
    dataset.PixelData = struct.pack(f"<{SIDE * SIDE}H", *first, *rest)
    dataset.BitsStored, dataset.HighBit = stored, stored - 1
    dataset.PixelRepresentation = int(signed)
    return dataset


def there_and_back(dataset: Dataset, target: str) -> Dataset:
    """Compress, write, read, decompress, write and read."""
    dataset = round_trip(dataset)
    transcode(dataset, target)
    dataset = round_trip(dataset)
    assert dataset.file_meta.TransferSyntaxUID == target
    transcode(dataset, EXPLICIT)
    return round_trip(dataset)


@pytest.mark.parametrize(
    "made",
    [
        lambda: picture(0, 65535, 32768),
        lambda: picture(0x0FFF, 0, 5, stored=12),
        lambda: picture(0x8000, 0x7FFF, 0xFFFF, signed=True),
        lambda: picture(0xF800, 0xFFFF, 0x07FF, stored=12, signed=True),
        lambda: instance(bits=8, rows=SIDE, columns=SIDE),
        lambda: instance(bits=8, rows=33, columns=33),
        lambda: instance(bits=8, samples=3, rows=SIDE, columns=SIDE),
        lambda: instance(bits=8, samples=3, rows=SIDE, columns=SIDE, frames=3),
        lambda: instance(rows=SIDE, columns=SIDE, frames=3),
        lambda: instance(
            bits=8, samples=3, rows=SIDE, columns=SIDE, PhotometricInterpretation="YBR_FULL"
        ),
    ],
    ids=["16", "12 of 16", "signed", "signed 12", "8", "odd", "rgb", "rgb frames", "frames", "ybr"],
)
def test_nothing_is_lost(made, target: str) -> None:
    """Pixels, colours, the description and the UID come back as they were."""
    original = made()
    back = there_and_back(made(), target)
    assert back.PixelData[: len(original.PixelData)] == original.PixelData
    assert back.SOPInstanceUID == original.SOPInstanceUID
    assert back.PhotometricInterpretation == original.PhotometricInterpretation
    assert back.get("PlanarConfiguration") == original.get("PlanarConfiguration")
    assert back.BitsStored == original.BitsStored


@pytest.mark.parametrize(
    "made",
    [
        lambda: picture(0x8001, 5, stored=12),  # an overlay bit beside an unsigned value
        lambda: picture(0x1FFF, stored=12),
        lambda: picture(0x3800, 5, stored=12, signed=True),  # not the sign carried on
        lambda: picture(0xF001, stored=12, signed=True),  # the value is positive
    ],
    ids=["overlay", "above", "junk", "wrong sign"],
)
def test_bits_beside_the_values_are_not_dropped(made, target: str) -> None:
    """RLE keeps them; the JPEG codecs would not, so they refuse and change nothing."""
    original = made()
    if target == RLE:
        assert there_and_back(made(), target).PixelData == original.PixelData
        return
    dataset = made()
    with pytest.raises(DicomError, match="would be lost"):
        transcode(dataset, target)
    assert dataset == original
    assert dataset.file_meta.TransferSyntaxUID == EXPLICIT


def test_a_negative_value_need_not_carry_its_sign(target: str) -> None:
    """The unused bits may be zeros: the value is the same either way."""
    back = there_and_back(picture(0x0800, 0x0FFF, stored=12, signed=True), target)
    words = struct.unpack("<2H", back.PixelData[:4])
    assert [word & 0x0FFF for word in words] == [0x0800, 0x0FFF]


@pytest.mark.parametrize("target", [JLS, J2K])
def test_a_codec_is_not_taken_at_its_word(target: str, monkeypatch: pytest.MonkeyPatch) -> None:
    """What was compressed is read back and compared."""
    if not can_encode(target):
        pytest.skip("needs the imaging extra")
    real = module._values
    seen: list[int] = []

    def values(dataset: Dataset) -> object:
        seen.append(len(seen))
        return real(dataset) + seen[-1]

    monkeypatch.setattr(module, "_values", values)
    dataset = picture()
    with pytest.raises(DicomError, match="keep every pixel value"):
        transcode(dataset, target)
    assert dataset == picture()


def test_planes_are_stored_pixel_by_pixel(target: str) -> None:
    """The colours of each pixel are the same."""
    dataset = instance(bits=8, samples=3, rows=SIDE, columns=SIDE, frames=2)
    pixels = dataset.PixelData
    size = SIDE * SIDE * 3
    planar = b"".join(
        pixels[start + sample : start + size : 3] for start in (0, size) for sample in range(3)
    )
    dataset.PixelData = planar
    dataset.PlanarConfiguration = 1
    back = there_and_back(dataset, target)
    assert back.PlanarConfiguration == 0
    assert back.PixelData == pixels


@pytest.mark.parametrize("target", [IMPLICIT, EXPLICIT])
def test_relabelling(target: str) -> None:
    """Between the uncompressed syntaxes nothing is decoded."""
    source = IMPLICIT if target == EXPLICIT else EXPLICIT
    dataset = round_trip(instance(syntax=source))
    transcode(dataset, target)
    dataset = round_trip(dataset)
    assert dataset.file_meta.TransferSyntaxUID == target
    assert dataset.PixelData == instance().PixelData
    assert dataset.Rows == 4


def test_deflated() -> None:
    """Read inflated, written plain."""
    dataset = round_trip(instance(syntax=uid.DeflatedExplicitVRLittleEndian))
    transcode(dataset, EXPLICIT)
    assert round_trip(dataset).PixelData == instance().PixelData


def big_endian(little: Dataset, size: int) -> Dataset:
    """The same instance as a big endian file holds it, its pixels in words of `size` bytes."""
    data = bytearray(little.PixelData)
    for offset in range(size):
        data[offset::size] = little.PixelData[size - 1 - offset :: size]
    little.PixelData = bytes(data)
    little.file_meta.TransferSyntaxUID = uid.ExplicitVRBigEndian
    return round_trip(little)


@pytest.mark.parametrize(("bits", "size"), [(8, 2), (16, 2), (32, 4)])
def test_big_endian_is_turned_round(bits: int, size: int) -> None:
    """Pixels, numbers, and what is inside sequences."""
    little = instance(bits=bits, SeriesNumber=7)
    little["PixelData"].VR = "OW"
    item = Dataset()
    item.Rows = 513
    item.add_new(0x00281201, "OW", b"\x02\x01")
    little.ReferencedImageSequence = [item]
    original = little.PixelData
    dataset = big_endian(little, size)
    assert dataset.PixelData != original
    transcode(dataset, EXPLICIT)
    back = round_trip(dataset)
    assert back.PixelData == original
    assert (back.Rows, back.Columns, back.SeriesNumber) == (4, 5, 7)
    assert back.ReferencedImageSequence[0].Rows == 513


def test_compressed_from_big_endian() -> None:
    """Turned round first."""
    dataset = big_endian(instance(), 2)
    transcode(dataset, RLE)
    transcode(dataset, EXPLICIT)
    assert dataset.PixelData == instance().PixelData


def test_from_one_compression_to_another() -> None:
    """A lossy source too: what it decodes to is what is kept."""
    if not can_encode(JLS):
        pytest.skip("needs the imaging extra")
    dataset = instance(bits=8, samples=3, rows=SIDE, columns=SIDE)
    transcode(dataset, RLE)
    transcode(dataset, JLS)
    assert dataset.file_meta.TransferSyntaxUID == JLS
    transcode(dataset, EXPLICIT)
    assert dataset.PixelData == instance(bits=8, samples=3, rows=SIDE, columns=SIDE).PixelData


@pytest.mark.parametrize(
    ("made", "target", "reason"),
    [
        (instance, uid.JPEGBaseline8Bit, "only uncompressed and lossless"),
        (instance, uid.ExplicitVRBigEndian, "only uncompressed and lossless"),
        (instance, uid.DeflatedExplicitVRLittleEndian, "only uncompressed and lossless"),
        (lambda: instance(syntax=uid.MPEG2MPML), EXPLICIT, "can't be decoded here"),
        (lambda: query_like(), RLE, "no pixel data"),
        (lambda: instance(bits=32), RLE, "can't be converted"),
    ],
)
def test_refusals(made, target: str, reason: str) -> None:
    """Naming both syntaxes and why, and changing nothing."""
    dataset = made()
    before = made()
    with pytest.raises(DicomError, match=reason) as raised:
        transcode(dataset, target)
    assert uid.UID(target).name in str(raised.value)
    assert dataset == before


def query_like() -> Dataset:
    """An instance with no image."""
    dataset = instance()
    del dataset.PixelData
    return dataset


def test_broken_pixels_quote_nothing() -> None:
    """The reason is ours, not the codec's."""
    dataset = instance()
    dataset.PixelData = b"\x00\x00"
    with pytest.raises(DicomError, match="its pixel data can't be converted") as raised:
        transcode(dataset, RLE)
    assert "TEST" not in str(raised.value)


def test_an_instance_with_no_syntax() -> None:
    """Refused."""
    with pytest.raises(DicomError, match="does not say"):
        transcode(Dataset(), EXPLICIT)


def test_its_own_syntax_is_left_alone() -> None:
    """Whatever it is."""
    dataset = instance(syntax=uid.MPEG2MPML)
    transcode(dataset, uid.MPEG2MPML)
    assert dataset.PixelData == instance().PixelData


@pytest.mark.parametrize(
    ("current", "accepted", "chosen"),
    [
        (EXPLICIT, [IMPLICIT, EXPLICIT], EXPLICIT),
        (uid.MPEG2MPML, [EXPLICIT, uid.MPEG2MPML], uid.MPEG2MPML),
        (uid.MPEG2MPML, [EXPLICIT], None),
        (EXPLICIT, [RLE, IMPLICIT], IMPLICIT),
        (IMPLICIT, [IMPLICIT, EXPLICIT], IMPLICIT),
        (RLE, [EXPLICIT], EXPLICIT),
        (EXPLICIT, [RLE], RLE),
        (EXPLICIT, [uid.ExplicitVRBigEndian, uid.DeflatedExplicitVRLittleEndian], None),
        (EXPLICIT, [uid.JPEGBaseline8Bit, uid.JPEG2000], None),
        (EXPLICIT, [], None),
    ],
)
def test_choosing_a_syntax(current: str, accepted: list[str], chosen: str | None) -> None:
    """Its own, then a free relabel, then lossless compression; never anything lossy."""
    assert choose_syntax(current, accepted) == chosen


def test_compression_is_chosen_in_order() -> None:
    """RLE before the others."""
    assert choose_syntax(EXPLICIT, [J2K, JLS, RLE]) == RLE
    if can_encode(JLS):
        assert choose_syntax(EXPLICIT, [J2K, JLS]) == JLS


def test_without_the_imaging_extra(monkeypatch: pytest.MonkeyPatch) -> None:
    """RLE and the uncompressed syntaxes work; the rest is refused."""
    monkeypatch.setattr(module, "_has_numpy", lambda: False)
    assert can_encode(RLE) and can_decode(RLE) and can_encode(EXPLICIT)
    assert not can_encode(JLS) and not can_encode(J2K) and not can_decode(JLS)
    assert choose_syntax(EXPLICIT, [JLS, J2K]) is None
    with pytest.raises(DicomError, match="imaging extra"):
        transcode(instance(), JLS)
    assert not can_decode("1.2.3")


def test_contexts_to_ask_for() -> None:
    """One to convert into for each SOP class, and one for each syntax a file is in."""
    allowed = [EXPLICIT, IMPLICIT, RLE, uid.MPEG2MPML]
    pairs = [("1.1", EXPLICIT), ("1.1", uid.MPEG2MPML), ("1.2", EXPLICIT), ("1.1", EXPLICIT)]
    contexts = [
        (str(each.abstract_syntax), [str(one) for one in each.transfer_syntax])
        for each in store_contexts(pairs, allowed)
    ]
    assert contexts == [
        ("1.1", [EXPLICIT, IMPLICIT, RLE]),
        ("1.2", [EXPLICIT, IMPLICIT, RLE]),
        ("1.1", [EXPLICIT]),
        ("1.1", [uid.MPEG2MPML]),
        ("1.2", [EXPLICIT]),
    ]


def test_only_what_is_allowed_is_asked_for() -> None:
    """A destination limited to one syntax."""
    contexts = store_contexts([("1.1", IMPLICIT)], [EXPLICIT])
    assert [[str(one) for one in each.transfer_syntax] for each in contexts] == [[EXPLICIT]]
    assert store_contexts([("1.1", IMPLICIT)], []) == []


def test_no_more_than_128_contexts(caplog: pytest.LogCaptureFixture) -> None:
    """The ones to convert into come first, so every SOP class can still be sent."""
    pairs = [(f"1.{number}", EXPLICIT) for number in range(100)]
    contexts = store_contexts(pairs, [EXPLICIT])
    assert len(contexts) == 128
    assert len({str(each.abstract_syntax) for each in contexts[:100]}) == 100
    assert "only 128 of 200" in caplog.text


def test_what_a_peer_accepted() -> None:
    """By SOP class."""

    def context(sop_class: str, syntax: str) -> SimpleNamespace:
        return SimpleNamespace(abstract_syntax=sop_class, transfer_syntax=[syntax])

    association = SimpleNamespace(
        accepted_contexts=[context("1.1", EXPLICIT), context("1.1", RLE), context("1.2", RLE)]
    )
    assert accepted_syntaxes(association) == {"1.1": {EXPLICIT, RLE}, "1.2": {RLE}}


def colour_jpeg(subsampling: int) -> Dataset:
    """A colour JPEG with the label such images usually carry, which halves the colour."""
    numpy = pytest.importorskip("numpy")
    images = pytest.importorskip("PIL.Image")
    y, x = numpy.mgrid[0:SIDE, 0:SIDE]
    colours = numpy.dstack([x * 4, y * 4, (x + y) * 2]).astype("uint8")
    stream = BytesIO()
    images.fromarray(colours).save(stream, "JPEG", quality=95, subsampling=subsampling)
    dataset = instance(
        bits=8,
        samples=3,
        rows=SIDE,
        columns=SIDE,
        PhotometricInterpretation="YBR_FULL_422",
        syntax=uid.JPEGBaseline8Bit,
    )
    dataset.PixelData = encapsulate([stream.getvalue()])
    dataset["PixelData"].VR = "OB"
    return dataset


@pytest.mark.parametrize("subsampling", [1, 2], ids=["4:2:2", "4:2:0"])
@pytest.mark.parametrize("target", [EXPLICIT, IMPLICIT, RLE, JLS, J2K])
def test_a_colour_jpeg_is_still_a_picture_once_converted(target: str, subsampling: int) -> None:
    """Decompressing gives every pixel colour values of its own, and the label must say so."""
    if not can_decode(uid.JPEGBaseline8Bit) or not can_encode(target):
        pytest.skip("needs the imaging extra")
    numpy = pytest.importorskip("numpy")
    dataset = round_trip(colour_jpeg(subsampling))
    drawn = numpy.asarray(render_frame(dataset))
    transcode(dataset, target)
    back = round_trip(dataset)
    assert back.PhotometricInterpretation == "YBR_FULL"
    assert numpy.array_equal(numpy.asarray(render_frame(back)), drawn)
