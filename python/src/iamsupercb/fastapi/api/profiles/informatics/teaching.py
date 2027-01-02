"""`/api/profiles/{profile}/informatics/teaching`: the profile's teaching files.

Everyone signed in reads them all; only a file's author (who is signed in, never something in the
request) changes it, and the server's account may also delete it. The log says who changed which
file and case, by id: no names, titles or identifiers.
"""

import contextlib
from collections.abc import Iterator
from datetime import datetime

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from iamsupercb.fastapi.api.body import RequestBody
from iamsupercb.fastapi.api.profiles.scope import Profile
from iamsupercb.fastapi.auth.dependencies import Who, acts_as_owner
from iamsupercb.fastapi.auth.principal import Principal
from iamsupercb.informatics import teaching
from iamsupercb.informatics.teaching import (
    Case,
    CaseFields,
    TeachingError,
    TeachingExistsError,
    TeachingFile,
    TeachingForbiddenError,
    TeachingNotFoundError,
    TeachingStorageError,
)
from iamsupercb.log import get_logger

logger = get_logger(__name__)
router = APIRouter()


@contextlib.contextmanager
def _answered() -> Iterator[None]:
    """Answer what was refused with its status."""
    try:
        yield
    except TeachingStorageError:
        raise  # the server's own data: the app logs it and answers `500`
    except TeachingForbiddenError as error:
        raise HTTPException(403, str(error)) from None
    except TeachingNotFoundError as error:
        raise HTTPException(404, str(error)) from None
    except TeachingExistsError as error:
        raise HTTPException(409, str(error)) from None
    except TeachingError as error:
        raise HTTPException(422, str(error)) from None


class NewTeachingFile(RequestBody):
    """The name of a teaching file to make."""

    name: str


class CaseBody(CaseFields, RequestBody):
    """A case as its author gives it: a title, a patient and/or an accession, and the write-up."""

    #: Room for more than a case keeps, so that the refusal of those names that limit. A list
    #: without one is checked item by item, with a problem for each that is wrong.
    tags: list[str] = Field([], max_length=100)


class TeachingFileView(BaseModel):
    """A teaching file as a caller sees it: who wrote it, and whether that is them."""

    id: str
    name: str
    author: str
    #: Only the author may change it.
    mine: bool
    #: Whether the caller may delete it: the author, or the server's account.
    deletable: bool
    created: datetime
    cases: list[Case]


class TeachingLibrary(BaseModel):
    """Every teaching file of the profile, and how many could not be read."""

    files: list[TeachingFileView]
    unreadable: int


class TeachingOptions(BaseModel):
    """What the pick-list fields of a case may hold."""

    modality: list[str]
    body_region: list[str]
    subspecialty: list[str]
    difficulty: list[str]
    confirmed_by: list[str]


def _view(document: TeachingFile, who: Principal, request: Request) -> TeachingFileView:
    # Who owns it is a sign-in identity, which stays on the server.
    mine = document.owner == who.subject
    return TeachingFileView(
        **document.model_dump(exclude={"owner"}),
        mine=mine,
        deletable=mine or acts_as_owner(request, who),
    )


@router.get("")
def list_teaching_files(profile: Profile, who: Who, request: Request) -> TeachingLibrary:
    """Every teaching file of the profile, with its cases."""
    with _answered():
        files, unreadable = teaching.list_files(profile)
    return TeachingLibrary(
        files=[_view(document, who, request) for document in files], unreadable=unreadable
    )


@router.get("/options")
def teaching_options() -> TeachingOptions:
    """The choices of the pick-list fields."""
    return TeachingOptions(**teaching.CHOICES)


@router.post("", status_code=201)
def create_teaching_file(
    profile: Profile, body: NewTeachingFile, who: Who, request: Request
) -> TeachingFileView:
    """Make an empty teaching file of the caller's; a name already in use is a 409."""
    with _answered():
        created = teaching.create_file(who.subject, who.display, body.name, profile)
    logger.info("Teaching file %s created by %s", created.id, who.subject)
    return _view(created, who, request)


@router.delete("/{file_id}", status_code=204)
def delete_teaching_file(profile: Profile, file_id: str, who: Who, request: Request) -> None:
    """Delete a teaching file the caller wrote; the server's account may delete any."""
    any_owner = acts_as_owner(request, who)
    with _answered():
        teaching.delete_file(who.subject, file_id, profile, any_owner=any_owner)
    logger.info("Teaching file %s deleted by %s", file_id, who.subject)


@router.post("/{file_id}/cases", status_code=201)
def add_case(profile: Profile, file_id: str, body: CaseBody, who: Who) -> Case:
    """Add a case to a teaching file the caller wrote."""
    with _answered():
        case = teaching.add_case(who.subject, file_id, body, profile)
    logger.info("Case %s added to teaching file %s by %s", case.id, file_id, who.subject)
    return case


@router.put("/{file_id}/cases/{case_id}")
def update_case(profile: Profile, file_id: str, case_id: str, body: CaseBody, who: Who) -> Case:
    """Replace what a case of the caller's says."""
    with _answered():
        case = teaching.update_case(who.subject, file_id, case_id, body, profile)
    logger.info("Case %s changed in teaching file %s by %s", case_id, file_id, who.subject)
    return case


@router.delete("/{file_id}/cases/{case_id}", status_code=204)
def remove_case(profile: Profile, file_id: str, case_id: str, who: Who) -> None:
    """Remove a case from a teaching file the caller wrote."""
    with _answered():
        teaching.remove_case(who.subject, file_id, case_id, profile)
    logger.info("Case %s removed from teaching file %s by %s", case_id, file_id, who.subject)
