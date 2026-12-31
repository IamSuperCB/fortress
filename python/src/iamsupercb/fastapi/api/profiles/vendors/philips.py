"""`/api/profiles/{profile}/vendors/philips/hue`: what the profile's Hue bridge is set to, and
whether it answers. Its rooms and lights are Home Automation's, under `home`.
"""

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from iamsupercb.fastapi.api.profiles.scope import Profile
from iamsupercb.fastapi.api.profiles.vendors.common import only_if_enabled, readable_settings
from iamsupercb.vendors.base import VendorStatus
from iamsupercb.vendors.philips.hue.bridge import check_bridge
from iamsupercb.vendors.philips.hue.settings import HueSettings

VENDOR = HueSettings.vendor

router = APIRouter(dependencies=[Depends(only_if_enabled(VENDOR))])


class Connection(BaseModel):
    """Where the bridge is and whether it has been paired with. Nothing of the key."""

    vendor: str
    host: str
    port: int
    timeout: int
    bridge_id: str
    paired: bool


def _settings(profile: str) -> HueSettings:
    """The profile's settings, creating the document the first time."""
    with readable_settings():
        return HueSettings.load(profile)


@router.get("/settings")
def hue_settings(profile: Profile) -> Connection:
    """The connection settings of the profile."""
    found = _settings(profile)
    shown = found.model_dump(include={"host", "port", "timeout", "bridge_id"})
    return Connection(vendor=VENDOR, paired=found.paired, **shown)


@router.get("/status")
def hue_status(profile: Profile) -> VendorStatus:
    """Ask the paired bridge and say whether it answered."""
    return check_bridge(_settings(profile))
