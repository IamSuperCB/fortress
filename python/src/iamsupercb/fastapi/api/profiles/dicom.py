"""`/api/profiles/{profile}/dicom/archive`: what a profile's archive holds, to see, take away,
copy, move and delete. A list is answered a sorted page at a time. No answer holds a server
path."""

import contextlib
import dataclasses
import os
from collections.abc import Iterator
from pathlib import Path
from typing import Annotated, Any, BinaryIO, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from fastapi.responses import StreamingResponse
from pydantic import AfterValidator, BaseModel, ConfigDict, Field

from iamsupercb import paths
from iamsupercb.dicom.errors import DicomError, DicomStoreError
from iamsupercb.dicom.filter_options import query_from
from iamsupercb.dicom.render import render_png_file
from iamsupercb.dicom.repo import browse, files
from iamsupercb.dicom.repo.factory import (
    archive_dir,
    open_existing_repo,
    transfer_between_profiles,
)
from iamsupercb.dicom.repo.filesystem import FilesystemRepo, reading
from iamsupercb.fastapi.api.body import RequestBody
from iamsupercb.fastapi.api.dicom import answered
from iamsupercb.fastapi.api.profiles.scope import Profile, profile_folder
from iamsupercb.fastapi.auth.dependencies import Who
from iamsupercb.fastapi.auth.principal import Principal
from iamsupercb.log import get_logger

#: For patient data, on a response that is made here: the router's header does not reach one.
_PRIVATE = {"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"}
#: How much of a file is in memory while it is downloaded.
_PIECE = 1024 * 1024

logger = get_logger(__name__)
router = APIRouter()


def _checked(value: str) -> str:
    """Only digits and dots, so that no `*` in an address matches what it did not name."""
    if not files.is_uid(value):
        raise ValueError("not a UID")
    return value


Uid = Annotated[str, AfterValidator(_checked)]


def _opened(profile: Profile) -> FilesystemRepo | None:
    """The profile's archive, or None if it has none yet. Looking makes none."""
    return open_existing_repo(archive_dir(profile), within=paths.ephemeral_dir(profile).parent)


Archive = Annotated[FilesystemRepo | None, Depends(_opened)]


class Listing(BaseModel):
    """Which page of a list, and which way round it goes. Each list adds what it is sorted by."""

    model_config = ConfigDict(extra="forbid")

    descending: bool = False
    page: int = Field(1, ge=1)
    size: int = Field(25, ge=1, le=200)


Typed = Annotated[str, Field(max_length=200)]


class StudySearch(Listing, RequestBody):
    """The studies that have what is typed."""

    sort: Literal[
        "patient_name",
        "patient_id",
        "accession_number",
        "study_date",
        "description",
        "modalities",
        "series",
        "instances",
    ] = "study_date"
    descending: bool = True
    patient_name: Typed = ""
    patient_id: Typed = ""
    accession_number: Typed = ""
    modality: Typed = ""
    date: Typed = ""


class SeriesListing(Listing):
    sort: Literal["number", "modality", "description", "instances"] = "number"


class InstanceListing(Listing):
    sort: Literal["number", "instance_uid"] = "number"


class TagListing(Listing):
    sort: Literal["tag", "name", "vr", "value"] = "tag"


def _order(listing: StudySearch | SeriesListing | InstanceListing | TagListing) -> browse.Order:
    return browse.Order(listing.sort, listing.descending, listing.page, listing.size)


class Transfer(RequestBody):
    """A study, or one of its series, to copy or move to another profile."""

    destination: str
    study_uid: Uid
    series_uid: Uid | None = None
    move: bool = False
    overwrite: bool = False


def _file(archive: FilesystemRepo | None, instance_uid: str) -> Path:
    """The file of an instance."""
    if archive is None:
        raise HTTPException(404, "there is no such instance in the archive")
    with answered():
        return archive.path_of(instance_uid)


@contextlib.contextmanager
def _shown() -> Iterator[None]:
    """Answer for a file that can't be shown: gone, broken, or not an image that can be drawn."""
    try:
        yield
    except FileNotFoundError:
        raise HTTPException(404, "there is no such instance in the archive") from None
    except DicomStoreError:  # a fault of the server's own
        raise
    except DicomError as error:
        raise HTTPException(422, str(error)) from None


def _zip(rows: list[browse.Row], name: str) -> StreamingResponse:
    """Instances as one download, named by a UID and nothing about a patient."""
    disposition = {"Content-Disposition": f'attachment; filename="{name}.zip"'}
    return StreamingResponse(
        browse.zipped(rows), media_type="application/zip", headers=_PRIVATE | disposition
    )


def _delete(
    who: Principal, profile: str, archive: FilesystemRepo, instance_uids: list[str]
) -> dict[str, int]:
    """Delete instances and say who did."""
    done = browse.remove(archive, instance_uids)
    logger.info(
        "DICOM archive of profile %r: %d instance(s) deleted, %d failed, by %r (%s)",
        profile,
        done["removed"],
        done["failed"],
        who.display,
        who.method,
    )
    return done


def _uids(rows: list[browse.Row]) -> list[str]:
    return [values["SOPInstanceUID"] for _, values in rows]


