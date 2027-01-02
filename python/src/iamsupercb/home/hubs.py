"""A hub is what a vendor's home system is asked through: which vendors have one, and a
profile's."""

from collections.abc import Callable
from typing import Protocol

from iamsupercb import paths
from iamsupercb.home.errors import UnknownTargetError, UnusableChangeError
from iamsupercb.home.model import Overview, Speed
from iamsupercb.vendors.registry import enabled_vendors


class Hub(Protocol):
    """One vendor's home system as a profile is set up to reach it.

    Every method asks the system and blocks until it has answered, and raises a `HomeError` when
    it can't be asked or won't do it. A brightness is 1 to 100 percent. A system with no zones,
    fans or shades refuses those as unknown.
    """

    vendor: str
    #: What people call it.
    name: str

    def overview(self) -> Overview:
        """Its rooms, zones, lights and scenes."""
        ...

    def switch_room(self, room_id: str, on: bool | None, brightness: int | None) -> None:
        """Switch or dim the lights of a room. None leaves that as it is."""
        ...

    def switch_zone(self, zone_id: str, on: bool | None, brightness: int | None) -> None:
        """Switch or dim the lights of a zone. None leaves that as it is."""
        ...

    def switch_light(self, light_id: str, on: bool | None, brightness: int | None) -> None:
        """Switch or dim one light. None leaves that as it is."""
        ...

    def recall_scene(self, scene_id: str) -> None:
        """Set lights as a scene saved them."""
        ...

    def set_fan(self, fan_id: str, speed: Speed) -> None:
        """Set how fast a fan turns, or turn it off."""
        ...

    def set_shade(self, shade_id: str, position: int) -> None:
        """Move a shade until it is this far open, 0 to 100 percent."""
        ...

    def stop_shade(self, shade_id: str) -> None:
        """Stop a shade where it is."""
        ...


def _philips(scope: paths.Scope) -> Hub:
    from iamsupercb.vendors.philips.hue.hub import HueHub
    from iamsupercb.vendors.philips.hue.settings import HueSettings

    return HueHub(HueSettings.load(scope))


def _lutron(scope: paths.Scope) -> Hub:
    from iamsupercb.vendors.lutron.caseta.hub import CasetaHub
    from iamsupercb.vendors.lutron.caseta.settings import CasetaSettings

    return CasetaHub(CasetaSettings.load(scope))


#: What people call each vendor's system, which is known also when its hub can't be made.
NAMES = {"lutron": "Lutron Caséta", "philips": "Philips Hue"}
#: The vendors that are hubs, and how a profile's is made.
HUBS: dict[str, Callable[[paths.Scope], Hub]] = {"lutron": _lutron, "philips": _philips}


def hub_vendors(scope: paths.Scope = None) -> list[str]:
    """The vendors a profile has switched on that are hubs."""
    return [name for name in enabled_vendors(scope) if name in HUBS]


def hub(vendor: str, scope: paths.Scope = None) -> Hub:
    """A profile's hub of one vendor.

    Raises:
        UnknownTargetError: the profile has no such hub switched on.
    """
    if vendor not in hub_vendors(scope):
        raise UnknownTargetError("no home vendor of that name is switched on here")
    return HUBS[vendor](scope)


def wanted(on: bool | None, brightness: int | None) -> tuple[bool | None, int | None]:
    """A change as a hub is given it: giving a brightness switches on.

    Raises:
        UnusableChangeError: nothing is asked for, or what is asked for makes no sense.
    """
    if brightness is None:
        if on is None:
            raise UnusableChangeError("say whether to switch on or off, or how bright")
        return on, None
    if not 1 <= brightness <= 100:
        raise UnusableChangeError("a brightness is 1 to 100 percent")
    if on is False:
        raise UnusableChangeError("a light can't be switched off and given a brightness at once")
    return True, brightness
