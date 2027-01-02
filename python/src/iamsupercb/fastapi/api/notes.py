"""Note routes, the same for every location, and how their failures are answered."""

from collections.abc import Callable, Coroutine
from dataclasses import dataclass
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute

from iamsupercb.errors import (
    NoteConflictError,
    NoteError,
    NoteExistsError,
    NoteForbiddenError,
    NoteLockedError,
    NoteNotFoundError,
    NoteTooLargeError,
    NoteTypeError,
)
from iamsupercb.fastapi.api.body import RequestBody
from iamsupercb.fastapi.auth.dependencies import require_auth, signed_in
from iamsupercb.fastapi.auth.principal import Principal
from iamsupercb.fastapi.limits import MAX_IMAGE_BODY_BYTES, MAX_NOTE_BODY_BYTES
from iamsupercb.notes.store import Note, NoteInfo, Notes, User

_STATUSES: tuple[tuple[type[NoteError], int], ...] = (
    (NoteForbiddenError, 403),
    (NoteNotFoundError, 404),
    (NoteExistsError, 409),
    (NoteConflictError, 409),
    (NoteTooLargeError, 413),
    (NoteTypeError, 415),
    (NoteLockedError, 423),
)
# A picture is what it says it is, and is not kept by anything on the way.
_IMAGE_HEADERS = {"X-Content-Type-Options": "nosniff", "Cache-Control": "private, no-store"}


def note_error(request: Request, error: NoteError) -> JSONResponse:
    """A note failure as its status."""
    status = next((code for kind, code in _STATUSES if isinstance(error, kind)), 422)
    return JSONResponse({"detail": str(error)}, status_code=status)


class NewNote(RequestBody):
    """A note to make."""

    path: str
    content: str = ""
    visibility: str | None = None


class ChangedNote(RequestBody):
    """A note's new content, and the revision it was made from."""

    content: str
    revision: str


class NotePlace(RequestBody):
    """Which note."""

    path: str
    visibility: str | None = None


class NewVisibility(RequestBody):
    """Who should see a note."""

    path: str
    visibility: str


@dataclass
class Listing:
    """The notes of a location."""

    notes: list[NoteInfo]
    truncated: bool
    writeable: bool
    has_visibility: bool


@dataclass
class Picture:
    """A picture that was added."""

    link: str
    path: str


def user_of(who: Annotated[Principal, Depends(require_auth)]) -> User:
    """A signed-in principal as the notes know it."""
    return User(who.subject, who.display)


class _SignedInFirst(APIRoute):
    """A route that refuses a caller who is not signed in before the body is read.

    FastAPI reads and parses a body before it runs any dependency, and a note's may be 6 MiB,
    which costs many times that in memory.
    """

    def get_route_handler(self) -> Callable[[Request], Coroutine[Any, Any, Response]]:
        """The usual handler, behind the check."""
        handle = super().get_route_handler()

        async def checked(request: Request) -> Response:
            await signed_in(request)
            return await handle(request)

        return checked


async def _sent(request: Request) -> bytes:
    """The request's body as it was sent."""
    return await request.body()


def note_routes(opened: Callable[..., Notes]) -> APIRouter:
    """The routes of the location `opened` gives, for whoever is asking."""
    router = APIRouter(route_class=_SignedInFirst)
    Opened = Annotated[Notes, Depends(opened)]

    @router.get("/files")
    def list_files(notes: Opened) -> Listing:
        """The notes."""
        found, truncated = notes.list_notes()
        return Listing(found, truncated, notes.location.writeable, notes.has_visibility)

    @router.get("/note")
    def read_note(notes: Opened, path: str, visibility: str | None = None) -> Note:
        """A note."""
        return notes.read(path, visibility)

    @router.post("/note", status_code=201, max_body_size=MAX_NOTE_BODY_BYTES)
    def create_note(notes: Opened, body: NewNote) -> Note:
        """Make a note."""
        return notes.create(body.path, body.content, body.visibility)

    @router.put("/note", max_body_size=MAX_NOTE_BODY_BYTES)
    def save_note(
        notes: Opened, body: ChangedNote, path: str, visibility: str | None = None
    ) -> Note:
        """Change a note that is checked out."""
        return notes.save(path, body.content, body.revision, visibility)

    @router.delete("/note", status_code=204)
    def delete_note(notes: Opened, path: str, visibility: str | None = None) -> None:
        """Remove a note that is checked out."""
        notes.delete(path, visibility)

    @router.post("/visibility")
    def change_visibility(notes: Opened, body: NewVisibility) -> Note:
        """Share a note, or take it back."""
        return notes.set_visibility(body.path, body.visibility)

    @router.post("/checkout")
    def check_out(notes: Opened, body: NotePlace) -> Note:
        """Take a note to change it."""
        return notes.check_out(body.path, body.visibility)

    @router.post("/checkin")
    def check_in(notes: Opened, body: NotePlace) -> Note:
        """Let a note go. Nobody else's: only the command line can force that."""
        return notes.check_in(body.path, body.visibility)

    @router.get("/image", response_class=Response)
    def read_image(notes: Opened, path: str, visibility: str | None = None) -> Response:
        """A picture."""
        data, media_type = notes.read_image(path, visibility)
        return Response(data, media_type=media_type, headers=_IMAGE_HEADERS)

    @router.post("/image", status_code=201, max_body_size=MAX_IMAGE_BODY_BYTES)
    def add_image(
        notes: Opened,
        path: str,
        name: str,
        data: Annotated[bytes, Depends(_sent)],
        visibility: str | None = None,
    ) -> Picture:
        """Attach the picture in the body to a checked-out note."""
        link, image = notes.add_image(path, name, data, visibility)
        return Picture(link, image)

    return router
