"""`/api/profiles/{profile}/notes`: one profile's notes."""

from typing import Annotated

from fastapi import Depends

from iamsupercb.fastapi.api.notes import note_routes, user_of
from iamsupercb.fastapi.api.profiles.scope import Profile
from iamsupercb.notes.locations import profile_location
from iamsupercb.notes.store import Notes, User


def _opened(profile: Profile, user: Annotated[User, Depends(user_of)]) -> Notes:
    """One profile's notes."""
    return Notes(profile_location(profile), user)


router = note_routes(_opened)
