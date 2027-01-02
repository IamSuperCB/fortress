"""`/api/profiles/{profile}/informatics/worklists`: the caller's own worklists.

The owner is always who is signed in, never something in the request, so another user's list is
simply not found. The log says who changed which list, by id: no names and no identifiers.
"""

import contextlib
from collections.abc import Iterator

from fastapi import APIRouter, HTTPException, Request

from iamsupercb.fastapi.api.body import RequestBody
from iamsupercb.fastapi.api.profiles.pacs import pacs_user
from iamsupercb.fastapi.api.profiles.scope import Profile
from iamsupercb.fastapi.auth.dependencies import Who
from iamsupercb.informatics import worklists
from iamsupercb.informatics.worklists import (
    Study,
    Worklist,
    WorklistError,
    WorklistExistsError,
    WorklistNotFoundError,
    WorklistStorageError,
)
from iamsupercb.log import get_logger

logger = get_logger(__name__)
router = APIRouter()


@contextlib.contextmanager
def _answered() -> Iterator[None]:
    """Answer what was refused with its status."""
    try:
        yield
    except WorklistStorageError:
        raise  # the server's own data: the app logs it and answers `500`
    except WorklistNotFoundError as error:
        raise HTTPException(404, str(error)) from None
    except WorklistExistsError as error:
        raise HTTPException(409, str(error)) from None
    except WorklistError as error:
        raise HTTPException(422, str(error)) from None


class NewWorklist(RequestBody):
    """The name of a worklist to make."""

    name: str


class NewStudy(RequestBody):
    """A study to add: a patient and/or an accession, as for a launch."""

    patient_id: str | None = None
    mrn_integration_id: str | None = None
    accession_number: str | None = None
    acc_no_integration_id: str | None = None
    user_id: str | None = None


@router.get("")
def list_worklists(profile: Profile, who: Who) -> list[Worklist]:
    """The caller's worklists, with their studies."""
    with _answered():
        return worklists.list_worklists(who.subject, profile)


@router.post("", status_code=201)
def create_worklist(profile: Profile, body: NewWorklist, who: Who) -> Worklist:
    """Make an empty list; a name the caller already uses is a 409."""
    with _answered():
        created = worklists.create_worklist(who.subject, body.name, profile)
    logger.info("Worklist %s created by %s", created.id, who.subject)
    return created


@router.delete("/{worklist_id}", status_code=204)
def delete_worklist(profile: Profile, worklist_id: str, who: Who) -> None:
    """Delete one of the caller's lists."""
    with _answered():
        worklists.delete_worklist(who.subject, worklist_id, profile)
    logger.info("Worklist %s deleted by %s", worklist_id, who.subject)


@router.post("/{worklist_id}/studies", status_code=201)
def add_study(
    profile: Profile, worklist_id: str, body: NewStudy, who: Who, request: Request
) -> Study:
    """Add a study to one of the caller's lists. A PACS user it names must be one the caller
    may be; left out, the study is launched as whoever launches it."""
    if (body.user_id or "").strip():
        pacs_user(request, who, body.user_id)
    with _answered():
        study = worklists.add_study(who.subject, worklist_id, profile, **body.model_dump())
    # A study that was added has the list's own id, so the address can be trusted in a log.
    logger.info("Study %s added to worklist %s by %s", study.id, worklist_id, who.subject)
    return study


@router.delete("/{worklist_id}/studies/{study_id}", status_code=204)
def remove_study(profile: Profile, worklist_id: str, study_id: str, who: Who) -> None:
    """Remove a study from one of the caller's lists."""
    with _answered():
        worklists.remove_study(who.subject, worklist_id, study_id, profile)
    logger.info("Study %s removed from worklist %s by %s", study_id, worklist_id, who.subject)
