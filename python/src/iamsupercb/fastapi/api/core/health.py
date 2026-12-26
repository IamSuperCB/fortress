"""`GET /api/core/health`."""

from fastapi import APIRouter, Request

from iamsupercb import __version__

router = APIRouter()


@router.get("/health")
def health(request: Request) -> dict[str, str]:
    """That the server is up, and which app and version it is."""
    return {"status": "ok", "version": __version__, "app": request.app.title}
