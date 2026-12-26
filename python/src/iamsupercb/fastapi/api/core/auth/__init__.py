"""`/api/core/auth`: signing in and out."""

from fastapi import APIRouter, Depends

from iamsupercb.fastapi.api.core.auth import methods, principal, tokens
from iamsupercb.fastapi.auth.dependencies import no_store

router = APIRouter(dependencies=[Depends(no_store)])
router.include_router(methods.router, prefix="/methods")
router.include_router(tokens.router, prefix="/tokens")
router.include_router(principal.router)
