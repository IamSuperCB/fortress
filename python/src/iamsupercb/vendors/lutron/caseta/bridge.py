"""What is asked of a paired hub, and what its answers mean."""

import re
from collections.abc import Collection
from dataclasses import dataclass, field
from typing import Any

from iamsupercb.home.model import Speed
from iamsupercb.vendors.base import VendorStatus, plain
from iamsupercb.vendors.lutron.caseta.client import Connection, SmartHub
from iamsupercb.vendors.lutron.caseta.errors import (
    CasetaError,
    CasetaNotPairedError,
    CasetaRefusedError,
)
from iamsupercb.vendors.lutron.caseta.settings import CasetaSettings

_LONGEST_NAME = 80

#: What Home Automation makes of a device, by Lutron's name for its kind. What is not here it
#: does not show: remotes, keypads and sensors, blinds that only tilt or only open and close,
#: and contact closures, which may open a garage door and are no light.
DIMMER, SWITCH, OUTLET, FAN, SHADE = "dimmer", "switch", "outlet", "fan", "shade"
_TYPES = {
    DIMMER: (
        "WallDimmer PlugInDimmer InLineDimmer SunnataDimmer TempInWallPaddleDimmer "
        "WallDimmerWithPreset DivaSmartDimmer PowPak0-10V Dimmed SpectrumTune WhiteTune ColorTune"
    ),
    SWITCH: (
        "WallSwitch InLineSwitch PowPakSwitch SunnataSwitch TempInWallPaddleSwitch "
        "DivaSmartSwitch Switched"
    ),
    # A plug may have anything in it, so switching a room on leaves it alone.
    OUTLET: "PlugInSwitch OutdoorPlugInSwitch",
    FAN: "CasetaFanSpeedController MaestroFanSpeedController FanSpeed",
    SHADE: (
        "SerenaRollerShade SerenaHoneycombShade SerenaEssentialsRollerShade TriathlonRollerShade "
        "TriathlonHoneycombShade TriathlonEssentialsRollerShade QsWirelessShade "
        "QsWirelessWoodBlind QsWirelessHorizontalSheerBlind PalladiomWireFreeShade "
        "RightDrawDrape Shade"
    ),
}
KIND_OF = {named: kind for kind, types in _TYPES.items() for named in types.split()}

#: A fan's speeds, in the hub's words.
_SPEEDS = {
    Speed.OFF: "Off",
    Speed.LOW: "Low",
    Speed.MEDIUM: "Medium",
    Speed.MEDIUM_HIGH: "MediumHigh",
    Speed.HIGH: "High",
}

#: What a zone's status may tell of it, in the hub's words.
_TOLD = ("Level", "SwitchedLevel", "CCOLevel", "FanSpeed")


@dataclass(frozen=True)
class Device:
    """One device of the hub."""

    id: str
    name: str
    #: The number of its room, or None if it is in none.
    room_id: str | None
    #: Lutron's name for its kind.
    type: str
    #: What Home Automation makes of it, or None if it does not show it.
    kind: str | None
    #: The number of what it switches, or None if it switches nothing.
    zone: str | None


@dataclass(frozen=True)
class Scene:
    """A scene of the whole home, which the Lutron app calls a scene too."""

    id: str
    name: str


@dataclass(frozen=True)
class Inventory:
    """What a hub has."""

    #: Names of rooms, by number.
    rooms: dict[str, str] = field(default_factory=dict)
    devices: list[Device] = field(default_factory=list)
    scenes: list[Scene] = field(default_factory=list)


def connected(settings: CasetaSettings) -> SmartHub:
    """The hub of settings that are paired.

    Raises:
        CasetaNotPairedError: they are not.
    """
    if not settings.paired:
        raise CasetaNotPairedError("no Caséta hub is paired: see `vendors lutron caseta pair`")
    return SmartHub(
        settings.host,
        settings.port,
        settings.timeout,
        settings.certificate,
        settings.private_key.get_secret_value(),
        settings.hub_ca,
    )


def survey(
    settings: CasetaSettings, kinds: Collection[str] | None = None
) -> dict[str, dict[str, Any]]:
    """The hub's answers about all it has, by the address asked: its areas, devices and scenes,
    and the status of each zone, or only of the zones of devices of these kinds. It blocks until
    they are all in."""
    with connected(settings).connection() as connection:
        return read_all(connection, kinds)


def read_all(
    connection: Connection, kinds: Collection[str] | None = None
) -> dict[str, dict[str, Any]]:
    """What `survey` gives, from a connection that is open."""
    found = {url: connection.read(url) for url in ("/area", "/device", "/virtualbutton")}
    for device in inventory(found).devices:
        if device.zone and (kinds is None or device.kind in kinds):
            found |= zone_status(connection, device.zone)
    return found


def zone_status(connection: Connection, zone: str) -> dict[str, dict[str, Any]]:
    """The hub's answer about one zone, by the address asked."""
    url = f"/zone/{zone}/status"
    try:
        return {url: connection.read(url)}
    except CasetaRefusedError as error:  # the others may still be told
        return {url: {"Refused": str(error)}}


