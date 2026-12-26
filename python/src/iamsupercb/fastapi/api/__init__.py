"""Everything under `/api`. The files mirror the addresses."""

from fastapi import APIRouter

from iamsupercb.fastapi.api import core, profiles

router = APIRouter()
router.include_router(core.router, prefix="/core")
router.include_router(profiles.router, prefix="/profiles")
