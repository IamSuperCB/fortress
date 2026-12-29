"""Everything under `/api`. The files mirror the addresses."""

from fastapi import APIRouter

from iamsupercb.fastapi.api import core, profiles
from iamsupercb.fastapi.api.profiles import vendors

router = APIRouter()
router.include_router(core.router, prefix="/core")
router.include_router(profiles.router, prefix="/profiles")
# Outside the routes above, which all need a session: the few of a profile's that don't.
router.include_router(vendors.open_router, prefix="/profiles")
