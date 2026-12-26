"""`GET /api/profiles/{profile}/paths`."""

from fastapi import APIRouter

from iamsupercb import paths as library_paths
from iamsupercb.fastapi.api.profiles.scope import Profile

router = APIRouter()


@router.get("/paths")
def paths(profile: Profile) -> dict[str, str]:
    """Where the profile keeps its data."""
    dirs = library_paths.profile_dirs(profile)
    return {"config_dir": str(dirs.config), "ephemeral_dir": str(dirs.ephemeral)}
