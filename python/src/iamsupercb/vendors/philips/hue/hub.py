"""A paired bridge as a hub of Home Automation: its rooms, lights and scenes."""

import re
from collections import defaultdict
from typing import Any

from iamsupercb.home.hubs import NAMES
from iamsupercb.home.model import Light, Overview, Room, Scene, Speed, by_name
from iamsupercb.vendors.base import plain
from iamsupercb.vendors.philips.hue.bridge import change, connected, one, resources
from iamsupercb.vendors.philips.hue.errors import HueError, HueUnknownError
from iamsupercb.vendors.philips.hue.settings import HueSettings

#: A resource's ID. Only one of this shape is put into an address.
_ID = re.compile(r"[0-9a-fA-F]{8}(-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}")
_LONGEST_NAME = 100


def _checked(ident: str) -> str:
    """An ID that can be asked for."""
    if not _ID.fullmatch(ident):
        raise HueUnknownError("the Hue bridge has nothing with that ID")
    return ident


def _part(item: dict[str, Any], name: str) -> dict[str, Any]:
    """An object inside a resource, empty if there is none."""
    found = item.get(name)
    return found if isinstance(found, dict) else {}


def _refs(item: dict[str, Any], name: str, kind: str) -> list[str]:
    """The IDs of one type that a resource's list of references holds."""
    found = item.get(name)
    return [
        each["rid"]
        for each in (found if isinstance(found, list) else [])
        if isinstance(each, dict) and each.get("rtype") == kind and isinstance(each.get("rid"), str)
    ]


def _name(item: dict[str, Any], otherwise: str) -> str:
    return plain(_part(item, "metadata").get("name"), _LONGEST_NAME) or otherwise


def _on(item: dict[str, Any]) -> bool:
    return _part(item, "on").get("on") is True


def _percent(item: dict[str, Any]) -> int | None:
    """How bright a resource says it is, or None if it can't be dimmed."""
    value = _part(item, "dimming").get("brightness")
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    if not value > 0:
        return 0
    # A light dimmed to under 1% is still on.
    return 100 if value >= 100 else max(1, round(value))


def overview_of(items: list[dict[str, Any]]) -> Overview:
    """What all of a bridge's resources say its rooms, lights and scenes are."""
    by_type: defaultdict[str, dict[str, dict[str, Any]]] = defaultdict(dict)
    for item in items:
        kind, ident = item.get("type"), item.get("id")
        if isinstance(kind, str) and isinstance(ident, str) and _ID.fullmatch(ident):
            by_type[kind][ident] = item

    # A light belongs to a device, and a room lists devices or lights.
    lights: dict[str, Light] = {}
    of_device: defaultdict[str, list[str]] = defaultdict(list)
    for ident, item in by_type["light"].items():
        owner = _part(item, "owner").get("rid")
        device = by_type["device"].get(owner, {}) if isinstance(owner, str) else {}
        name = _name(item, _name(device, "light"))
        lights[ident] = Light(ident, name, _on(item), _percent(item))
        if isinstance(owner, str):
            of_device[owner].append(ident)

    scenes: defaultdict[str, list[Scene]] = defaultdict(list)
    for ident, item in by_type["scene"].items():
        group = _part(item, "group").get("rid")
        if isinstance(group, str):
            scenes[group].append(Scene(ident, _name(item, "scene")))

    rooms, placed = [], set()
    for ident, item in by_type["room"].items():
        inside = {found for found in _refs(item, "children", "light") if found in lights}
        for device in _refs(item, "children", "device"):
            inside.update(of_device.get(device, []))
        placed |= inside
        held = by_name([lights[found] for found in inside])
        # The room's lights switched as one.
        group = next(
            (
                by_type["grouped_light"][found]
                for found in _refs(item, "services", "grouped_light")
                if found in by_type["grouped_light"]
            ),
            {},
        )
        on = _on(group) if group else any(light.on for light in held)
        rooms.append(
            Room(ident, _name(item, "room"), on, _percent(group), held, by_name(scenes[ident]))
        )
    others = [light for ident, light in lights.items() if ident not in placed]
    return Overview(by_name(rooms), by_name(others))


def _asked(on: bool | None, brightness: int | None) -> dict[str, Any]:
    """The body that switches or dims a light or a group of them."""
    body: dict[str, Any] = {}
    if on is not None:
        body["on"] = {"on": on}
    if brightness is not None:
        body["dimming"] = {"brightness": brightness}
    return body


class HueHub:
    """The bridge a profile is paired with. It is a `home.hubs.Hub`."""

    vendor = HueSettings.vendor
    name = NAMES[vendor]

    def __init__(self, settings: HueSettings) -> None:
        self._settings = settings

    def overview(self) -> Overview:
        return overview_of(resources(connected(self._settings)))

    def switch_room(self, room_id: str, on: bool | None, brightness: int | None) -> None:
        bridge = connected(self._settings)
        room = one(bridge, "room", _checked(room_id))
        groups = _refs(room, "services", "grouped_light")
        if not groups:
            raise HueError("that room has no lights that can be switched")
        change(bridge, "grouped_light", _checked(groups[0]), _asked(on, brightness))

    def switch_light(self, light_id: str, on: bool | None, brightness: int | None) -> None:
        bridge = connected(self._settings)
        change(bridge, "light", _checked(light_id), _asked(on, brightness))

    def recall_scene(self, scene_id: str) -> None:
        bridge = connected(self._settings)
        change(bridge, "scene", _checked(scene_id), {"recall": {"action": "active"}})

    def set_fan(self, fan_id: str, speed: Speed) -> None:
        raise HueUnknownError("a Hue bridge has no fans")

    def set_shade(self, shade_id: str, position: int) -> None:
        raise HueUnknownError("a Hue bridge has no shades")

    def stop_shade(self, shade_id: str) -> None:
        raise HueUnknownError("a Hue bridge has no shades")
