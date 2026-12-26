"""`/api/core/dicom`: the listener's status, settings and AE titles. A change is the same one the
command line makes, and no answer holds a server path."""

import contextlib
from collections.abc import Callable, Iterator
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict

from iamsupercb.dicom.errors import DicomConflictError, DicomNotFoundError, InvalidValueError
from iamsupercb.dicom.remote import AllowedCaller, Destination
from iamsupercb.dicom.repo.factory import RepoType
from iamsupercb.dicom.scp import ae_titles
from iamsupercb.dicom.scp.service import ScpStatus, restarts_listener
from iamsupercb.dicom.scp.settings import AeTitle, ScpSettings, load_scp_settings
from iamsupercb.errors import ProfileError
from iamsupercb.fastapi.auth.dependencies import require_auth
from iamsupercb.fastapi.auth.principal import Principal
from iamsupercb.log import get_logger

#: Set from the command line only; an answer says whether each is set, never where it is.
_TLS_FILES = ("tls_certfile", "tls_keyfile", "tls_cafile")

logger = get_logger(__name__)
router = APIRouter()

Who = Annotated[Principal, Depends(require_auth)]


class _Body(BaseModel):
    """A request body, which holds nothing unexpected."""

    model_config = ConfigDict(extra="forbid")


class SettingsChange(_Body):
    """The settings to change: what is left out stays."""

    enabled: bool | None = None
    host: str | None = None
    port: int | None = None
    timeout: int | None = None
    max_pdu_length: int | None = None
    maximum_associations: int | None = None
    transfer_syntaxes: list[str] | None = None
    repo_type: RepoType | None = None
    tls_require_client_cert: bool | None = None
    min_free_mb: int | None = None


class NewAeTitle(AeTitle):
    """An AE title to add."""

    ae_title: str


class ServedProfile(_Body):
    """The profile an AE title is to serve."""

    profile: str


class AnyCaller(_Body):
    """Whether anyone who can reach the port may use an AE title."""

    allow: bool


@contextlib.contextmanager
def _answered() -> Iterator[None]:
    """Answer a refused change with its status."""
    try:
        yield
    except DicomNotFoundError as error:
        raise HTTPException(404, str(error)) from None
    except DicomConflictError as error:
        raise HTTPException(409, str(error)) from None
    except InvalidValueError as error:
        raise HTTPException(422, str(error)) from None
    except ProfileError:
        raise HTTPException(404, "No such profile.") from None


def _change(
    request: Request, who: Principal, what: str, change: Callable[[], ae_titles.Change]
) -> ae_titles.Change:
    """Make a change, say who made it, and have the listener follow at once."""
    with _answered():
        before, after = change()
    if after != before:
        logger.info("DICOM SCP %s by %r (%s)", what, who.display, who.method)
        request.app.state.scp.tend()
    return before, after


def _shown(settings: ScpSettings) -> dict[str, Any]:
    """The listener's settings, without its AE titles."""
    value = settings.model_dump(mode="json", exclude={"ae_titles", *_TLS_FILES})
    return value | {f"{name}_set": bool(getattr(settings, name)) for name in _TLS_FILES}


def _title(ae_title: str, settings: ScpSettings) -> dict[str, Any]:
    """One AE title of the settings."""
    entry = settings.ae_titles.get(ae_title)
    if entry is None:
        raise HTTPException(404, f"there is no AE title {ae_title!r}")
    return {"ae_title": ae_title} | entry.model_dump(mode="json")


@router.get("/scp")
def status(request: Request) -> ScpStatus:
    """What the listener is doing."""
    return request.app.state.scp.status()


@router.get("/scp/settings")
def settings() -> dict[str, Any]:
    """What the listener is set to."""
    return _shown(load_scp_settings())


@router.patch("/scp/settings")
def change_settings(request: Request, who: Who, body: SettingsChange) -> dict[str, Any]:
    """Change some settings, and say whether the listener opens its port again."""
    changes = body.model_dump(mode="json", exclude_unset=True)
    if not changes:
        raise HTTPException(422, "Nothing to change.")
    said = ", ".join(f"{name}={value!r}" for name, value in changes.items())
    before, after = _change(
        request,
        who,
        f"settings changed ({said})",
        lambda: ae_titles.change_settings(**changes),
    )
    return {"settings": _shown(after), "restarts_listener": restarts_listener(before, after)}


