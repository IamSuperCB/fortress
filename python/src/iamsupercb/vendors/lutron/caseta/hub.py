"""A paired Caséta hub as a hub of Home Automation: its rooms, their lights, fans and shades, and
the scenes of the whole home.

Lutron has no command for a room, so a room is switched one light at a time. A command reaches
only the kind of thing it is for: a room's switch moves no fan and no shade, and none moves a
contact closure.
"""

import contextlib
import time
from collections import defaultdict
from collections.abc import Iterator
from typing import Any

from iamsupercb.home.errors import UnusableChangeError
from iamsupercb.home.hubs import NAMES
from iamsupercb.home.model import Fan, Light, Overview, Room, Scene, Shade, Speed, by_name
from iamsupercb.vendors.lutron.caseta import bridge
from iamsupercb.vendors.lutron.caseta.bridge import (
    DIMMER,
    FAN,
    OUTLET,
    SHADE,
    SWITCH,
    Device,
    Inventory,
)
from iamsupercb.vendors.lutron.caseta.client import Connection
from iamsupercb.vendors.lutron.caseta.errors import CasetaRefusedError, CasetaUnknownError
from iamsupercb.vendors.lutron.caseta.settings import CasetaSettings

_LIGHTS = (DIMMER, SWITCH, OUTLET)
#: What Home Automation shows.
_SHOWN = (*_LIGHTS, FAN, SHADE)


#: How long one look at a hub serves all who ask, as each page open on it does every few seconds
#: and one look asks many things. So a change made at a wall switch can show this much later.
SHARED_SECONDS = 2.0

#: The last look at each hub, by `SmartHub.identity`: when it was finished, and what it found.
_looks: dict[tuple[str, ...], tuple[float, dict[str, dict[str, Any]]]] = {}


def _shared(identity: tuple[str, ...]) -> dict[str, dict[str, Any]] | None:
    """The answers of a look that is still fresh, if there is one."""
    finished, answers = _looks.get(identity, (0.0, None))
    return answers if answers is not None and time.monotonic() - finished < SHARED_SECONDS else None


def _look(settings: CasetaSettings) -> dict[str, dict[str, Any]]:
    """The hub's answers about what Home Automation shows. Those who ask while one looks, or soon
    after, are given what it found. It blocks until they are in."""
    hub = bridge.connected(settings)
    if (answers := _shared(hub.identity)) is not None:
        return answers
    with hub.turn():
        # Another may have looked while this one waited.
        if (answers := _shared(hub.identity)) is None:
            with hub.opened() as connection:
                answers = bridge.read_all(connection, _SHOWN)
            _looks[hub.identity] = (time.monotonic(), answers)
    return answers


def _is_light(device: Device) -> bool:
    """Whether a device is a light that can be switched."""
    return device.kind in _LIGHTS and device.zone is not None


def overview_of(answers: dict[str, dict[str, Any]]) -> Overview:
    """What a survey's answers say the rooms, what is in them and the scenes are. A room with
    nothing to switch or move is left out: Lutron has rooms that hold only a remote or a sensor."""
    found = bridge.inventory(answers)
    lights: defaultdict[str | None, list[Light]] = defaultdict(list)
    fans: defaultdict[str | None, list[Fan]] = defaultdict(list)
    shades: defaultdict[str | None, list[Shade]] = defaultdict(list)
    for device in found.devices:
        if not device.zone:
            continue
        if _is_light(device):
            # A light the hub will not tell of is shown as off, and can still be switched.
            level = bridge.level_of(answers, device) or 0
            brightness = level if device.kind == DIMMER else None
            lights[device.room_id].append(Light(device.id, device.name, level > 0, brightness))
        elif device.kind == FAN:
            speed = bridge.speed_of(answers, device)
            fans[device.room_id].append(Fan(device.id, device.name, speed))
        elif device.kind == SHADE:
            position = bridge.level_of(answers, device)
            shades[device.room_id].append(Shade(device.id, device.name, position))
    rooms = []
    for room_id, name in found.rooms.items():
        if not (room_id in lights or room_id in fans or room_id in shades):
            continue
        held = by_name(lights.get(room_id, []))
        # A room is as bright as its dimmers that are on are, on average.
        dimmers = [light for light in held if light.brightness is not None]
        lit = [light.brightness for light in dimmers if light.on]
        brightness = round(sum(lit) / len(lit)) if lit else 0 if dimmers else None
        room = Room(
            room_id,
            name,
            any(light.on for light in held),
            brightness,
            held,
            fans=by_name(fans.get(room_id, [])),
            shades=by_name(shades.get(room_id, [])),
        )
        rooms.append(room)
    return Overview(
        by_name(rooms),
        by_name(lights.get(None, [])),
        by_name([Scene(scene.id, scene.name) for scene in found.scenes]),
        by_name(fans.get(None, [])),
        by_name(shades.get(None, [])),
    )


