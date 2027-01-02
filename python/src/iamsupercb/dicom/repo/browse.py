"""An archive as studies, series and instances, for showing to a person, a page at a time.
Nothing here is a wildcard: a study or a series is named by exactly its UID, and a search matches
part of a value with no character standing for another."""

import zipfile
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

from iamsupercb.dicom.errors import DicomError, DicomNotFoundError
from iamsupercb.dicom.repo import files, matching
from iamsupercb.dicom.repo.filesystem import FilesystemRepo, reading
from iamsupercb.log import get_logger

if TYPE_CHECKING:
    from pydicom.dataelem import DataElement
    from pydicom.dataset import Dataset

#: A file and its indexed attributes.
Row = tuple[Path, dict[str, str]]

_UIDS = ("StudyInstanceUID", "SeriesInstanceUID", "SOPInstanceUID")
# What is shown of one element: long text is cut, and a sequence gives only its first items.
_TEXT_LIMIT = 200
_ITEM_LIMIT = 20
_DEPTH_LIMIT = 8

logger = get_logger(__name__)


@dataclass(frozen=True)
class Order:
    """What a list is sorted by, which way round, and which page of it is wanted."""

    sort: str
    descending: bool = False
    page: int = 1
    size: int = 25


@dataclass(frozen=True)
class Search:
    """Part of each value a study is to have, in any case. Empty asks for nothing."""

    patient_name: str = ""
    patient_id: str = ""
    accession_number: str = ""
    modality: str = ""
    date: str = ""


def _listed(archive: FilesystemRepo | None, **wanted: str) -> tuple[list[Row], int]:
    """The instances that can be shown, one for each UID, and how many files are left out."""
    if archive is None:
        return [], 0
    rows, left_out = archive.rows(**wanted)
    shown: dict[str, Row] = {}
    for path, values in rows:
        if all(files.is_uid(values[name]) for name in _UIDS):
            shown[values["SOPInstanceUID"]] = (path, values)
        else:
            left_out += 1
    return list(shown.values()), left_out


def _grouped(rows: list[Row], column: str) -> dict[str, list[Row]]:
    """The rows by their value in a column."""
    groups: dict[str, list[Row]] = {}
    for row in rows:
        groups.setdefault(row[1][column], []).append(row)
    return groups


def _first(rows: list[Row], column: str) -> str:
    """The first value any of the instances has."""
    return next((values[column] for _, values in rows if values[column]), "")


def _key(column: str, row: dict[str, Any]) -> Any:
    """What a row is sorted by in a column, None where it has no value."""
    value = row[column]
    if isinstance(value, int):
        return value
    if column == "number":  # of a series or an instance, which is text
        try:
            return int(value)
        except ValueError:
            return None
    text = " ".join(value) if isinstance(value, list) else value
    return text.casefold() or None


def _sorted(rows: list[dict[str, Any]], order: Order) -> list[dict[str, Any]]:
    """By a column, with those that have no value last either way. Ties keep the order they came
    in."""
    keyed = [(_key(order.sort, row), row) for row in rows]
    valued = [each for each in keyed if each[0] is not None]
    valued.sort(key=lambda each: each[0], reverse=order.descending)
    return [row for _, row in valued] + [row for key, row in keyed if key is None]