def level_of(answers: dict[str, dict[str, Any]], device: Device) -> int | None:
    """How far up a device's zone is, 0 to 100 percent, or None if the hub did not say."""
    status = answers.get(f"/zone/{device.zone}/status", {}).get("ZoneStatus")
    if not isinstance(status, dict):
        return None
    value = status.get("Level")
    if isinstance(value, int | float) and not isinstance(value, bool) and 0 <= value <= 100:
        return max(1, round(value)) if value > 0 else 0
    switched = status.get("SwitchedLevel")  # how a zone that only switches may put it
    return 100 if switched == "On" else 0 if switched == "Off" else None


def speed_of(answers: dict[str, dict[str, Any]], device: Device) -> Speed | None:
    """How fast a fan turns, or None if the hub did not say."""
    status = answers.get(f"/zone/{device.zone}/status", {}).get("ZoneStatus")
    told = status.get("FanSpeed") if isinstance(status, dict) else None
    return next((speed for speed, word in _SPEEDS.items() if word == told), None)


def _tell(connection: Connection, address: str, command: dict[str, Any]) -> None:
    connection.request("CreateRequest", f"{address}/commandprocessor", {"Command": command})


def go_to(connection: Connection, zone: str, level: int) -> None:
    """Move a zone to a level, 0 to 100 percent: a light's brightness, or how far open a shade is.
    The zone is one the hub told of."""
    command = {"CommandType": "GoToLevel", "Parameter": [{"Type": "Level", "Value": level}]}
    _tell(connection, f"/zone/{zone}", command)


def set_speed(connection: Connection, zone: str, speed: Speed) -> None:
    """Set how fast the fan of a zone turns."""
    parameters = {"FanSpeed": _SPEEDS[speed]}
    command = {"CommandType": "GoToFanSpeed", "FanSpeedParameters": parameters}
    _tell(connection, f"/zone/{zone}", command)


def stop(connection: Connection, zone: str) -> None:
    """Stop the shade of a zone where it is."""
    _tell(connection, f"/zone/{zone}", {"CommandType": "Stop"})


def press(connection: Connection, button: str) -> None:
    """Press a virtual button, which recalls its scene. The button is one the hub told of."""
    _tell(connection, f"/virtualbutton/{button}", {"CommandType": "PressAndRelease"})


def _items(body: dict[str, Any], name: str) -> list[dict[str, Any]]:
    found = body.get(name)
    return [each for each in found if isinstance(each, dict)] if isinstance(found, list) else []


def _number(item: object, kind: str) -> str | None:
    """The number in something's address, such as `/area/2`, if it is one of that kind."""
    address = item.get("href") if isinstance(item, dict) else None
    found = re.fullmatch(rf"/{kind}/([0-9]{{1,9}})", address) if isinstance(address, str) else None
    return found[1] if found else None


def inventory(answers: dict[str, dict[str, Any]]) -> Inventory:
    """What a survey's answers say the hub has."""
    rooms = {}
    for area in _items(answers.get("/area", {}), "Areas"):
        number = _number(area, "area")
        # The one with no parent is the home itself.
        if number and "Parent" in area:
            rooms[number] = plain(area.get("Name"), _LONGEST_NAME) or f"Area {number}"
    devices = []
    for item in _items(answers.get("/device", {}), "Devices"):
        number = _number(item, "device")
        if not number:
            continue
        named = plain(item.get("DeviceType"), _LONGEST_NAME)
        room = _number(item.get("AssociatedArea"), "area")
        zones = item.get("LocalZones")
        devices.append(
            Device(
                number,
                plain(item.get("Name"), _LONGEST_NAME) or f"Device {number}",
                room if room in rooms else None,
                named,
                KIND_OF.get(named),
                _number(zones[0], "zone") if isinstance(zones, list) and zones else None,
            )
        )
    scenes = []
    for item in _items(answers.get("/virtualbutton", {}), "VirtualButtons"):
        number = _number(item, "virtualbutton")
        name = plain(item.get("Name"), _LONGEST_NAME)
        # A button that no scene was saved to has a name too, and a remote's has none.
        if number and name and item.get("IsProgrammed") is True:
            scenes.append(Scene(number, name))
    return Inventory(rooms, devices, scenes)


def told(answers: dict[str, dict[str, Any]], device: Device) -> str:
    """What the hub says of a device's zone, such as `Level 50`."""
    answer = answers.get(f"/zone/{device.zone}/status", {})
    status = answer.get("ZoneStatus")
    if not isinstance(status, dict):
        return "state not told"
    return ", ".join(f"{key} {plain(str(status[key]), 20)}" for key in _TOLD if key in status)


def check_hub(settings: CasetaSettings) -> VendorStatus:
    """Ask the paired hub whether it is there and say how it went. It blocks until then."""
    try:
        hub = connected(settings)
        with hub.connection() as connection:
            found = connection.read("/server/1/status/ping")
    except CasetaError as error:
        return VendorStatus(settings.vendor, False, None, str(error))
    ping = found.get("PingResponse")
    version = plain(str(ping.get("LEAPVersion", "")), 20) if isinstance(ping, dict) else ""
    spoken = f" (LEAP {version})" if version else ""
    return VendorStatus(settings.vendor, True, None, f"the Caséta hub at {hub} answered{spoken}")
