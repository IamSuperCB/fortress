"""`/api/profiles/{profile}/vendors`: the vendors a profile has switched on, and each one's
routes."""

from fastapi import APIRouter, Request
from pydantic import BaseModel

from iamsupercb.fastapi.api.profiles.scope import Profile
from iamsupercb.fastapi.api.profiles.vendors import lutron, philips, sectra
from iamsupercb.fastapi.api.profiles.vendors.common import Who, readable_settings
from iamsupercb.fastapi.auth.dependencies import acts_as_owner
from iamsupercb.vendors.registry import enabled_vendors

router = APIRouter()
router.include_router(lutron.router, prefix=f"/{lutron.VENDOR}/caseta")
router.include_router(philips.router, prefix=f"/{philips.VENDOR}/hue")
router.include_router(sectra.router, prefix=f"/{sectra.VENDOR}")

#: The routes that need no session, to be mounted outside what asks for one.
open_router = APIRouter()
open_router.include_router(sectra.unseal_router, prefix=f"/{{profile}}/vendors/{sectra.VENDOR}")


class Vendors(BaseModel):
    """What a profile offers, and whether the caller is its owner."""

    enabled: list[str]
    #: Whether the caller may launch as any PACS user.
    owner: bool


@router.get("")
def vendors(profile: Profile, who: Who, request: Request) -> Vendors:
    """The vendors the profile has switched on."""
    with readable_settings():
        enabled = enabled_vendors(profile)
    return Vendors(enabled=enabled, owner=acts_as_owner(request, who))
