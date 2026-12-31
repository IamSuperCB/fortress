"""What can go wrong between here and a Hue bridge. No message holds the application key."""

from iamsupercb.home.errors import HomeError, NotSetUpError, UnknownTargetError


class HueError(HomeError):
    """The bridge can't be asked, or would not or could not do what was asked."""


class HueCertificateError(HueError):
    """What answered did not show the certificate that was pinned at pairing."""


class HueNotPairedError(HueError, NotSetUpError):
    """No bridge is paired."""


class HueUnknownError(HueError, UnknownTargetError):
    """The bridge has no such thing."""
