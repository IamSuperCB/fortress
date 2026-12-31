"""`/api/profiles`: the profiles and what each holds. Everything on `router` needs a session."""

from fastapi import APIRouter, Depends

from iamsupercb.fastapi.api.profiles import (
    config,
    dicom,
    home,
    informatics,
    notes,
    paths,
    vendors,
)
from iamsupercb.fastapi.auth.dependencies import no_store, require_auth, require_owner
from iamsupercb.profiles import profile_names

router = APIRouter(dependencies=[Depends(require_auth), Depends(no_store)])


@router.get("")
def profiles() -> dict[str, list[str]]:
    """The names of the profiles."""
    return {"names": profile_names()}


_owner_only = [Depends(require_owner)]
router.include_router(paths.router, prefix="/{profile}", dependencies=_owner_only)
router.include_router(config.router, prefix="/{profile}/config", dependencies=_owner_only)
router.include_router(notes.router, prefix="/{profile}/notes")
# Everyone signed in has these, as themselves; searching an archive is for the server's account.
router.include_router(informatics.router, prefix="/{profile}/informatics")
# Everyone signed in may see and switch the lights of a hub the profile has on.
router.include_router(home.router, prefix="/{profile}/home")
# Everyone signed in may use a vendor the profile has on, as themselves.
router.include_router(vendors.router, prefix="/{profile}/vendors")
# DICOM has no users, so where the app has several only the server's account may come.
router.include_router(dicom.router, prefix="/{profile}/dicom/archive", dependencies=_owner_only)
