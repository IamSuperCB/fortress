"""Changing the listener's settings. Each change reads, checks and writes the document while no
other process can, returns `(before, after)`, and writes nothing if it raises."""

from collections.abc import Callable, Iterable
from typing import Any

from pydantic import BaseModel

from iamsupercb import config, documents, paths, profiles
from iamsupercb.dicom.errors import DicomConflictError, DicomNotFoundError, InvalidValueError
from iamsupercb.dicom.remote import AllowedCaller, Destination, validate_ae_title
from iamsupercb.dicom.scp.settings import (
    DOCUMENT,
    AeTitle,
    ScpSettings,
    load_scp_settings,
    scp_lock,
)

Change = tuple[ScpSettings, ScpSettings]


def _checked(model: type[BaseModel], value: Any) -> Any:
    """A value as its model, or an error that names the field and never the value."""
    if isinstance(value, model):
        value = value.model_dump(mode="json")
    try:
        return model.model_validate(value)
    except ValueError as error:
        raise InvalidValueError(f"not valid: {documents.describe(error)}") from None


def _change(edit: Callable[[dict[str, Any]], None]) -> Change:
    """Apply an edit to the document."""
    with scp_lock():
        before = load_scp_settings()
        document = before.model_dump(mode="json")
        edit(document)
        after = _checked(ScpSettings, document)
        if after != before:
            config.save_config(DOCUMENT, after.model_dump(mode="json"), paths.CORE)
        return before, after


def _missing(ae_title: str) -> DicomNotFoundError:
    """The error for an AE title that isn't there."""
    return DicomNotFoundError(f"there is no AE title {ae_title!r}")


def _entry(document: dict[str, Any], ae_title: str) -> dict[str, Any]:
    """One AE title of the document."""
    try:
        return document["ae_titles"][ae_title]
    except KeyError:
        raise _missing(ae_title) from None


def set_enabled(enabled: bool) -> Change:
    """Turn the listener on or off."""
    return _change(lambda document: document.update(enabled=enabled))


def change_settings(**changes: Any) -> Change:
    """Change settings of the listener. AE titles have functions of their own."""
    if "ae_titles" in changes:
        raise InvalidValueError("AE titles are changed one at a time")
    return _change(lambda document: document.update(changes))


def put_ae_title(
    ae_title: str, entry: AeTitle | dict[str, Any], *, new: bool | None = None
) -> Change:
    """Add or replace an AE title. With `new` it must not be there yet, or with `new=False`
    must be."""
    validate_ae_title(ae_title)
    checked = _checked(AeTitle, entry)

    def edit(document: dict[str, Any]) -> None:
        present = ae_title in document["ae_titles"]
        if new is True and present:
            raise DicomConflictError(f"there is an AE title {ae_title!r} already")
        if new is False and not present:
            raise _missing(ae_title)
        # Looked up under the lock, so the profile can't be deleted in between.
        profile = profiles.resolve(checked.profile)
        document["ae_titles"][ae_title] = checked.model_dump(mode="json") | {"profile": profile}

    return _change(edit)


def serve_profile(ae_title: str, profile: str) -> Change:
    """Give an AE title another profile's archive, keeping who may use it."""
    name = _checked(AeTitle, {"profile": profile}).profile

    def edit(document: dict[str, Any]) -> None:
        entry = _entry(document, ae_title)
        # Looked up under the lock, so the profile can't be deleted in between.
        entry["profile"] = profiles.resolve(name)

    return _change(edit)


def remove_ae_title(ae_title: str) -> Change:
    """Stop serving an AE title. Its archive stays with its profile."""

    def edit(document: dict[str, Any]) -> None:
        _entry(document, ae_title)
        del document["ae_titles"][ae_title]

    return _change(edit)


def add_callers(ae_title: str, callers: Iterable[AllowedCaller | dict[str, Any]]) -> Change:
    """Let callers use an AE title."""
    added = [_checked(AllowedCaller, caller).model_dump(mode="json") for caller in callers]

    def edit(document: dict[str, Any]) -> None:
        entry = _entry(document, ae_title)
        if added and entry["allow_any_caller"]:
            raise DicomConflictError(f"{ae_title!r} takes any caller: turn that off first")
        for caller in added:
            if caller not in entry["allowed_callers"]:
                entry["allowed_callers"].append(caller)

    return _change(edit)


def open_to_any_caller(ae_title: str, allow: bool = True) -> Change:
    """Let anyone who can reach the port use an AE title, or stop doing so."""

    def edit(document: dict[str, Any]) -> None:
        entry = _entry(document, ae_title)
        if allow and entry["allowed_callers"]:
            raise DicomConflictError(f"{ae_title!r} lists its callers: remove them first")
        entry["allow_any_caller"] = allow

    return _change(edit)


def remove_callers(ae_title: str, callers: Iterable[AllowedCaller | dict[str, Any]]) -> Change:
    """Take callers off an AE title. A caller given without a host is removed for every host."""
    gone = [_checked(AllowedCaller, caller) for caller in callers]

    def edit(document: dict[str, Any]) -> None:
        entry = _entry(document, ae_title)
        listed = entry["allowed_callers"]
        for caller in gone:
            kept = [
                other
                for other in listed
                if other["ae_title"] != caller.ae_title
                or (caller.host and other["host"] != caller.host)
            ]
            if len(kept) == len(listed):
                raise DicomNotFoundError(f"{ae_title!r} lists no such caller")
            listed = kept
        entry["allowed_callers"] = listed

    return _change(edit)


def add_destination(ae_title: str, destination: Destination | dict[str, Any]) -> Change:
    """Let C-MOVE on an AE title send to a destination."""
    added = _checked(Destination, destination).model_dump(mode="json")

    def edit(document: dict[str, Any]) -> None:
        listed = _entry(document, ae_title)["move_destinations"]
        if any(other["ae_title"] == added["ae_title"] for other in listed):
            raise DicomConflictError(f"{ae_title!r} has that destination already")
        listed.append(added)

    return _change(edit)


def remove_destinations(ae_title: str, destinations: Iterable[str]) -> Change:
    """Take destinations, by AE title, off an AE title."""
    gone = set(destinations)

    def edit(document: dict[str, Any]) -> None:
        entry = _entry(document, ae_title)
        listed = entry["move_destinations"]
        if gone - {other["ae_title"] for other in listed}:
            raise DicomNotFoundError(f"{ae_title!r} has no such destination")
        entry["move_destinations"] = [other for other in listed if other["ae_title"] not in gone]

    return _change(edit)
