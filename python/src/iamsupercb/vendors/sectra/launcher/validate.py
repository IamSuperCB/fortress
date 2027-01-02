"""Judge a launch URL check by check, to test whatever made it.

`unseal` stops at the first thing wrong and looks no further than the seal. This runs every check
it can, the old query's later ones too, and then asks whether what was sealed would work as a
launch.
"""

import math
import re
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Literal

from iamsupercb.values import has_forbidden_characters
from iamsupercb.vendors.sectra.launcher.errors import ExpiredError, UnsealError
from iamsupercb.vendors.sectra.launcher.keys import decode_key
from iamsupercb.vendors.sectra.launcher.shared_secret import (
    Unsealed,
    check_age,
    open_verified,
    sealed_bytes,
    verify_sealed,
)
from iamsupercb.vendors.sectra.launcher.url import require_secret

if TYPE_CHECKING:  # the settings import this package's keys, so avoid a cycle
    from iamsupercb.vendors.sectra.settings import SectraSettings

#: The checks of the seal, in the order they are passed: each needs the ones before it, except
#: that nothing needs `age`.
_SEAL_CHECKS = (
    "input",
    "encoding",
    "length",
    "signature",
    "age",
    "version",
    "decrypt",
    "text",
)
#: The checks of what was sealed, each made on its own once there is text.
_CONTENT_CHECKS = ("format", "user_id", "time", "identifiers")
CHECKS = _SEAL_CHECKS + _CONTENT_CHECKS
_PAIRS = (("pat_id", "mrn_integration_id"), ("acc_no", "acc_no_integration_id"))

Result = Literal["pass", "fail", "skipped"]


@dataclass(frozen=True)
class Check:
    """How one check went."""

    name: str
    result: Result
    #: Why it failed or was not made, or empty. It never repeats what was sealed.
    detail: str = ""


@dataclass(frozen=True)
class Report:
    """How a query did.

    Attributes:
        valid: Whether every check passed.
        checks: All of `CHECKS`, in that order.
        parameters: What was sealed, only of a query that is authentic and in time, as `unseal`
            gives it. It is patient data, so it is not in the repr.
        sealed_at: The sealed timestamp in Unix seconds, once the signature is good.
        utc_kind: Whether it carried the .NET `DateTimeKind.Utc` bits.
    """

    valid: bool
    checks: list[Check]
    parameters: dict[str, str] | None = field(default=None, repr=False)
    sealed_at: float | None = None
    utc_kind: bool | None = None


def _format(text: str) -> str:
    """Why the text is not the `name=value` parts it should be, or empty."""
    names: set[str] = set()
    # Empty parts, as `&&` leaves, are passed over as `Unsealed.parameters` passes over them.
    for number, part in enumerate(filter(None, text.split("&")), start=1):
        name, equals, value = part.partition("=")
        if not (name and equals):
            return f"Part {number} is not name=value."
        if name in names:
            return f"Part {number} has the name of an earlier one."
        if has_forbidden_characters(name) or has_forbidden_characters(value):
            return f"Part {number} holds a second =, a #, a %, whitespace or a control character."
        names.add(name)
    return ""


def _user(parameters: dict[str, str]) -> str:
    """Why there is no user to sign in, or empty."""
    if parameters.get("user_id"):
        return ""
    return "There is no user_id, which names the PACS user to sign in."


def _time(parameters: dict[str, str], sealed_at: float, max_skew: int) -> str:
    """Why `time` is not what it should be, or empty."""
    stamp = parameters.get("time", "")
    if not stamp:
        return "There is no time."
    if not re.fullmatch("[0-9]+", stamp):
        return "time is not a whole number of Unix seconds."
    # Whole seconds on both sides. `float`, since `int` refuses a very long run of digits.
    if abs(float(stamp) - math.floor(sealed_at)) > max_skew:
        return f"time is more than {max_skew} seconds from the signed time."
    return ""


def _identifiers(parameters: dict[str, str]) -> str:
    """Why it does not say what to open, or empty."""
    complete = False
    for first, second in _PAIRS:
        here = [bool(parameters.get(first)), bool(parameters.get(second))]
        if here == [True, False]:
            return f"{first} is given without {second}."
        if here == [False, True]:
            return f"{second} is given without {first}."
        complete = complete or all(here)
    if complete:
        return ""
    return (
        "Nothing to open: give pat_id with mrn_integration_id, acc_no with "
        "acc_no_integration_id, or both."
    )


def validate_launch_query(
    settings: "SectraSettings", query: str, *, now: float | None = None
) -> Report:
    """Run every check on a launch URL or sealed value, as this profile would receive it.

    The secret and the time limits are the settings'. `now` (Unix seconds) exists for tests.

    Raises:
        LauncherError: If no shared secret is configured, so that nothing can be judged.
    """
    raw_key = decode_key(require_secret(settings))
    failed: dict[str, str] = {}  # the check, and why
    stopped: str | None = None  # the check that could not be got past
    text = sealed_at = utc_kind = None
    try:
        nonce, verified = verify_sealed(sealed_bytes(query), raw_key)
    except UnsealError as error:
        stopped, failed[error.stage] = error.stage, str(error)
    else:
        sealed_at, utc_kind = verified.sealed_at, verified.utc_kind
        try:
            check_age(sealed_at, settings.max_age_seconds, settings.max_skew_seconds, now)
        except ExpiredError as error:
            failed["age"] = str(error)
        try:
            text = open_verified(verified.data, nonce, raw_key)
        except UnsealError as error:
            # A length here is the encrypted part's, which `version` is the first to read.
            stopped = "version" if error.stage == "length" else error.stage
            failed[stopped] = str(error)

    reached = _SEAL_CHECKS.index(stopped) if stopped else len(_SEAL_CHECKS)
    made = set(_SEAL_CHECKS[:reached]) | set(failed)
    parameters = None
    if text is not None:
        made |= set(_CONTENT_CHECKS)
        sealed = Unsealed(text, sealed_at, utc_kind).parameters
        time_problem = _time(sealed, sealed_at, settings.max_skew_seconds)
        problems = (_format(text), _user(sealed), time_problem, _identifiers(sealed))
        failed |= {name: why for name, why in zip(_CONTENT_CHECKS, problems, strict=True) if why}
        if "age" not in failed:
            parameters = sealed

    checks = [
        Check(name, "fail", failed[name])
        if name in failed
        else Check(name, "pass")
        if name in made
        else Check(name, "skipped", "Not checked, since an earlier check failed.")
        for name in CHECKS
    ]
    valid = all(check.result == "pass" for check in checks)
    return Report(valid, checks, parameters, sealed_at, utc_kind)
