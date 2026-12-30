"""`/api/profiles/{profile}/informatics`: the profile's worklists and teaching files, and the
archive its `informatics` document names, which is searched and retrieved from.

Every profile has these, and everyone signed in may use them as themselves; searching and
retrieving are for the server's account only.
"""

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from iamsupercb.dicom.connection import Reach, check_connection
from iamsupercb.fastapi.api.profiles.informatics import studies, teaching, worklists
from iamsupercb.fastapi.api.profiles.scope import Profile, profile_folder
from iamsupercb.fastapi.api.profiles.vendors.common import readable_settings
from iamsupercb.informatics.settings import InformaticsSettings

# The profile must be there, also for a route that asks nothing of it.
router = APIRouter(dependencies=[Depends(profile_folder)])
router.include_router(worklists.router, prefix="/worklists")
router.include_router(teaching.router, prefix="/teaching")
router.include_router(studies.router, prefix="/studies")


class Connection(BaseModel):
    """Where the archive is and who calls whom."""

    host: str
    port: int
    ae_title: str
    remote_ae: str
    timeout: int
    move_destination: str
    issuer_of_patient_id: str


def _settings(profile: str) -> InformaticsSettings:
    """The profile's settings, creating the document the first time."""
    with readable_settings():
        return InformaticsSettings.load(profile)


@router.get("/settings")
def settings(profile: Profile) -> Connection:
    """The connection settings of the profile."""
    return Connection(**_settings(profile).model_dump())


@router.get("/status")
def status(profile: Profile) -> Reach:
    """C-ECHO the archive and say whether it answered."""
    return check_connection(_settings(profile))
