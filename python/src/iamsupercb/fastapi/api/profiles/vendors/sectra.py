"""`/api/profiles/{profile}/vendors/sectra`: the settings, the C-ECHO, and making and validating
launch URLs.

`unseal_router` holds the one route that needs no session, `GET .../unseal`: a sealed query is
its own proof, since none can be made without the shared secret, so it can be opened from a link.
"""

import contextlib
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field

from iamsupercb import profiles
from iamsupercb.errors import CoreError
from iamsupercb.fastapi.api.profiles.scope import Profile
from iamsupercb.fastapi.api.profiles.vendors.common import (
    Who,
    only_if_enabled,
    pacs_user,
    readable_settings,
)
from iamsupercb.fastapi.auth.dependencies import no_store
from iamsupercb.log import get_logger
from iamsupercb.vendors.base import VendorStatus, check_status
from iamsupercb.vendors.registry import enabled_vendors
from iamsupercb.vendors.sectra.launcher import (
    QUERY_NAME,
    Check,
    LauncherError,
    UnsealError,
    build_launch_url,
    make_request,
    open_launch_query,
    validate_launch_query,
)
from iamsupercb.vendors.sectra.settings import SectraSettings

VENDOR = SectraSettings.vendor
#: All an anonymous caller is told of what is wrong on this side; the log has the rest.
_UNUSABLE = "Sealed queries can't be opened here: check this profile's Sectra settings."
#: The most of a launch URL or sealed value that is read.
_LONGEST_QUERY = 8192

logger = get_logger(__name__)
router = APIRouter(dependencies=[Depends(only_if_enabled(VENDOR))])
unseal_router = APIRouter()


class Connection(BaseModel):
    """Where the vendor's system is and who calls whom. Nothing of the launch settings."""

    vendor: str
    host: str
    port: int
    ae_title: str
    remote_ae: str
    timeout: int


class LaunchBody(BaseModel):
    """What to open and for whom: a patient and/or an accession, and the PACS user to sign in."""

    model_config = ConfigDict(extra="forbid")

    user_id: str | None = None
    patient_id: str | None = None
    mrn_integration_id: str | None = None
    accession_number: str | None = None
    acc_no_integration_id: str | None = None
    #: Where the sealed query goes when the settings' `launch_url` is blank.
    fallback_url: str | None = None


class LaunchUrl(BaseModel):
    """A sealed launch URL: it holds the identifiers, encrypted, and is good for minutes."""

    url: str


class Unsealed(BaseModel):
    """What a sealed query held, which is patient data."""

    parameters: dict[str, str]
    sealed_at: datetime
    #: Whether the timestamp carried the .NET `DateTimeKind.Utc` bits.
    utc_kind: bool


class ValidateBody(BaseModel):
    """A launch URL or sealed value to judge."""

    model_config = ConfigDict(extra="forbid")

    query: str = Field(min_length=1, max_length=_LONGEST_QUERY)


class Validation(BaseModel):
    """How a launch query did, check by check."""

    valid: bool
    checks: list[Check]
    #: What was sealed, which is patient data: only of a query that is authentic and in time.
    parameters: dict[str, str] | None
    sealed_at: datetime | None
    utc_kind: bool | None


def _settings(profile: str) -> SectraSettings:
    """The profile's settings, creating the document the first time."""
    with readable_settings():
        return SectraSettings.load(profile)


@router.get("/settings")
def settings(profile: Profile) -> Connection:
    """The connection settings of the profile."""
    found = _settings(profile)
    return Connection(vendor=VENDOR, **found.model_dump(include=set(Connection.model_fields)))


@router.get("/status")
def vendor_status(profile: Profile) -> VendorStatus:
    """C-ECHO the system and say whether it answered."""
    return check_status(_settings(profile))


@router.post("/launch")
def launch(profile: Profile, body: LaunchBody, who: Who, request: Request) -> LaunchUrl:
    """A sealed launch URL, as `vendors sectra launch` prints one. A blank `user_id` is the
    caller's own PACS user; the log says who asked and for which user, never for what."""
    user_id = pacs_user(request, who, body.user_id)
    found = _settings(profile)
    try:
        made = make_request(
            found, user_id=user_id, **body.model_dump(exclude={"user_id", "fallback_url"})
        )
        url = build_launch_url(found, made, fallback_url=body.fallback_url)
    except LauncherError as error:
        raise HTTPException(422, str(error)) from None
    logger.info("Sectra launch URL made by %s for PACS user %r", who.subject, made.user_id)
    return LaunchUrl(url=url)


@router.post("/validate")
def validate(profile: Profile, body: ValidateBody, who: Who) -> Validation:
    """Judge a launch URL or sealed value check by check, with the profile's secret and time
    limits, to test whatever made it. It is posted, so that no URL is in a log of addresses."""
    found = _settings(profile)
    try:
        report = validate_launch_query(found, body.query)
    except LauncherError as error:
        raise HTTPException(422, str(error)) from None
    logger.info(
        "Sectra launch query of profile %s validated by %s: %s",
        profile,
        who.subject,
        "valid" if report.valid else "not valid",
    )
    sealed_at = None
    if report.sealed_at is not None:
        # A wrong tick count can name a year no calendar has; `age` still says how far off it is.
        with contextlib.suppress(ValueError, OverflowError):
            sealed_at = datetime.fromtimestamp(report.sealed_at, UTC)
    return Validation(
        valid=report.valid,
        checks=report.checks,
        parameters=report.parameters,
        sealed_at=sealed_at,
        utc_kind=report.utc_kind,
    )


def _open_to_unseal(profile: str) -> str:
    """The folder name of a profile that has Sectra on. Anyone can ask, so whatever is wrong
    with the name, the profile or its opt-in is the same `404`."""
    try:
        folder = profiles.resolve(profile)
        if VENDOR in enabled_vendors(folder):
            return folder
    except CoreError as error:
        logger.info("unseal refused: %s", error)
    raise HTTPException(404, "Not Found")


@unseal_router.get("/unseal", dependencies=[Depends(no_store)])
def unseal(
    profile: Annotated[str, Depends(_open_to_unseal)],
    sealed: Annotated[str, Query(alias=QUERY_NAME, min_length=1, max_length=_LONGEST_QUERY)],
) -> Unsealed:
    """Verify and decrypt a sealed query, as `vendors sectra unseal` does, within the settings'
    time limits. It reads only, and needs no session."""
    # A `+` typed into an address arrives as a space; base64 has none.
    value = sealed.replace(" ", "+")
    try:
        opened = open_launch_query(SectraSettings.peek(profile), value)
    except UnsealError as error:
        raise HTTPException(422, f"[{error.stage}] {error}") from None
    except CoreError as error:
        logger.warning("unseal can't work in profile %s: %s", profile, error)
        raise HTTPException(422, _UNUSABLE) from None
    logger.info(
        "Sectra launch query of profile %s opened for PACS user %r",
        profile,
        opened.parameters.get("user_id"),
    )
    return Unsealed(
        parameters=opened.parameters,
        sealed_at=datetime.fromtimestamp(opened.sealed_at, UTC),
        utc_kind=opened.utc_kind,
    )
