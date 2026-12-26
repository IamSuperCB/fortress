"""`GET /api/core/osinfo`."""

from fastapi import APIRouter

from iamsupercb.osinfo import OSInfo, current

router = APIRouter()


@router.get("/osinfo")
def osinfo() -> OSInfo:
    """The system the server runs on."""
    return current()
