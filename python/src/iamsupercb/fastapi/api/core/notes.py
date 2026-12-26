"""`/api/core/notes`: the core's notes, and the registered folders, which in an app for several
users are the server account's alone."""

from dataclasses import dataclass
from typing import Annotated

from fastapi import APIRouter, Depends, Request

from iamsupercb.errors import NoteError, NoteNotFoundError
from iamsupercb.fastapi.api.notes import note_routes, user_of
from iamsupercb.fastapi.auth.dependencies import acts_as_owner, require_auth, require_owner
from iamsupercb.fastapi.auth.principal import Principal
from iamsupercb.log import get_logger
from iamsupercb.notes.locations import (
    CORE_ID,
    Location,
    core_location,
    external_location,
    external_names,
)
from iamsupercb.notes.store import Notes

logger = get_logger(__name__)
router = APIRouter()

Who = Annotated[Principal, Depends(require_auth)]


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
def locations(request: Request, who: Who) -> dict[str, list[LocationBody]]:
    """The core, and the registered folders for whoever may use them."""
    found = [_body_of(core_location())]
    for name in external_names() if acts_as_owner(request, who) else []:
        try:
            found.append(_body_of(external_location(name)))
        except NoteError:  # its folder has gone, or is no longer allowed
            logger.warning("notes location external:%s is not available", name)
    return {"locations": found}


def _opened(request: Request, location: str, who: Who) -> Notes:
    """The core's notes or a registered folder's."""
    if location == CORE_ID:
        return Notes(core_location(), user_of(who))
    kind, _, name = location.partition(":")
    if kind == "external":
        # Before the name is looked up, so that a refusal doesn't say which names there are.
        require_owner(request, who)
        return Notes(external_location(name), user_of(who))
    raise NoteNotFoundError(f"there is no notes location {location}")


router.include_router(note_routes(_opened), prefix="/{location}")
