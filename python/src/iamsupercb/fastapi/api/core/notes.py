"""`/api/core/notes`: the core's notes and the registered folders."""

from dataclasses import dataclass
from typing import Annotated

from fastapi import APIRouter, Depends

from iamsupercb.errors import NoteError, NoteNotFoundError
from iamsupercb.fastapi.api.notes import note_routes, user_of
from iamsupercb.log import get_logger
from iamsupercb.notes.locations import (
    CORE_ID,
    Location,
    core_location,
    external_location,
    external_names,
)
from iamsupercb.notes.store import Notes, User

logger = get_logger(__name__)
router = APIRouter()


@dataclass
class LocationBody:
    """A place notes are kept."""

    id: str
    writeable: bool
    has_visibility: bool


def _body_of(location: Location) -> LocationBody:
    """A location without its folders."""
    return LocationBody(location.id, location.writeable, location.private_root is not None)


@router.get("")
def locations() -> dict[str, list[LocationBody]]:
    """The core and the registered folders."""
    found = [_body_of(core_location())]
    for name in external_names():
        try:
            found.append(_body_of(external_location(name)))
        except NoteError:  # its folder has gone, or is no longer allowed
            logger.warning("notes location external:%s is not available", name)
    return {"locations": found}


def _opened(location: str, user: Annotated[User, Depends(user_of)]) -> Notes:
    """The core's notes or a registered folder's."""
    if location == CORE_ID:
        return Notes(core_location(), user)
    kind, _, name = location.partition(":")
    if kind == "external":
        return Notes(external_location(name), user)
    raise NoteNotFoundError(f"there is no notes location {location}")


router.include_router(note_routes(_opened), prefix="/{location}")