def _inventory(connection: Connection) -> Inventory:
    """The hub's rooms and devices as they are now."""
    return bridge.inventory({url: connection.read(url) for url in ("/area", "/device")})


def _zone_of(connection: Connection, ident: str, kinds: tuple[str, ...], what: str) -> str:
    """What the device with an ID switches, if it is one of these kinds.

    Raises:
        CasetaUnknownError: the hub has no such device of those kinds.
    """
    for device in _inventory(connection).devices:
        if device.id == ident and device.kind in kinds and device.zone:
            return device.zone
    raise CasetaUnknownError(f"the Caséta hub has no {what} with that ID")


def _is_off(connection: Connection, light: Device) -> bool:
    """Whether a light is off, as far as the hub says."""
    return not bridge.level_of(bridge.zone_status(connection, light.zone or ""), light)


class CasetaHub:
    """The Caséta hub a profile is paired with. It is a `home.hubs.Hub`."""

    vendor = CasetaSettings.vendor
    name = NAMES[vendor]

    def __init__(self, settings: CasetaSettings) -> None:
        self._settings = settings

    def overview(self) -> Overview:
        return overview_of(_look(self._settings))

    @contextlib.contextmanager
    def _commanding(self) -> Iterator[Connection]:
        """A connection to tell the hub something by, after which the last look says nothing."""
        hub = bridge.connected(self._settings)
        with hub.connection() as connection:
            # Once the hub is this command's, so that no look can be under way.
            _looks.pop(hub.identity, None)
            yield connection

    def switch_room(self, room_id: str, on: bool | None, brightness: int | None) -> None:
        """A brightness moves the room's dimmers alone. Switching on leaves plug-in switches, which
        may have anything in them, and the lights that are on already. Off is for every light."""
        if on is None and brightness is None:
            return
        with self._commanding() as connection:
            found = _inventory(connection)
            lights = [each for each in found.devices if each.room_id == room_id and _is_light(each)]
            if not lights:
                if room_id in found.rooms:
                    raise UnusableChangeError("that room has no lights to switch")
                raise CasetaUnknownError("the Caséta hub has no room with that ID")
            if brightness is not None:
                lights = [light for light in lights if light.kind == DIMMER]
                if not lights:
                    raise UnusableChangeError("that room has no light that can be dimmed")
                level = brightness
            elif on:
                lights = [light for light in lights if light.kind != OUTLET]
                if not lights:
                    raise UnusableChangeError(
                        "that room has only plug-in switches, which switching a room on leaves "
                        "alone: switch them on one by one"
                    )
                lights = [light for light in lights if _is_off(connection, light)]
                level = 100
            else:
                level = 0
            # One that is refused keeps none of the others as they are.
            refused = []
            for light in lights:
                try:
                    bridge.go_to(connection, light.zone or "", level)
                except CasetaRefusedError as error:
                    refused.append(str(error))
        if refused:
            several = f"{len(refused)} of {len(lights)} lights were not switched"
            raise CasetaRefusedError(f"{several}: {refused[0]}")

    def switch_zone(self, zone_id: str, on: bool | None, brightness: int | None) -> None:
        # Lutron's "zone" is one output, which `_zone_of` finds: not a zone of Home Automation.
        raise CasetaUnknownError("a Caséta hub has no zones")

    def switch_light(self, light_id: str, on: bool | None, brightness: int | None) -> None:
        if on is None and brightness is None:
            return
        with self._commanding() as connection:
            devices = _inventory(connection).devices
            light = next(
                (each for each in devices if each.id == light_id and _is_light(each)), None
            )
            if light is None:
                raise CasetaUnknownError("the Caséta hub has no light with that ID")
            if brightness is not None:
                if light.kind != DIMMER:
                    raise UnusableChangeError("that light can't be dimmed")
                level = brightness
            elif on:
                if not _is_off(connection, light):
                    return  # it keeps the brightness it has
                level = 100
            else:
                level = 0
            bridge.go_to(connection, light.zone or "", level)

    def recall_scene(self, scene_id: str) -> None:
        with self._commanding() as connection:
            found = bridge.inventory({"/virtualbutton": connection.read("/virtualbutton")})
            # Only a scene's button is pressed, not any button the hub has.
            if not any(scene.id == scene_id for scene in found.scenes):
                raise CasetaUnknownError("the Caséta hub has no scene with that ID")
            bridge.press(connection, scene_id)

    def set_fan(self, fan_id: str, speed: Speed) -> None:
        with self._commanding() as connection:
            bridge.set_speed(connection, _zone_of(connection, fan_id, (FAN,), "fan"), speed)

    def set_shade(self, shade_id: str, position: int) -> None:
        with self._commanding() as connection:
            zone = _zone_of(connection, shade_id, (SHADE,), "shade")
            bridge.go_to(connection, zone, position)

    def stop_shade(self, shade_id: str) -> None:
        with self._commanding() as connection:
            bridge.stop(connection, _zone_of(connection, shade_id, (SHADE,), "shade"))
