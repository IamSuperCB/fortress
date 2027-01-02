"""A paired bridge as a hub of Home Automation: its rooms, zones, lights and scenes."""

import re
from collections import defaultdict
from typing import Any

from iamsupercb.home.hubs import NAMES
from iamsupercb.home.model import Light, Overview, Room, Scene, Speed, Zone, by_name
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
    """What all of a bridge's resources say its rooms, zones, lights and scenes are."""
    by_type: defaultdict[str, dict[str, dict[str, Any]]] = defaultdict(dict)
    for item in items:
        kind, ident = item.get("type"), item.get("id")
        if isinstance(kind, str) and isinstance(ident, str) and _ID.fullmatch(ident):
            by_type[kind][ident] = item

    # A light belongs to a device. A room lists devices or lights, and a zone lights.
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

    def grouped[Group: Room | Zone](kind: type[Group], ident: str, item: dict[str, Any]) -> Group:
        """A room or a zone, with its lights and scenes."""
        inside = {found for found in _refs(item, "children", "light") if found in lights}
        for device in _refs(item, "children", "device"):
            inside.update(of_device.get(device, []))
        held = by_name([lights[found] for found in inside])
        # Its lights switched as one, which says how they are.
        together = next(
            (
                by_type["grouped_light"][found]
                for found in _refs(item, "services", "grouped_light")
                if found in by_type["grouped_light"]
            ),
            {},
        )
        on = _on(together) if together else any(light.on for light in held)
        name = _name(item, kind.__name__.lower())
        return kind(ident, name, on, _percent(together), held, by_name(scenes[ident]))

    rooms = [grouped(Room, ident, item) for ident, item in by_type["room"].items()]
    zones = [grouped(Zone, ident, item) for ident, item in by_type["zone"].items()]
    # A room places a light; a zone, which crosses rooms, does not.
    placed = {light.id for room in rooms for light in room.lights}
    others = [light for ident, light in lights.items() if ident not in placed]
    return Overview(by_name(rooms), by_name(others), zones=by_name(zones))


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
        self._switch_together("room", room_id, on, brightness)

    def switch_zone(self, zone_id: str, on: bool | None, brightness: int | None) -> None:
        self._switch_together("zone", zone_id, on, brightness)

    def _switch_together(
        self, kind: str, ident: str, on: bool | None, brightness: int | None
    ) -> None:
        """Switch or dim a room or a zone through its group of lights."""
        bridge = connected(self._settings)
        found = one(bridge, kind, _checked(ident))
        groups = _refs(found, "services", "grouped_light")
        if not groups:
            raise HueError(f"that {kind} has no lights that can be switched")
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
