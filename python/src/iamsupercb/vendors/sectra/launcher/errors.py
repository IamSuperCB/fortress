"""Errors raised by the Sectra URL launcher."""

from iamsupercb.errors import CoreError


class LauncherError(CoreError):
    """A launch URL could not be built or opened: a bad key, bad values or missing settings."""


class UnsealError(LauncherError):
    """A sealed query cannot be trusted or read.

    `stage` names the step that failed, so that another implementation of the format can be
    corrected: `input`, `encoding`, `length`, `signature`, `expired`, `version`, `decrypt`
    or `text`. The message never holds plaintext or key material. A plain `LauncherError`
    means the problem is on our side (for example no shared secret), not in the query.
    """

    def __init__(self, stage: str, message: str) -> None:
        """Remember which step failed."""
        super().__init__(message)
        self.stage = stage


class ExpiredError(UnsealError):
    """The signature is good but the sealed time is outside the allowed window."""

    def __init__(self, message: str, sealed_at: float) -> None:
        """`sealed_at` is the sealed time in Unix seconds."""
        super().__init__("expired", message)
        self.sealed_at = sealed_at
