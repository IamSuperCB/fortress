"""A Caséta hub as a hub of Home Automation: its rooms, lights and scenes, and switching them."""

import logging
import threading
import time
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

import pytest

from iamsupercb import config, paths
from iamsupercb.home.errors import UnusableChangeError
from iamsupercb.home.model import Fan, Light, Room, Scene, Shade, Speed
from iamsupercb.vendors.lutron.caseta import hub as shared
from iamsupercb.vendors.lutron.caseta.errors import (
    CasetaError,
    CasetaNotPairedError,
    CasetaRefusedError,
    CasetaUnknownError,
)
from iamsupercb.vendors.lutron.caseta.hub import CasetaHub, overview_of
from iamsupercb.vendors.lutron.caseta.settings import CasetaSettings
from vendors.caseta_hub import StandIn, hub, reply

__all__ = ["hub"]

#: The stand-in's rooms, lights and buttons by number. A device's number is its ID; what is
#: switched is its zone, which is numbered otherwise.
KITCHEN, LIVING, BEDROOM = "2", "3", "4"
CEILING, PANTRY, COFFEE, FAN, BLIND, GARAGE, PORCH = "2", "3", "4", "5", "6", "9", "10"


@pytest.fixture(autouse=True)
def solitude() -> Iterator[None]:
    """Choose the app, and put the log level back."""
    library = logging.getLogger("iamsupercb")
    before = library.level
    paths.use_app("solitude")
    yield
    library.setLevel(before)


def paired(found: StandIn, scope: paths.Scope = None) -> CasetaHub:
    """The stand-in as a hub of a profile that is paired with it."""
    given = found.pairing_data()
    values = {"host": "127.0.0.1", "port": found.port, "private_key": given["key"]}
    values |= {"certificate": given["cert"], "hub_ca": given["ca"]}
    config.save_config("vendor_lutron_caseta", values, scope)
    return CasetaHub(CasetaSettings.load(scope))


def level(found: StandIn, zone: int, value: int) -> None:
    found.house[f"/zone/{zone}/status"]["ZoneStatus"]["Level"] = value


def kitchen(found: CasetaHub) -> Room:
    return next(room for room in found.overview().rooms if room.name == "Kitchen")


def add(found: StandIn, number: int, name: str, kind: str, room: int, zone: int, at: int) -> None:
    """One more device, with the level of its zone."""
    device = {"href": f"/device/{number}", "Name": name, "DeviceType": kind}
    device |= {"AssociatedArea": {"href": f"/area/{room}"}}
    device |= {"LocalZones": [{"href": f"/zone/{zone}"}]}
    found.house["/device"]["Devices"].append(device)
    found.house[f"/zone/{zone}/status"] = {"ZoneStatus": {"Level": at}}


def test_the_overview_is_the_rooms_what_is_in_them_and_the_scenes(hub: StandIn) -> None:
    found = paired(hub).overview()
    # A room with no light is neither on nor dimmed. The living room also holds blinds that only
    # tilt, a remote and a garage door, none of which is shown.
    assert found.rooms == [
        Room(BEDROOM, "Bedroom", False, None, fans=[Fan(FAN, "Fan", Speed.MEDIUM)]),
        Room(
            KITCHEN,
            "Kitchen",
            True,
            50,
            [
                Light(CEILING, "Ceiling", True, 50),
                Light(COFFEE, "Coffee", True, None),
                Light(PANTRY, "Pantry", False, None),
            ],
        ),
        Room(LIVING, "Living Room", False, None, shades=[Shade(BLIND, "Blind", 100)]),
    ]
    assert found.other_lights == [Light(PORCH, "Porch", False, 0)]
    assert found.scenes == [Scene("1", "Arriving"), Scene("4", "Leaving")]
    # Only what is shown is asked how it is: not the tilting blind nor the garage door.
    asked = [url.split("/")[2] for url in hub.urls() if url.startswith("/zone")]
    assert asked == ["1", "2", "3", "4", "5", "8"]


