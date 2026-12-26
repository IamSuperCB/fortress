"""The profile named in an address."""

from typing import Annotated

from fastapi import Depends, HTTPException

from iamsupercb import paths, profiles
from iamsupercb.errors import ProfileError


def profile_folder(profile: str) -> str:
    """The folder of an existing profile."""
    if not paths.is_name(profile):
        raise HTTPException(422, "Invalid profile name.")
    try:
        return profiles.resolve(profile)
    except ProfileError:
        raise HTTPException(404, "No such profile.") from None


Profile = Annotated[str, Depends(profile_folder)]
