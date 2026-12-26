"""`GET /api/core/settings`."""

from typing import Any

from fastapi import APIRouter, Request

from iamsupercb.config import redact_sensitive_values

router = APIRouter()


@router.get("/settings")
def settings(request: Request) -> dict[str, Any]:
    """What this server loaded when it started, with its secrets replaced."""
    return {
        "fastapi": redact_sensitive_values(request.app.state.settings),
        "fastapi_auth": redact_sensitive_values(request.app.state.idp.settings),
    }