def test_a_room_is_as_bright_as_its_lit_dimmers_are_on_average(hub: StandIn) -> None:
    add(hub, 20, "Lamp", "PlugInDimmer", 2, 20, 81)
    add(hub, 21, "Sconce", "WallDimmer", 2, 21, 0)
    room = kitchen(paired(hub))
    assert (room.on, room.brightness) == (True, 66)  # 50 and 81; the dark one is not counted
    for zone in (1, 2, 3, 20):
        level(hub, zone, 0)
    room = kitchen(paired(hub))
    assert (room.on, room.brightness) == (False, 0)
    # With no dimmer there is nothing to slide.
    hub.house["/device"]["Devices"] = [
        each for each in hub.house["/device"]["Devices"] if "Dimmer" not in each["DeviceType"]
    ]
    assert kitchen(paired(hub)).brightness is None


@pytest.mark.parametrize(
    ("status", "on", "brightness"),
    [
        ({"Level": 0.4}, True, 1),
        ({"Level": 99.6}, True, 100),
        ({"Level": 101}, False, 0),
        ({"Level": float("nan")}, False, 0),
        ({"Level": True}, False, 0),
        ({"SwitchedLevel": "On"}, True, 100),
        ({"SwitchedLevel": "Off"}, False, 0),
        ({"SwitchedLevel": {}}, False, 0),
        (None, False, 0),
    ],
)
def test_a_level_told_oddly_or_not_at_all(status, on: bool, brightness: int) -> None:
    device = {"href": "/device/1", "DeviceType": "WallDimmer", "LocalZones": [{"href": "/zone/1"}]}
    answers = {"/device": {"Devices": [device]}, "/zone/1/status": {"ZoneStatus": status}}
    [light] = overview_of(answers).other_lights
    assert (light.on, light.brightness) == (on, brightness)


def test_switching_a_room_on_leaves_plugs_and_what_is_lit_already(hub: StandIn) -> None:
    add(hub, 20, "Lamp", "PlugInDimmer", 2, 20, 0)
    level(hub, 3, 0)  # the coffee maker's plug
    paired(hub).switch_room(KITCHEN, True, None)
    # The pantry and the lamp; not the ceiling, lit at 50, nor the plug.
    assert hub.commands() == [("zone 2", 100), ("zone 20", 100)]


def test_switching_a_room_off_is_for_every_light_and_nothing_else(hub: StandIn) -> None:
    add(hub, 20, "Blind", "SerenaRollerShade", 2, 20, 100)
    add(hub, 21, "Ceiling fan", "CasetaFanSpeedController", 2, 21, 50)
    add(hub, 22, "Fire", "CCO", 2, 22, 100)
    paired(hub).switch_room(KITCHEN, False, None)
    assert sorted(hub.commands()) == [("zone 1", 0), ("zone 2", 0), ("zone 3", 0)]


def test_a_rooms_brightness_moves_its_dimmers_alone(hub: StandIn) -> None:
    add(hub, 20, "Lamp", "PlugInDimmer", 2, 20, 0)
    paired(hub).switch_room(KITCHEN, True, 30)
    assert hub.commands() == [("zone 1", 30), ("zone 20", 30)]


def test_a_room_that_can_not_be_switched_as_asked_says_why(hub: StandIn) -> None:
    add(hub, 20, "Heater", "PlugInSwitch", 3, 20, 0)
    found = paired(hub)
    with pytest.raises(UnusableChangeError, match="only plug-in switches"):
        found.switch_room(LIVING, True, None)
    with pytest.raises(UnusableChangeError, match="no light that can be dimmed"):
        found.switch_room(LIVING, True, 40)
    # The bedroom has a fan, which is no light.
    with pytest.raises(UnusableChangeError, match="no lights to switch"):
        found.switch_room(BEDROOM, False, None)
    # There is no such room as the home itself.
    for room in ("1", "99", "../2"):
        with pytest.raises(CasetaUnknownError):
            found.switch_room(room, False, None)
    assert hub.commands() == []
    found.switch_room(LIVING, False, None)  # off is for plugs too
    assert hub.commands() == [("zone 20", 0)]


def test_a_refused_light_keeps_no_other_on(hub: StandIn) -> None:
    found = paired(hub)
    refuse = lambda asked: reply(asked, {"Message": "busy"}, "503 Busy")
    usual = lambda asked: reply(asked, hub.house[asked["Header"]["Url"]])
    hub.scripted = [usual, usual, refuse]  # the areas, the devices, then the first command
    with pytest.raises(CasetaRefusedError, match="1 of 3 lights were not switched: .*busy"):
        found.switch_room(KITCHEN, False, None)
    assert len(hub.commands()) == 3


