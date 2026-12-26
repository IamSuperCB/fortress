"""`/api/profiles`: the profiles and what each holds. Everything here needs a session."""

from fastapi import APIRouter, Depends

from iamsupercb.fastapi.api.profiles import config, notes, paths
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
