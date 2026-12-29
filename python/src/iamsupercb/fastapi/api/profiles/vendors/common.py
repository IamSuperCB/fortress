"""What the vendor routes share: the profile's opt-in, its settings, and which PACS user a
caller may be."""

import contextlib
from collections.abc import Callable, Iterator
from typing import Annotated

from fastapi import Depends, HTTPException, Request

from iamsupercb.errors import ConfigInvalidError
from iamsupercb.fastapi.api.profiles.scope import Profile
from iamsupercb.fastapi.auth.dependencies import acts_as_owner, require_auth
from iamsupercb.fastapi.auth.principal import Principal
from iamsupercb.vendors.registry import enabled_vendors

Who = Annotated[Principal, Depends(require_auth)]


@contextlib.contextmanager
def readable_settings() -> Iterator[None]:
    """Say which document can't be used; the message holds no value and no path."""
    try:
        yield
    except ConfigInvalidError as error:
        raise HTTPException(422, str(error)) from None


def only_if_enabled(vendor: str) -> Callable[[str], None]:
    """A dependency that hides a vendor's routes from a profile that has not switched it on."""

    def check(profile: Profile) -> None:
        with readable_settings():
            enabled = enabled_vendors(profile)
        if vendor not in enabled:
            raise HTTPException(404, f"The {vendor} vendor is not enabled for this profile.")

    return check


def _own_pacs_user(who: Principal) -> tuple[str | None, str]:
    """The PACS user a sign-in stands for, or None and why it stands for none.

    It comes only from what the server's owner or Microsoft vouches for: never from a name that
    the person can edit.
    """
    if who.method == "os_user":
        return who.display, ""
    if who.method == "ed25519":
        # A key without a label is known by its id, which is nobody in a PACS.
        if who.display != who.subject.removeprefix("ed25519:"):
            return who.display, ""
        return None, "your key has no label to name you by"
    if who.method == "msal":
        if "@" in who.admitted_as:
            return who.admitted_as, ""
        return None, "you are allowed in by your object ID and not by your user principal name"
    return None, "your sign-in has no user name"


def pacs_user(request: Request, who: Principal, asked: str | None) -> str:
    """The PACS user to launch as: the one asked for, or else the caller's own.

    The server's account, and anyone in a single-user app, may name any user. Anyone else may
    only be themselves.

    Raises:
        HTTPException: 403 for another's name, or for a caller who has none; 422 when someone
            who may name any user names none and has none.
    """
    asked = (asked or "").strip()
    own, why_none = _own_pacs_user(who)
    if acts_as_owner(request, who):
        if asked or own:
            return asked or own
        raise HTTPException(422, f"user_id: give a PACS user; {why_none}.")
    if own is None:
        raise HTTPException(403, f"You can't launch as a PACS user: {why_none}.")
    if asked and asked != own:
        raise HTTPException(
            403, f"Only the server's own account can name another PACS user; yours is {own!r}."
        )
    return own
