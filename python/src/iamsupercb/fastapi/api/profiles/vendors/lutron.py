"""`/api/profiles/{profile}/vendors/lutron/caseta`: what the profile's Caséta hub is set to, and
whether it answers. Its rooms and lights are Home Automation's, under `home`.
"""

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from iamsupercb.fastapi.api.profiles.scope import Profile, readable_settings
from iamsupercb.fastapi.api.profiles.vendors.common import only_if_enabled
from iamsupercb.vendors.base import VendorStatus
from iamsupercb.vendors.lutron.caseta.bridge import check_hub
from iamsupercb.vendors.lutron.caseta.settings import CasetaSettings

VENDOR = CasetaSettings.vendor

router = APIRouter(dependencies=[Depends(only_if_enabled(VENDOR))])


class HubConnection(BaseModel):
    """Where the hub is and whether it has been paired with. Nothing of the key."""

    vendor: str
    host: str
    port: int
    timeout: int
    paired: bool


def _settings(profile: str) -> CasetaSettings:
    """The profile's settings, creating the document the first time."""
    with readable_settings():
        return CasetaSettings.load(profile)


@router.get("/settings")
def caseta_settings(profile: Profile) -> HubConnection:
    """The connection settings of the profile."""
    found = _settings(profile)
    shown = found.model_dump(include={"host", "port", "timeout"})
    return HubConnection(vendor=VENDOR, paired=found.paired, **shown)


@router.get("/status")
def caseta_status(profile: Profile) -> VendorStatus:
    """Ask the paired hub and say whether it answered."""
    return check_hub(_settings(profile))