@router.get("/scp/ae-titles")
def list_titles() -> dict[str, list[dict[str, Any]]]:
    """The AE titles."""
    found = load_scp_settings()
    return {"ae_titles": [_title(title, found) for title in found.ae_titles]}


@router.post("/scp/ae-titles", status_code=201)
def add_title(request: Request, who: Who, body: NewAeTitle) -> dict[str, Any]:
    """Serve a new AE title."""
    entry = body.model_dump(mode="json", exclude={"ae_title"})
    _, after = _change(
        request,
        who,
        f"AE title {body.ae_title!r} added (profile {body.profile!r})",
        lambda: ae_titles.put_ae_title(body.ae_title, entry, new=True),
    )
    return _title(body.ae_title, after)


@router.get("/scp/ae-titles/{ae_title}")
def read_title(ae_title: str) -> dict[str, Any]:
    """One AE title."""
    return _title(ae_title, load_scp_settings())


@router.put("/scp/ae-titles/{ae_title}")
def serve_profile(request: Request, who: Who, ae_title: str, body: ServedProfile) -> dict[str, Any]:
    """Give an AE title another profile's archive."""
    _, after = _change(
        request,
        who,
        f"AE title {ae_title!r} given profile {body.profile!r}",
        lambda: ae_titles.serve_profile(ae_title, body.profile),
    )
    return _title(ae_title, after)


@router.delete("/scp/ae-titles/{ae_title}", status_code=204)
def remove_title(request: Request, who: Who, ae_title: str) -> None:
    """Stop serving an AE title. Its archive stays."""
    _change(
        request,
        who,
        f"AE title {ae_title!r} removed",
        lambda: ae_titles.remove_ae_title(ae_title),
    )


@router.post("/scp/ae-titles/{ae_title}/callers")
def add_caller(request: Request, who: Who, ae_title: str, body: AllowedCaller) -> dict[str, Any]:
    """Let a caller use an AE title."""
    _, after = _change(
        request,
        who,
        f"caller {body.ae_title!r} ({body.host or 'any host'}) allowed on {ae_title!r}",
        lambda: ae_titles.add_callers(ae_title, [body]),
    )
    return _title(ae_title, after)


@router.delete("/scp/ae-titles/{ae_title}/callers")
def remove_callers(
    request: Request,
    who: Who,
    ae_title: str,
    caller: Annotated[list[str], Query()],
    host: str = "",
) -> dict[str, Any]:
    """Stop accepting callers: without `host`, each is removed for every host."""
    _, after = _change(
        request,
        who,
        f"caller(s) {', '.join(map(repr, caller))} removed from {ae_title!r}",
        lambda: ae_titles.remove_callers(
            ae_title, [{"ae_title": name, "host": host} for name in caller]
        ),
    )
    return _title(ae_title, after)


@router.put("/scp/ae-titles/{ae_title}/allow-any-caller")
def allow_any_caller(request: Request, who: Who, ae_title: str, body: AnyCaller) -> dict[str, Any]:
    """Open an AE title to every caller, or close it again."""
    state = "opened to any caller" if body.allow else "closed to unlisted callers"
    _, after = _change(
        request,
        who,
        f"AE title {ae_title!r} {state}",
        lambda: ae_titles.open_to_any_caller(ae_title, body.allow),
    )
    return _title(ae_title, after)


@router.post("/scp/ae-titles/{ae_title}/destinations")
def add_destination(request: Request, who: Who, ae_title: str, body: Destination) -> dict[str, Any]:
    """Let C-MOVE send somewhere."""
    _, after = _change(
        request,
        who,
        f"destination {body.ae_title!r} ({body.host}:{body.port}) added to {ae_title!r}",
        lambda: ae_titles.add_destination(ae_title, body),
    )
    return _title(ae_title, after)


@router.delete("/scp/ae-titles/{ae_title}/destinations")
def remove_destinations(
    request: Request,
    who: Who,
    ae_title: str,
    destination: Annotated[list[str], Query()],
) -> dict[str, Any]:
    """Stop C-MOVE sending somewhere."""
    _, after = _change(
        request,
        who,
        f"destination(s) {', '.join(map(repr, destination))} removed from {ae_title!r}",
        lambda: ae_titles.remove_destinations(ae_title, destination),
    )
    return _title(ae_title, after)
