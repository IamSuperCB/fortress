"""What any home system has: rooms, the lights, fans and shades in them, zones of lights across
rooms, and scenes. All of it is as the hub last told of it."""

from dataclasses import dataclass, field
from enum import StrEnum


class Speed(StrEnum):
    """How fast a fan turns, slowest first."""

    OFF = "off"
    LOW = "low"
    MEDIUM = "medium"
    MEDIUM_HIGH = "medium-high"
    HIGH = "high"


@dataclass(frozen=True)
class Light:
    """One light."""

    id: str
    name: str
    on: bool
    #: In percent, or None for a light that can't be dimmed.
    brightness: int | None = None


@dataclass(frozen=True)
class Fan:
    """One fan."""

    id: str
    name: str
    #: None if the hub did not say.
    speed: Speed | None = None


@dataclass(frozen=True)
class Shade:
    """One shade or blind."""

    id: str
    name: str
    #: How far open in percent, 0 being closed, or None if the hub did not say.
    position: int | None = None


@dataclass(frozen=True)
class Scene:
    """A saved setting of lights: a room's, a zone's, or the whole home's."""

    id: str
    name: str


@dataclass(frozen=True)
class Room:
    """A room and what is in it. Switching or dimming a room is for its lights alone."""

    id: str
    name: str
    #: Whether any of its lights is on.
    on: bool
    brightness: int | None = None
    lights: list[Light] = field(default_factory=list)
    scenes: list[Scene] = field(default_factory=list)
    fans: list[Fan] = field(default_factory=list)
    shades: list[Shade] = field(default_factory=list)


@dataclass(frozen=True)
class Zone:
    """Lights grouped across rooms, and switched or dimmed as one. Each stays in its room too."""

    id: str
    name: str
    #: Whether any of its lights is on.
    on: bool
    brightness: int | None = None
    lights: list[Light] = field(default_factory=list)
    scenes: list[Scene] = field(default_factory=list)


@dataclass(frozen=True)
class Overview:
    """All that a hub has."""

    rooms: list[Room] = field(default_factory=list)
    #: The lights that are in no room.
    other_lights: list[Light] = field(default_factory=list)
    #: The scenes of the whole home. A room's or a zone's own are in it.
    scenes: list[Scene] = field(default_factory=list)
    other_fans: list[Fan] = field(default_factory=list)
    other_shades: list[Shade] = field(default_factory=list)
    #: A zone places no light: each of its lights is in a room, or among those in none.
    zones: list[Zone] = field(default_factory=list)


def by_name[Named: Light | Fan | Shade | Room | Zone | Scene](found: list[Named]) -> list[Named]:
    """In the order they are shown in: by name, in any case."""
    return sorted(found, key=lambda each: (each.name.casefold(), each.id))
