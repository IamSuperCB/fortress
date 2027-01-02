"""The profile named in an address, and reading what it has set."""

import contextlib
from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, HTTPException

from iamsupercb import paths, profiles
from iamsupercb.errors import ConfigInvalidError, ProfileError


def profile_folder(profile: str) -> str:
    """The folder of an existing profile."""
    if not paths.is_name(profile):
        raise HTTPException(422, "Invalid profile name.")
    try:
        return profiles.resolve(profile)
    except ProfileError:
        raise HTTPException(404, "No such profile.") from None


Profile = Annotated[str, Depends(profile_folder)]


@contextlib.contextmanager
def readable_settings() -> Iterator[None]:
    """Say which document can't be used; the message holds no value and no path."""
    try:
        yield
    except ConfigInvalidError as error:
        raise HTTPException(422, str(error)) from None
