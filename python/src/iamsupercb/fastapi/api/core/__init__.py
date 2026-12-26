"""`/api/core`: what the app has once."""

from fastapi import APIRouter

from iamsupercb.fastapi.api.core import auth, health

router = APIRouter()
router.include_router(health.router)
router.include_router(auth.router, prefix="/auth")
