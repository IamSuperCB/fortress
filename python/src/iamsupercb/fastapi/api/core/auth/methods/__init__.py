"""`/api/core/auth/methods`: the ways of signing in."""

from fastapi import APIRouter

from iamsupercb.fastapi.api.core.auth.methods import ed25519, msal, os_user
from iamsupercb.fastapi.auth.dependencies import Idp
from iamsupercb.fastapi.auth.principal import MethodInfo

router = APIRouter()


@router.get("")
def methods(idp: Idp) -> list[MethodInfo]:
    """Which ways of signing in there are, for the sign-in page."""
    return idp.methods()


router.include_router(os_user.router, prefix="/os_user")
router.include_router(ed25519.router, prefix="/ed25519")
router.include_router(msal.router, prefix="/msal")
