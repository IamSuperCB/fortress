"""`/api/profiles/{profile}/informatics/studies`: searching the archive, and retrieving from it
into the profile's own.

Both are for the server's account only, as the profile's archive is: DICOM has no access control by
user, so a search sees all that the archive lets this app see. Both are asked with a body, so that
no patient's name is in an address, where logs keep it.
"""

import contextlib
from collections.abc import Iterator

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field

from iamsupercb.dicom.errors import DicomConflictError, DicomError, InvalidValueError
from iamsupercb.dicom.scp.service import ScpState
from iamsupercb.fastapi.api.dicom import answered
from iamsupercb.fastapi.api.profiles.scope import Profile
from iamsupercb.fastapi.api.profiles.vendors.common import Who, readable_settings
from iamsupercb.fastapi.auth.dependencies import require_owner
from iamsupercb.informatics.query import Found, Retrieved, retrieve, search
from iamsupercb.informatics.settings import InformaticsSettings
from iamsupercb.log import get_logger

logger = get_logger(__name__)
router = APIRouter(dependencies=[Depends(require_owner)])


class Search(BaseModel):
    """What to search for: at least one of these."""

    model_config = ConfigDict(extra="forbid")

    patient_id: str = Field("", max_length=200)
    patient_name: str = Field("", max_length=200)
    accession_number: str = Field("", max_length=200)
    #: `YYYYMMDD`, or a range: `20260101-20260131`, `20260101-` or `-20260131`.
    study_date: str = Field("", max_length=32)
    modality: str = Field("", max_length=200)


class Wanted(BaseModel):
    """The study to retrieve."""

    model_config = ConfigDict(extra="forbid")

    study_uid: str = Field(max_length=64)


@contextlib.contextmanager
def _asking() -> Iterator[None]:
    """Answer what was refused with its status, and `502` for what the archive would not or could
    not do. No message holds a value."""
    with readable_settings(), answered():
        try:
            yield
        except (InvalidValueError, DicomConflictError):
            raise  # for `answered`
        except DicomError as error:
            raise HTTPException(502, str(error)) from None


def _listening(request: Request) -> None:
    """Refuse at once when this server's listener is not there to be sent to."""
    service = request.app.state.scp
    service.tend()  # as the document is now
    found = service.status()
    if found.state == ScpState.RUNNING:
        return
    why = f" ({found.detail})" if found.detail else ""
    raise HTTPException(
        409,
        "This server's DICOM listener is not running, so the archive can't send the study here. "
        f"Turn it on under DICOM, SCP.{why}",
    )


@router.post("/search")
def search_studies(profile: Profile, who: Who, body: Search) -> Found:
    """The studies the archive has that match, newest first."""
    with _asking():
        found = search(InformaticsSettings.load(profile), **body.model_dump())
    logger.info(
        "Archive of profile %s searched by %s: %d studies",
        profile,
        who.subject,
        len(found.studies),
    )
    return found


@router.post("/retrieve")
def retrieve_study(profile: Profile, who: Who, body: Wanted, request: Request) -> Retrieved:
    """Have the archive send a study to this server, into the profile's archive, and answer when
    it says it has finished."""
    with _asking():
        settings = InformaticsSettings.load(profile)
        _listening(request)
        done = retrieve(settings, body.study_uid, profile)
    logger.info(
        "Archive of profile %s: a study retrieved for %s: sent=%d failed=%d warning=%d",
        profile,
        who.subject,
        done.sent,
        done.failed,
        done.warning,
    )
    return done