def _cut(rows: list[dict[str, Any]], order: Order, name: str) -> dict[str, Any]:
    """The page asked for, of rows already in order, as `name`; how many rows there are; and the
    page's number, which is the last one's where the one asked for is past the end."""
    page = min(order.page, max(1, -(-len(rows) // order.size)))
    start = (page - 1) * order.size
    return {name: rows[start : start + order.size], "total": len(rows), "page": page}


def _shown_date(date: str) -> str:
    """A DICOM date, `20260102`, as `2026-01-02`, and anything else as it is."""
    if len(date) == 8 and date.isdigit():
        return f"{date[:4]}-{date[4:6]}-{date[6:]}"
    return date


def _has(typed: str, *values: str) -> bool:
    """Whether what was typed is part of one of the values."""
    wanted = typed.strip().casefold()
    return any(wanted in value.casefold() for value in values)


def _searched(study: dict[str, Any], search: Search) -> bool:
    return (
        _has(search.patient_name, study["patient_name"])
        and _has(search.patient_id, study["patient_id"])
        and _has(search.accession_number, study["accession_number"])
        and _has(search.modality, " ".join(study["modalities"]))
        and _has(search.date, study["study_date"], _shown_date(study["study_date"]))
    )


def _study(uid: str, rows: list[Row]) -> dict[str, Any]:
    return {
        "study_uid": uid,
        "patient_name": _first(rows, "PatientName"),
        "patient_id": _first(rows, "PatientID"),
        "accession_number": _first(rows, "AccessionNumber"),
        "study_date": _first(rows, "StudyDate"),
        "description": _first(rows, "StudyDescription"),
        "modalities": sorted({values["Modality"] for _, values in rows} - {""}),
        "series": len({values["SeriesInstanceUID"] for _, values in rows}),
        "instances": len(rows),
    }


def _series(uid: str, rows: list[Row]) -> dict[str, Any]:
    return {
        "series_uid": uid,
        "number": _first(rows, "SeriesNumber"),
        "modality": _first(rows, "Modality"),
        "description": _first(rows, "SeriesDescription"),
        "instances": len(rows),
    }


def instances_of(
    archive: FilesystemRepo | None, study_uid: str, series_uid: str | None = None
) -> list[Row]:
    """The instances of a study, or of one of its series."""
    wanted = {"StudyInstanceUID": study_uid}
    if series_uid is not None:
        wanted["SeriesInstanceUID"] = series_uid
    rows, _ = _listed(archive, **wanted)
    if not rows:
        what = "study" if series_uid is None else "series"
        raise DicomNotFoundError(f"there is no such {what} in the archive")
    return rows


def studies(
    archive: FilesystemRepo | None,
    order: Order = Order("study_date", descending=True),
    search: Search = Search(),
) -> dict[str, Any]:
    """A page of the studies found, how many studies there are in all, and how many files are left
    out."""
    rows, left_out = _listed(archive)
    every = [_study(uid, each) for uid, each in _grouped(rows, "StudyInstanceUID").items()]
    every.sort(key=lambda each: (each["patient_name"].casefold(), each["study_uid"]))
    found = [each for each in every if _searched(each, search)]
    return _cut(_sorted(found, order), order, "studies") | {
        "all": len(every),
        "left_out": left_out,
    }


def study(
    archive: FilesystemRepo | None, study_uid: str, order: Order = Order("number")
) -> dict[str, Any]:
    """A study and a page of its series."""
    rows = instances_of(archive, study_uid)
    found = [_series(uid, each) for uid, each in _grouped(rows, "SeriesInstanceUID").items()]
    found.sort(key=lambda each: each["series_uid"])
    return {"study": _study(study_uid, rows)} | _cut(_sorted(found, order), order, "series")


def series(
    archive: FilesystemRepo | None,
    study_uid: str,
    series_uid: str,
    order: Order = Order("number"),
) -> dict[str, Any]:
    """A series and a page of its instances."""
    rows = instances_of(archive, study_uid)
    of_series = [row for row in rows if row[1]["SeriesInstanceUID"] == series_uid]
    if not of_series:
        raise DicomNotFoundError("there is no such series in the archive")
    found = [
        {"instance_uid": values["SOPInstanceUID"], "number": values["InstanceNumber"]}
        for _, values in of_series
    ]
    found.sort(key=lambda each: each["instance_uid"])
    return {
        "study": _study(study_uid, rows),
        "series": _series(series_uid, of_series),
    } | _cut(_sorted(found, order), order, "instances")


def _element(element: "DataElement", depth: int) -> dict[str, Any]:
    """One element as text: a sequence with its items, binary as its size."""
    shown: dict[str, Any] = {"tag": str(element.tag), "name": element.name, "vr": str(element.VR)}
    value = element.value
    if element.VR == "SQ":
        shown["value"] = f"{len(value)} item(s)"
        if depth < _DEPTH_LIMIT:
            shown["items"] = [tags(item, depth + 1) for item in value[:_ITEM_LIMIT]]
    elif isinstance(value, bytes):
        shown["value"] = f"({len(value)} bytes)"
    else:
        # A value can decode to half a character, which no answer can carry.
        text = "\\".join(matching.values(value)).encode("utf-8", "replace").decode()
        shown["value"] = text if len(text) <= _TEXT_LIMIT else f"{text[:_TEXT_LIMIT]}…"
    return shown


def tags(dataset: "Dataset", depth: int = 0) -> list[dict[str, Any]]:
    """Every element of a data set, in order."""
    found = []
    for tag in sorted(dataset.keys()):
        try:
            found.append(_element(dataset[tag], depth))
        except Exception:  # noqa: BLE001 - decoded on first use, where one can fail in any way
            found.append({"tag": str(tag), "name": "", "vr": "", "value": "(can't be read)"})
    return found


def _lines(elements: list[dict[str, Any]], depth: int = 0) -> Iterator[dict[str, Any]]:
    """The elements one under another, with what a sequence holds set in under it."""
    for element in elements:
        yield {"depth": depth} | {name: each for name, each in element.items() if name != "items"}
        for number, item in enumerate(element.get("items", []), start=1):
            heading = {"tag": "", "name": f"Item {number}", "vr": "", "value": ""}
            yield {"depth": depth + 1} | heading
            yield from _lines(item, depth + 1)


def tag_lines(path: Path, order: Order = Order("tag")) -> dict[str, Any]:
    """A page of what an instance's file says, without reading its pixels. The elements are
    sorted, a sequence keeping what it holds under it, and a page counts lines."""
    dataset = files.read(path, headers_only=True)
    meta = getattr(dataset, "file_meta", None)
    elements = (tags(meta) if meta else []) + tags(dataset)
    return _cut(list(_lines(_sorted(elements, order))), order, "lines")


def frames_of(path: Path) -> int:
    """How many frames there are to draw, without reading the pixels: 0 for no image."""
    dataset = files.read(path, headers_only=True)
    if "Rows" not in dataset or "Columns" not in dataset:
        return 0
    try:
        return max(int(dataset.get("NumberOfFrames") or 1), 1)
    except Exception:  # noqa: BLE001 - drawing it says what is wrong
        return 1


class _Pieces:
    """What a zip is written into, to be handed on a piece at a time. It can't seek, so
    `zipfile` doesn't try to."""

    def __init__(self) -> None:
        self._pieces: list[bytes] = []

    def write(self, data: bytes) -> int:
        self._pieces.append(bytes(data))
        return len(data)

    def flush(self) -> None:
        pass

    def take(self) -> bytes:
        """What was written since the last time."""
        taken, self._pieces = b"".join(self._pieces), []
        return taken


def zipped(rows: Iterable[Row]) -> Iterator[bytes]:
    """A zip of instances, as `<series>/<instance>.dcm`, made a file at a time."""
    pieces = _Pieces()
    # Not stored as they are: a program reading such a zip as it arrives can't tell where each
    # file ends.
    with zipfile.ZipFile(pieces, "w", zipfile.ZIP_DEFLATED, compresslevel=1) as archive:
        for path, values in rows:
            try:
                with reading():
                    data = path.read_bytes()
            except FileNotFoundError:  # deleted or moved meanwhile
                continue
            archive.writestr(f"{values['SeriesInstanceUID']}/{values['SOPInstanceUID']}.dcm", data)
            yield pieces.take()
    yield pieces.take()


def remove(archive: FilesystemRepo, instance_uids: Iterable[str]) -> dict[str, int]:
    """Delete instances, and say how many went and how many couldn't."""
    removed = failed = 0
    missing = set()
    uids = list(instance_uids)
    held = archive.look(uids)
    for uid in uids:
        try:
            archive.delete(uid, held=held)
            removed += 1
        except DicomNotFoundError:
            missing.add(uid)
        except DicomError as error:
            failed += 1
            logger.warning("instance %s was not removed: %s", uid, error)
    # Gone already, unless a file that holds it is still listed: one added by hand under another
    # name, which can't be deleted.
    if missing:
        for uid in missing & {values["SOPInstanceUID"] for _, values in archive.rows()[0]}:
            failed += 1
            logger.warning("instance %s was not removed: its file is not named after it", uid)
    return {"removed": removed, "failed": failed}