@router.post("/studies/search")
def studies(archive: Archive, body: StudySearch) -> dict[str, Any]:
    """A page of the studies found, and how many files can't be listed. Asked with a body, so
    that no patient's name is in an address, where logs keep it."""
    search = browse.Search(
        patient_name=body.patient_name,
        patient_id=body.patient_id,
        accession_number=body.accession_number,
        modality=body.modality,
        date=body.date,
    )
    return browse.studies(archive, _order(body), search)


@router.get("/studies/{study_uid}")
def study(
    archive: Archive, study_uid: Uid, listing: Annotated[SeriesListing, Query()]
) -> dict[str, Any]:
    """A study and a page of its series."""
    with answered():
        return browse.study(archive, study_uid, _order(listing))


@router.get("/studies/{study_uid}/series/{series_uid}")
def series(
    archive: Archive,
    study_uid: Uid,
    series_uid: Uid,
    listing: Annotated[InstanceListing, Query()],
) -> dict[str, Any]:
    """A series and a page of its instances."""
    with answered():
        return browse.series(archive, study_uid, series_uid, _order(listing))


@router.get("/studies/{study_uid}/zip")
def download_study(archive: Archive, study_uid: Uid) -> StreamingResponse:
    """A study's files."""
    with answered():
        return _zip(browse.instances_of(archive, study_uid), study_uid)


@router.get("/studies/{study_uid}/series/{series_uid}/zip")
def download_series(archive: Archive, study_uid: Uid, series_uid: Uid) -> StreamingResponse:
    """A series' files."""
    with answered():
        return _zip(browse.instances_of(archive, study_uid, series_uid), series_uid)


@router.get("/instances/{instance_uid}")
def instance(archive: Archive, instance_uid: Uid) -> dict[str, int]:
    """How many frames of an instance can be drawn."""
    path = _file(archive, instance_uid)
    with _shown():
        return {"frames": browse.frames_of(path)}


@router.get("/instances/{instance_uid}/tags")
def instance_tags(
    archive: Archive, instance_uid: Uid, listing: Annotated[TagListing, Query()]
) -> dict[str, Any]:
    """A page of an instance's elements."""
    path = _file(archive, instance_uid)
    with _shown():
        return browse.tag_lines(path, _order(listing))


@router.get("/instances/{instance_uid}/image")
def image(archive: Archive, instance_uid: Uid, frame: Annotated[int, Query(ge=0)] = 0) -> Response:
    """A frame as a picture."""
    path = _file(archive, instance_uid)
    with _shown():
        picture = render_png_file(path, frame)
    return Response(picture, media_type="image/png", headers=_PRIVATE)


def _pieces(file: BinaryIO) -> Iterator[bytes]:
    """An open file a piece at a time, closed after the last."""
    with file:
        while piece := file.read(_PIECE):
            yield piece


@router.get("/instances/{instance_uid}/file")
def download_instance(archive: Archive, instance_uid: Uid) -> StreamingResponse:
    """An instance's file, as it is kept, sent a piece at a time."""
    path = _file(archive, instance_uid)
    # Opened here, so that one that is gone is still a `404`; and what is sent is this file, also
    # if the instance is stored again meanwhile.
    with _shown(), reading():
        file = path.open("rb")
    headers = {
        "Content-Disposition": f'attachment; filename="{instance_uid}.dcm"',
        "Content-Length": str(os.fstat(file.fileno()).st_size),
    }
    return StreamingResponse(
        _pieces(file), media_type="application/dicom", headers=_PRIVATE | headers
    )


@router.delete("/studies/{study_uid}")
def delete_study(who: Who, profile: Profile, archive: Archive, study_uid: Uid) -> dict[str, int]:
    """Delete a study."""
    with answered():
        rows = browse.instances_of(archive, study_uid)
    return _delete(who, profile, archive, _uids(rows))


@router.delete("/studies/{study_uid}/series/{series_uid}")
def delete_series(
    who: Who, profile: Profile, archive: Archive, study_uid: Uid, series_uid: Uid
) -> dict[str, int]:
    """Delete a series."""
    with answered():
        rows = browse.instances_of(archive, study_uid, series_uid)
    return _delete(who, profile, archive, _uids(rows))


@router.delete("/instances/{instance_uid}")
def delete_instance(
    who: Who, profile: Profile, archive: Archive, instance_uid: Uid
) -> dict[str, int]:
    """Delete an instance."""
    _file(archive, instance_uid)  # to say when there is none
    return _delete(who, profile, archive, [instance_uid])


@router.post("/transfer")
def transfer(who: Who, profile: Profile, body: Transfer) -> dict[str, int]:
    """Copy or move a study or a series into another profile's archive."""
    destination = profile_folder(body.destination)
    query = query_from({"StudyInstanceUID": body.study_uid, "SeriesInstanceUID": body.series_uid})
    with answered():
        done = transfer_between_profiles(
            profile, destination, query, move=body.move, overwrite=body.overwrite
        )
    if not done.copied + done.skipped + done.failed:
        raise HTTPException(404, "there is nothing there in the archive")
    logger.info(
        "DICOM archive of profile %r: %s to %r (%s), by %r (%s)",
        profile,
        "moved" if body.move else "copied",
        destination,
        done,
        who.display,
        who.method,
    )
    return dataclasses.asdict(done)