def test_one_light_is_switched_or_dimmed(hub: StandIn) -> None:
    found = paired(hub)
    found.switch_light(CEILING, True, 70)
    found.switch_light(CEILING, False, None)
    found.switch_light(COFFEE, False, None)
    found.switch_light(PORCH, True, None)  # it is off
    assert hub.commands() == [("zone 1", 70), ("zone 1", 0), ("zone 3", 0), ("zone 8", 100)]


def test_switching_on_a_light_that_is_on_keeps_its_brightness(hub: StandIn) -> None:
    paired(hub).switch_light(CEILING, True, None)
    assert hub.commands() == []


@pytest.mark.parametrize("ident", [FAN, BLIND, GARAGE, "1", "7", "8", "99", "1/../2", ""])
def test_a_light_command_reaches_nothing_but_a_light(hub: StandIn, ident: str) -> None:
    with pytest.raises(CasetaUnknownError):
        paired(hub).switch_light(ident, False, None)
    assert hub.commands() == []


def test_what_only_switches_can_not_be_dimmed(hub: StandIn) -> None:
    with pytest.raises(UnusableChangeError, match="can't be dimmed"):
        paired(hub).switch_light(PANTRY, True, 40)
    assert hub.commands() == []


def test_asking_nothing_of_a_room_or_a_light_leaves_it_as_it_is(hub: StandIn) -> None:
    found = paired(hub)
    found.switch_room(KITCHEN, None, None)
    found.switch_light(CEILING, None, None)
    assert hub.asked == []


def test_a_caseta_hub_has_no_zones(hub: StandIn) -> None:
    found = paired(hub)
    with pytest.raises(CasetaUnknownError, match="no zones"):
        found.switch_zone("1", True, None)
    assert hub.asked == []
    assert found.overview().zones == []


def test_only_a_scenes_button_is_pressed(hub: StandIn) -> None:
    found = paired(hub)
    found.recall_scene("4")
    assert hub.commands() == [("virtualbutton 4", "PressAndRelease")]
    # An unprogrammed button, a remote's and none at all.
    for ident in ("2", "3", "99", "4/../2"):
        with pytest.raises(CasetaUnknownError):
            found.recall_scene(ident)
    assert len(hub.commands()) == 1


def test_without_a_pairing_nothing_is_asked() -> None:
    found = CasetaHub(CasetaSettings.load())
    with pytest.raises(CasetaNotPairedError):
        found.overview()
    with pytest.raises(CasetaNotPairedError):
        found.recall_scene("1")


@pytest.mark.parametrize(
    ("status", "speed", "position"),
    [
        ({"FanSpeed": "Off", "Level": 0}, Speed.OFF, 0),
        ({"FanSpeed": "MediumHigh", "Level": 75}, Speed.MEDIUM_HIGH, 75),
        ({"FanSpeed": "Turbo"}, None, None),
        ({"FanSpeed": {}, "Level": "half"}, None, None),
        (None, None, None),
    ],
)
def test_a_speed_or_a_position_told_oddly_or_not_at_all(
    status, speed: Speed | None, position: int | None
) -> None:
    devices = [
        {"href": "/device/1", "DeviceType": "FanSpeed", "LocalZones": [{"href": "/zone/1"}]},
        {"href": "/device/2", "DeviceType": "Shade", "LocalZones": [{"href": "/zone/2"}]},
    ]
    answers = {"/device": {"Devices": devices}}
    answers |= {f"/zone/{zone}/status": {"ZoneStatus": status} for zone in (1, 2)}
    found = overview_of(answers)
    assert found.other_fans == [Fan("1", "Device 1", speed)]
    assert found.other_shades == [Shade("2", "Device 2", position)]


def test_a_room_with_nothing_to_switch_or_move_is_left_out(hub: StandIn) -> None:
    area = {"href": "/area/5", "Name": "Hall", "Parent": {"href": "/area/1"}}
    hub.house["/area"]["Areas"].append(area)
    remote = {"href": "/device/20", "Name": "Remote", "DeviceType": "Pico2Button"}
    hub.house["/device"]["Devices"].append(remote | {"AssociatedArea": {"href": "/area/5"}})
    assert "Hall" not in [room.name for room in paired(hub).overview().rooms]


