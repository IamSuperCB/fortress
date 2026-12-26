"""`GET /api/core/auth/principal`."""

from typing import Annotated

from fastapi import APIRouter, Depends

from iamsupercb.fastapi.auth.dependencies import require_auth
from iamsupercb.fastapi.auth.principal import Principal

router = APIRouter()


@router.get("/principal")
def principal(who: Annotated[Principal, Depends(require_auth)]) -> dict[str, str]:
    """Who is signed in."""
    return {"subject": who.subject, "method": who.method, "display": who.display}
