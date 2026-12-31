"""What can go wrong in Home Automation. A vendor's errors are kinds of these."""

from iamsupercb.errors import CoreError


class HomeError(CoreError):
    """A hub can't be asked, or would not or could not do what was asked."""


class NotSetUpError(HomeError):
    """The hub is not set up yet."""


class UnknownTargetError(HomeError):
    """There is no such hub, room, light or scene."""


class UnusableChangeError(HomeError):
    """What was asked for makes no sense."""
