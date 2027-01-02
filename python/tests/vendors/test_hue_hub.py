"""A paired bridge as a hub: what it has, and switching it."""

import pytest

from iamsupercb import paths
from iamsupercb.home.errors import HomeError, NotSetUpError, UnknownTargetError
from iamsupercb.home.model import Light, Overview, Scene, Zone
from iamsupercb.vendors.philips.hue import pairing
from iamsupercb.vendors.philips.hue.hub import HueHub, overview_of
from iamsupercb.vendors.philips.hue.settings import HueSettings
from vendors.hue_bridge import (
    BOOKSHELF,
    BRIGHT,
    CEILING,
    COUNTER,
    DESK,
    EVERYWHERE,
    KITCHEN,
    KITCHEN_LIGHTS,
    OFFICE,
    OFFICE_LIGHTS,
    OFFICE_RELAX,
    RELAX,
    UPSTAIRS,
    UPSTAIRS_LIGHTS,
    StandIn,
    bridge,
    house,
    uid,
)

__all__ = ["bridge"]


@pytest.fixture(autouse=True)
def solitude() -> None:
    paths.use_app("solitude")


@pytest.fixture
def hub(bridge: StandIn) -> HueHub:
    """A hub paired with the stand-in, which has forgotten the pairing."""
    hub = HueHub(pairing.pair(pairing.asked_of("127.0.0.1", bridge.port), wait=1))
    bridge.asked.clear()
    return hub


def test_the_rooms_hold_their_lights_and_scenes_by_name(hub: HueHub, bridge: StandIn) -> None:
    found = hub.overview()
    kitchen, office = found.rooms
    assert (kitchen.id, kitchen.name, kitchen.on, kitchen.brightness) == (
        KITCHEN,
        "Kitchen",
        True,
        80,
    )
    assert kitchen.lights == [
        Light(CEILING, "Ceiling", True, 80),
        Light(COUNTER, "Counter", False, None),
    ]
    assert kitchen.scenes == [Scene(BRIGHT, "Bright"), Scene(RELAX, "Relax")]
    # A light listed by itself, dimmed to under 1%, and a group that can't be dimmed.
    assert (office.id, office.on, office.brightness) == (OFFICE, True, None)
    assert office.lights == [Light(BOOKSHELF, "Bookshelf", True, 1)]
    assert office.scenes == [Scene(OFFICE_RELAX, "Relax")]
    assert found.other_lights == [Light(DESK, "desk", False, 40)]
    # All of it in one request.
    assert [(each.method, each.path) for each in bridge.asked] == [("GET", "/clip/v2/resource")]


def test_a_room_is_switched_through_its_group_of_lights(hub: HueHub, bridge: StandIn) -> None:
    hub.switch_room(KITCHEN, False, None)
    hub.switch_room(OFFICE, True, 25)
    assert bridge.changes() == [
        (f"grouped_light/{KITCHEN_LIGHTS}", {"on": {"on": False}}),
        (f"grouped_light/{OFFICE_LIGHTS}", {"on": {"on": True}, "dimming": {"brightness": 25}}),
    ]


def test_a_zone_holds_lights_of_several_rooms_and_of_none(hub: HueHub, bridge: StandIn) -> None:
    found = hub.overview()
    assert found.zones == [
        Zone(
            UPSTAIRS,
            "Upstairs",
            True,
            20,
            [
                Light(BOOKSHELF, "Bookshelf", True, 1),
                Light(COUNTER, "Counter", False, None),
                Light(DESK, "desk", False, 40),
            ],
            [Scene(EVERYWHERE, "Everywhere")],
        )
    ]
    # Each stays where it was.
    assert [light.id for light in found.other_lights] == [DESK]
    assert [[light.id for light in room.lights] for room in found.rooms] == [
        [CEILING, COUNTER],
        [BOOKSHELF],
    ]


def test_a_zone_is_switched_through_its_group_of_lights(hub: HueHub, bridge: StandIn) -> None:
    hub.switch_zone(UPSTAIRS, False, None)
    hub.switch_zone(UPSTAIRS, True, 25)
    assert bridge.changes() == [
        (f"grouped_light/{UPSTAIRS_LIGHTS}", {"on": {"on": False}}),
        (f"grouped_light/{UPSTAIRS_LIGHTS}", {"on": {"on": True}, "dimming": {"brightness": 25}}),
    ]
    bridge.resources[UPSTAIRS]["services"] = []
    with pytest.raises(HomeError, match="that zone has no lights that can be switched"):
        hub.switch_zone(UPSTAIRS, True, None)
    assert len(bridge.changes()) == 2


def test_a_zone_without_a_group_or_a_name_goes_by_its_lights() -> None:
    odd = house()
    odd[UPSTAIRS] |= {"metadata": None, "services": "nonsense"}
    [zone] = overview_of(list(odd.values())).zones
    assert (zone.name, zone.on, zone.brightness, len(zone.lights)) == ("zone", True, None, 3)


