"""What can go wrong between here and a Caséta hub. No message holds the private key."""

from iamsupercb.home.errors import HomeError, NotSetUpError, UnknownTargetError


class CasetaError(HomeError):
    """The hub can't be asked, or would not or could not do what was asked."""


class CasetaCertificateError(CasetaError):
    """What answered could not show that it is the hub that was paired."""


class CasetaNotPairedError(CasetaError, NotSetUpError):
    """No hub is paired."""


class CasetaRefusedError(CasetaError):
    """The hub answered, and would not."""


class CasetaUnknownError(CasetaRefusedError, UnknownTargetError):
    """The hub has no such thing."""
