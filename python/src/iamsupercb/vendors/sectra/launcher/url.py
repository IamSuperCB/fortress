"""Build and open launch URLs using the vendor settings."""

import re
from typing import TYPE_CHECKING

from pydantic import ValidationError

from iamsupercb.vendors.sectra.launcher.errors import LauncherError
from iamsupercb.vendors.sectra.launcher.request import LaunchRequest
from iamsupercb.vendors.sectra.launcher.shared_secret import Unsealed, secure, unseal

if TYPE_CHECKING:  # the settings import this package's keys, so avoid a cycle
    from iamsupercb.vendors.sectra.settings import SectraSettings


class _FromSettings:
    """The type of `FROM_SETTINGS`: take the limit from the settings."""


FROM_SETTINGS = _FromSettings()  # not None, which means "skip the time checks"

# An absolute http(s) address that a `?` can follow: the host or more, nothing a query could split,
# and no half of a surrogate pair, which could not be written out again.
_ADDRESS = re.compile(r"https?://[^\s?\x00-\x1f\x7f-\x9f\ud800-\udfff]+", re.IGNORECASE)


def is_launch_address(value: str) -> bool:
    """Whether a `?` and a sealed query can be put after `value`."""
    return bool(_ADDRESS.fullmatch(value))


def require_secret(settings: "SectraSettings") -> str:
    """The configured shared secret, or how to set it."""
    secret = settings.launch_shared_secret.get_secret_value()
    if not secret:
        raise LauncherError(
            "No shared secret: set launch_shared_secret in the profile's vendor_sectra document."
        )
    return secret


def make_request(
    settings: "SectraSettings",
    *,
    user_id: str,
    patient_id: str | None = None,
    accession_number: str | None = None,
    mrn_integration_id: str | None = None,
    acc_no_integration_id: str | None = None,
) -> LaunchRequest:
    """Build a `LaunchRequest`; a blank integration id is taken from `settings`.

    Raises:
        LauncherError: If the values do not make a valid request (the message names each problem).
    """
    try:
        return LaunchRequest(
            user_id=user_id,
            patient_id=patient_id,
            mrn_integration_id=(mrn_integration_id or "").strip() or settings.mrn_integration_id,
            accession_number=accession_number,
            acc_no_integration_id=(acc_no_integration_id or "").strip()
            or settings.acc_no_integration_id,
        )
    except ValidationError as exc:
        problems = "; ".join(
            f"{'.'.join(map(str, e['loc'])) or 'request'}: {e['msg'].removeprefix('Value error, ')}"
            for e in exc.errors()
        )
        raise LauncherError(f"Invalid launch request: {problems}") from None


def _check_fallback_url(fallback_url: str) -> str:
    """`fallback_url` if a `?` and a sealed query can be put after it, else why not."""
    if not is_launch_address(fallback_url):
        raise LauncherError(
            "fallback_url must be an absolute http or https address without a query "
            "(no ?, whitespace or control characters)."
        )
    return fallback_url


def build_launch_url(
    settings: "SectraSettings",
    request: LaunchRequest,
    *,
    fallback_url: str | None = None,
    now: float | None = None,
) -> str:
    """The launch address, a `?`, and the sealed query for `request`.

    The address is `settings.launch_url`, or `fallback_url` when that is blank (so a site that
    has not set `launch_url` can still send the query somewhere, such as this server's own
    `unseal` route). A `launch_url` that is set always wins. The result carries the patient or
    accession identifiers, encrypted; it is only valid for a short time (the receiver checks the
    timestamp).

    Raises:
        LauncherError: If the shared secret is not configured; if `fallback_url` is given but is
            not an absolute http(s) address without a query (even when `launch_url` is set, so a
            bad value shows whatever the settings are); if there is neither a `launch_url` nor a
            `fallback_url`; or if sealing fails.
    """
    secret = require_secret(settings)
    fallback = None if fallback_url is None else _check_fallback_url(fallback_url)
    address = settings.launch_url or fallback
    if not address:
        raise LauncherError("No launch URL: set launch_url in the vendor_sectra document.")
    return address + "?" + secure(request.plain_text(now), secret, now=now)


def open_launch_query(
    settings: "SectraSettings",
    query: str,
    *,
    max_age: float | None | _FromSettings = FROM_SETTINGS,
    now: float | None = None,
) -> Unsealed:
    """Open a launch URL or sealed query with the configured shared secret and time limits.

    The query may be at most `settings.max_age_seconds` old, or `max_age` seconds if that is
    given (`max_age=None` skips the time checks), and its timestamp at most
    `settings.max_skew_seconds` in the future. See `unseal`.

    Raises:
        LauncherError: If no shared secret is configured.
        UnsealError: If the query cannot be trusted or read (`ExpiredError` when too old).
    """
    if isinstance(max_age, _FromSettings):
        max_age = settings.max_age_seconds
    return unseal(
        query,
        require_secret(settings),
        max_age=max_age,
        max_skew=settings.max_skew_seconds,
        now=now,
    )