@pytest.mark.parametrize(
    ("speed", "word"),
    [
        (Speed.OFF, "Off"),
        (Speed.LOW, "Low"),
        (Speed.MEDIUM, "Medium"),
        (Speed.MEDIUM_HIGH, "MediumHigh"),
        (Speed.HIGH, "High"),
    ],
)
def test_a_fan_is_set_to_a_speed_in_the_hubs_word(hub: StandIn, speed: Speed, word: str) -> None:
    found = paired(hub)
    found.set_fan(FAN, speed)
    assert hub.commands() == [("zone 4", word)]
    [bedroom] = [room for room in found.overview().rooms if room.name == "Bedroom"]
    assert bedroom.fans[0].speed is speed


def test_a_shade_is_moved_and_stopped(hub: StandIn) -> None:
    found = paired(hub)
    found.set_shade(BLIND, 40)
    found.stop_shade(BLIND)
    found.set_shade(BLIND, 0)
    assert hub.commands() == [("zone 5", 40), ("zone 5", "Stop"), ("zone 5", 0)]


@pytest.mark.parametrize("ident", [CEILING, BLIND, GARAGE, "1", "7", "99", "../4", ""])
def test_a_fan_command_reaches_nothing_but_a_fan(hub: StandIn, ident: str) -> None:
    with pytest.raises(CasetaUnknownError, match="no fan"):
        paired(hub).set_fan(ident, Speed.HIGH)
    assert hub.commands() == []


@pytest.mark.parametrize("ident", [CEILING, FAN, GARAGE, "1", "7", "99", "../6", ""])
def test_a_shade_command_reaches_nothing_but_a_shade(hub: StandIn, ident: str) -> None:
    found = paired(hub)
    with pytest.raises(CasetaUnknownError, match="no shade"):
        found.set_shade(ident, 100)
    with pytest.raises(CasetaUnknownError, match="no shade"):
        found.stop_shade(ident)
    assert hub.commands() == []


def looks(found: StandIn) -> int:
    """How many times the hub has been asked what rooms it has."""
    return found.urls().count("/area")


def test_a_look_is_shared_for_a_moment_and_no_longer(
    hub: StandIn, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Every page that is open asks every few seconds, and a look asks the hub many things."""
    now = [100.0]
    monkeypatch.setattr(shared, "time", SimpleNamespace(monotonic=lambda: now[0]))
    found = paired(hub)
    assert kitchen(found).brightness == 50
    level(hub, 1, 80)  # at a wall switch
    now[0] += 1.9
    assert kitchen(found).brightness == 50
    assert looks(hub) == 1
    now[0] += 0.2
    assert kitchen(found).brightness == 80
    assert looks(hub) == 2


def test_looks_that_come_together_share_one(hub: StandIn) -> None:
    found = paired(hub)
    answer = threading.Event()

    def held_back(asked: dict) -> bytes:
        assert answer.wait(5)
        return reply(asked, hub.house[asked["Header"]["Url"]])

    hub.scripted.append(held_back)
    with ThreadPoolExecutor(4) as pool:
        asked = [pool.submit(found.overview) for _ in range(4)]
        while not hub.asked:
            time.sleep(0.01)
        time.sleep(0.2)  # for the others to be waiting
        answer.set()
        seen = [each.result() for each in asked]
    assert looks(hub) == 1
    assert all(each == seen[0] for each in seen)


@pytest.mark.parametrize(
    "command",
    [
        lambda found: found.switch_room(KITCHEN, False, None),
        lambda found: found.switch_light(CEILING, False, None),
        lambda found: found.recall_scene("1"),
        lambda found: found.set_fan(FAN, Speed.LOW),
        lambda found: found.set_shade(BLIND, 10),
        lambda found: found.stop_shade(BLIND),
    ],
    ids=["room", "light", "scene", "fan", "shade", "stop"],
)
def test_after_a_command_the_hub_is_asked_again(
    hub: StandIn, command: Callable[[CasetaHub], None]
) -> None:
    found = paired(hub)
    found.overview()
    command(found)
    before = looks(hub)
    found.overview()
    assert looks(hub) == before + 1


def test_a_look_that_failed_is_not_shared(hub: StandIn) -> None:
    found = paired(hub)
    hub.scripted.append(lambda asked: None)  # it hangs up
    with pytest.raises(CasetaError):
        found.overview()
    assert found.overview().rooms


def test_another_pairing_looks_for_itself(hub: StandIn) -> None:
    """As after pairing again, or a profile with a pairing of its own."""
    paired(hub).overview()
    paired(hub).overview()
    assert looks(hub) == 2
