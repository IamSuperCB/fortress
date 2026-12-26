"""`/api/core`: what the app has once. Only health and signing in need no session."""

from fastapi import APIRouter, Depends

from iamsupercb.fastapi.api.core import (
    auth,
    config,
    dicom,
    health,
    notes,
    osinfo,
    paths,
    settings,
)
from iamsupercb.fastapi.auth.dependencies import no_store, require_auth, require_owner

_signed_in = [Depends(require_auth), Depends(no_store)]
_owner_only = [Depends(require_owner), Depends(no_store)]

router = APIRouter()
router.include_router(health.router)
router.include_router(auth.router, prefix="/auth")
router.include_router(osinfo.router, dependencies=_signed_in)
router.include_router(settings.router, dependencies=_owner_only)
router.include_router(paths.router, dependencies=_owner_only)
router.include_router(config.router, prefix="/config", dependencies=_owner_only)
router.include_router(notes.router, prefix="/notes", dependencies=_signed_in)
# DICOM has no users, so where the app has several only the server's account may come.
router.include_router(dicom.router, prefix="/dicom", dependencies=_owner_only)
