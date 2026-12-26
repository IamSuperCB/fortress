"""Who is signed in, and what a way of signing in says of itself."""

from dataclasses import dataclass

from iamsupercb.errors import CoreError


class SignInFailed(CoreError):
    """A password, signature or code was not accepted."""

    def __init__(self) -> None:
        super().__init__("sign-in failed")


class MethodUnavailable(CoreError):
    """A way of signing in can't work on this system."""

    def __init__(self) -> None:
        super().__init__("that way of signing in is not available")


@dataclass(frozen=True)
class Principal:
    """Someone who has proved who they are."""

    subject: str
    method: str
    display: str
    #: The entry of the allowed list that let a Microsoft user in.
    admitted_as: str = ""


@dataclass(frozen=True)
class MethodInfo:
    """One way of signing in: whether it is on, and whether it can work right now."""

    id: str
    enabled: bool
    available: bool
    username: str | None = None
    reason: str | None = None
