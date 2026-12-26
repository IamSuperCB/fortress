"""`GET /api/core/paths`."""

from fastapi import APIRouter

from iamsupercb import paths as library_paths

router = APIRouter()


@router.get("/paths")
def paths() -> dict[str, str]:
    """Where the app keeps its data."""
    dirs = library_paths.core_dirs()
    return {
        "app_root": str(library_paths.app_root()),
        "config_dir": str(dirs.config),
        "ephemeral_dir": str(dirs.ephemeral),
    }
