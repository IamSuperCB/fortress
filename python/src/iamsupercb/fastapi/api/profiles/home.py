"""`/api/profiles/{profile}/home`: the rooms, zones, lights, fans, shades and scenes of the
profile's hubs, and switching and moving them.

Everyone signed in may do both, in a profile that has a home vendor switched on. What it takes to
reach a hub is the server account's to set.
"""

import contextlib
from collections.abc import Iterator

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, StrictBool

from iamsupercb.errors import ConfigInvalidError
from iamsupercb.fastapi.api.body import RequestBody
from iamsupercb.fastapi.api.profiles.scope import Profile, profile_folder, readable_settings
from iamsupercb.fastapi.auth.dependencies import Who
from iamsupercb.home.errors import (
    HomeError,
    NotSetUpError,
    UnknownTargetError,
    UnusableChangeError,
)
from iamsupercb.home.hubs import NAMES, Hub, hub, hub_vendors, wanted
from iamsupercb.home.model import Fan, Light, Room, Scene, Shade, Speed, Zone
from iamsupercb.log import get_logger

logger = get_logger(__name__)
# The profile must be there, also for a route that asks nothing of it.
router = APIRouter(dependencies=[Depends(profile_folder)])


class HubView(BaseModel):
    """One hub and what it has."""

    vendor: str
    name: str
    #: Why nothing of it is here, if it could not be asked.
    problem: str | None = None
    rooms: list[Room] = []
    other_lights: list[Light] = []
    #: The scenes of the whole home.
    scenes: list[Scene] = []
    other_fans: list[Fan] = []
    other_shades: list[Shade] = []
    #: Groups of lights across rooms, which are in their rooms too.
    zones: list[Zone] = []


class Home(BaseModel):
    """The hubs of a profile: none while it has no home vendor switched on."""

    hubs: list[HubView]


class Change(RequestBody):
    """What to make of a room, a zone or a light: at least one of the two."""

    on: StrictBool | None = None
    #: In percent. It switches on.
    brightness: int | None = Field(None, ge=1, le=100)


class FanChange(RequestBody):
    """How fast a fan is to turn."""

    speed: Speed


class ShadeChange(RequestBody):
    """How far open a shade is to be, in percent: 0 closes it."""

    position: int = Field(ge=0, le=100)


@contextlib.contextmanager
def _asking() -> Iterator[None]:
    """Answer what was refused with its status, and `502` for what the hub would not or could not
    do."""
    with readable_settings():
        try:
            yield
        except UnknownTargetError as error:
            raise HTTPException(404, str(error)) from None
        except NotSetUpError as error:
            raise HTTPException(409, str(error)) from None
        except UnusableChangeError as error:
            raise HTTPException(422, str(error)) from None
        except HomeError as error:
            raise HTTPException(502, str(error)) from None


def _view(found: Hub) -> HubView:
    """A hub as it is now. One that can't be asked says why, and the others are still told of."""
    view = HubView(vendor=found.vendor, name=found.name)
    try:
        has = found.overview()
    except HomeError as error:
        view.problem = str(error)
    else:
        view.rooms, view.other_lights, view.scenes = has.rooms, has.other_lights, has.scenes
        view.other_fans, view.other_shades = has.other_fans, has.other_shades
        view.zones = has.zones
    return view


def _listed(profile: str, vendor: str) -> HubView:
    """One hub of the list of all of them, which a settings document that does not fit must not
    keep from being told."""
    try:
        found = hub(vendor, profile)
    except ConfigInvalidError as error:  # its message holds no value and no path
        return HubView(vendor=vendor, name=NAMES[vendor], problem=str(error))
    return _view(found)


@router.get("")
def home(profile: Profile) -> Home:
    """Every hub of the profile, with all it has."""
    with _asking():
        return Home(hubs=[_listed(profile, vendor) for vendor in hub_vendors(profile)])


@router.get("/{vendor}")
def home_hub(profile: Profile, vendor: str) -> HubView:
    """One hub of the profile. The others are not asked, so a slow one holds nothing up."""
    with _asking():
        return _view(hub(vendor, profile))


def _done(who: Who, profile: str, vendor: str, what: str, ident: str) -> None:
    """Say in the log who changed what. IDs only: names can tell of the people who live there."""
    logger.info("Home: %s %s of %s %s by %s", what, ident, vendor, profile, who.subject)


@router.put("/{vendor}/rooms/{room_id}", status_code=204)
def switch_room(profile: Profile, vendor: str, room_id: str, body: Change, who: Who) -> None:
    """Switch or dim every light of a room."""
    with _asking():
        change = wanted(body.on, body.brightness)
        hub(vendor, profile).switch_room(room_id, *change)
    _done(who, profile, vendor, "room switched", room_id)


@router.put("/{vendor}/zones/{zone_id}", status_code=204)
def switch_zone(profile: Profile, vendor: str, zone_id: str, body: Change, who: Who) -> None:
    """Switch or dim every light of a zone."""
    with _asking():
        change = wanted(body.on, body.brightness)
        hub(vendor, profile).switch_zone(zone_id, *change)
    _done(who, profile, vendor, "zone switched", zone_id)


@router.put("/{vendor}/lights/{light_id}", status_code=204)
def switch_light(profile: Profile, vendor: str, light_id: str, body: Change, who: Who) -> None:
    """Switch or dim one light."""
    with _asking():
        change = wanted(body.on, body.brightness)
        hub(vendor, profile).switch_light(light_id, *change)
    _done(who, profile, vendor, "light switched", light_id)


@router.post("/{vendor}/scenes/{scene_id}/recall", status_code=204)
def recall_scene(profile: Profile, vendor: str, scene_id: str, who: Who) -> None:
    """Set lights as a scene saved them."""
    with _asking():
        hub(vendor, profile).recall_scene(scene_id)
    _done(who, profile, vendor, "scene recalled", scene_id)


@router.put("/{vendor}/fans/{fan_id}", status_code=204)
def set_fan(profile: Profile, vendor: str, fan_id: str, body: FanChange, who: Who) -> None:
    """Set how fast a fan turns, or turn it off."""
    with _asking():
        hub(vendor, profile).set_fan(fan_id, body.speed)
    _done(who, profile, vendor, "fan set", fan_id)


@router.put("/{vendor}/shades/{shade_id}", status_code=204)
def set_shade(profile: Profile, vendor: str, shade_id: str, body: ShadeChange, who: Who) -> None:
    """Move a shade until it is this far open."""
    with _asking():
        hub(vendor, profile).set_shade(shade_id, body.position)
    _done(who, profile, vendor, "shade moved", shade_id)


@router.post("/{vendor}/shades/{shade_id}/stop", status_code=204)
def stop_shade(profile: Profile, vendor: str, shade_id: str, who: Who) -> None:
    """Stop a shade where it is."""
    with _asking():
        hub(vendor, profile).stop_shade(shade_id)
    _done(who, profile, vendor, "shade stopped", shade_id)