def test_a_light_is_switched_and_a_scene_recalled(hub: HueHub, bridge: StandIn) -> None:
    hub.switch_light(DESK, True, None)
    hub.switch_light(DESK, None, 70)
    hub.recall_scene(RELAX)
    assert bridge.changes() == [
        (f"light/{DESK}", {"on": {"on": True}}),
        (f"light/{DESK}", {"dimming": {"brightness": 70}}),
        (f"scene/{RELAX}", {"recall": {"action": "active"}}),
    ]


@pytest.mark.parametrize("ident", ["../../api/config", "", "desk", uid(21) + "/x", uid(21) + "\n"])
def test_what_is_no_id_never_reaches_the_bridge(hub: HueHub, bridge: StandIn, ident: str) -> None:
    for ask in (
        lambda: hub.switch_room(ident, True, None),
        lambda: hub.switch_zone(ident, True, None),
        lambda: hub.switch_light(ident, True, None),
        lambda: hub.recall_scene(ident),
    ):
        with pytest.raises(UnknownTargetError, match="nothing with that ID"):
            ask()
    assert bridge.asked == []


def test_an_id_the_bridge_does_not_have_is_unknown(hub: HueHub, bridge: StandIn) -> None:
    for ask in (
        lambda: hub.switch_room(uid(99), True, None),
        # A light is no room, and a room no light and no zone.
        lambda: hub.switch_room(CEILING, True, None),
        lambda: hub.switch_zone(KITCHEN, True, None),
        lambda: hub.switch_room(UPSTAIRS, True, None),
        lambda: hub.switch_light(KITCHEN, True, None),
        lambda: hub.recall_scene(uid(99)),
    ):
        with pytest.raises(UnknownTargetError):
            ask()
    bridge.scripted.append((200, {"errors": [], "data": []}))
    with pytest.raises(UnknownTargetError):
        hub.switch_room(KITCHEN, True, None)


def test_a_room_with_nothing_to_switch_says_so(hub: HueHub, bridge: StandIn) -> None:
    bridge.resources[KITCHEN]["services"] = []
    with pytest.raises(HomeError, match="no lights that can be switched"):
        hub.switch_room(KITCHEN, True, None)
    assert bridge.changes() == []


def test_a_problem_the_bridge_reports_is_passed_on(hub: HueHub, bridge: StandIn) -> None:
    said = "device (light) has communication issues, command may not have effect"
    bridge.scripted.append((207, {"errors": [{"description": said}], "data": [{"rid": DESK}]}))
    with pytest.raises(HomeError, match="reports: device \\(light\\) has communication"):
        hub.switch_light(DESK, True, None)


def test_a_bridge_that_is_not_paired_says_so() -> None:
    with pytest.raises(NotSetUpError, match="no Hue bridge is paired"):
        HueHub(HueSettings()).overview()


def test_what_a_bridge_says_oddly_is_left_out_or_made_safe() -> None:
    odd = house()
    odd[KITCHEN]["metadata"] = {"name": "Kit\x1b[31mchen" + "n" * 200}
    odd[KITCHEN]["children"] = [{"rtype": "device", "rid": ["a list"]}, "nonsense", None]
    odd[KITCHEN]["services"] = "nonsense"
    odd[CEILING]["metadata"] = None
    odd[CEILING]["owner"] = {"rid": {"not": "text"}}
    odd[CEILING]["dimming"] = {"brightness": 10**400}
    odd[COUNTER]["dimming"] = {"brightness": float("nan")}
    odd[DESK]["dimming"] = {"brightness": True}
    odd[DESK]["on"] = {"on": "yes"}
    odd[BOOKSHELF]["metadata"] = {}
    odd[RELAX]["group"] = None
    items = [*odd.values(), {"type": "light", "id": "not an id"}, {"type": 7, "id": uid(99)}, {}]
    found = overview_of(items)
    kitchen = next(room for room in found.rooms if room.id == KITCHEN)
    assert kitchen.name.startswith("Kit?[31mchen") and len(kitchen.name) == 100
    assert (kitchen.on, kitchen.brightness, kitchen.lights) == (False, None, [])
    assert [scene.id for scene in kitchen.scenes] == [BRIGHT]
    others = {light.id: light for light in found.other_lights}
    assert others[CEILING] == Light(CEILING, "light", True, 100)
    assert others[COUNTER].brightness == 0
    assert (others[DESK].on, others[DESK].brightness) == (False, None)
    office = next(room for room in found.rooms if room.id == OFFICE)
    # A light without a name of its own takes its device's.
    assert [light.name for light in office.lights] == ["Bookshelf"]


def test_an_empty_bridge_has_nothing() -> None:
    assert overview_of([]) == Overview([], [])
