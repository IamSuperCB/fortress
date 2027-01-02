"""Which hubs a profile has, what a change may be, and the `home` commands."""

import logging
import socket
from collections.abc import Iterator

import pytest
from typer.testing import CliRunner
from vendors.caseta_hub import StandIn as CasetaStandIn
from vendors.caseta_hub import hub as caseta
from vendors.hue_bridge import (
    BOOKSHELF,
    BRIGHT,
    DESK,
    EVERYWHERE,
    KITCHEN_LIGHTS,
    OFFICE_LIGHTS,
    OFFICE_RELAX,
    RELAX,
    UPSTAIRS,
    UPSTAIRS_LIGHTS,
    StandIn,
    bridge,
    uid,
)

from iamsupercb import config, paths, profiles
from iamsupercb.home.errors import UnknownTargetError, UnusableChangeError
from iamsupercb.home.hubs import hub, hub_vendors, wanted
from iamsupercb.vendors.philips.hue import pairing
from solitude.cli import app

__all__ = ["bridge", "caseta"]


@pytest.fixture(autouse=True)
def solitude() -> Iterator[None]:
    """Choose the app, and put the log level back."""
    library = logging.getLogger("iamsupercb")
    before = library.level
    paths.use_app("solitude")
    yield
    library.setLevel(before)


def enable(scope: paths.Scope = None, *vendors: str) -> None:
    config.save_config("vendors", {"enabled": list(vendors or ("philips",))}, scope)


def set_up(found: StandIn, scope: paths.Scope = None) -> StandIn:
    """Switch the vendor on and pair the profile with the stand-in."""
    enable(scope)
    pairing.pair(pairing.asked_of("127.0.0.1", found.port, scope), scope, wait=1)
    found.asked.clear()
    return found


def set_up_both(bridge: StandIn, caseta: CasetaStandIn) -> None:
    """A profile with a Hue bridge and a Caséta hub, each of which has a room called Kitchen."""
    set_up(bridge)
    enable(None, "philips", "lutron")
    given = caseta.pairing_data()
    values = {"host": "127.0.0.1", "port": caseta.port, "private_key": given["key"]}
    values |= {"certificate": given["cert"], "hub_ca": given["ca"]}
    config.save_config("vendor_lutron_caseta", values)


def run(*args: str) -> tuple[int, str, str]:
    result = CliRunner().invoke(app, list(args))
    if result.exception and not isinstance(result.exception, SystemExit):
        raise result.exception
    return result.exit_code, result.stdout, result.stderr


def test_a_profile_has_the_hubs_of_the_vendors_it_switched_on() -> None:
    profiles.create_profile("work")
    assert hub_vendors() == []
    enable(None, "sectra")
    enable("work", "sectra", "philips")
    assert (hub_vendors(), hub_vendors("work")) == ([], ["philips"])
    assert hub("philips", "work").name == "Philips Hue"
    for vendor in ("philips", "sectra", "nothing"):
        with pytest.raises(UnknownTargetError):
            hub(vendor)


@pytest.mark.parametrize(
    ("asked", "given"),
    [
        ((True, None), (True, None)),
        ((False, None), (False, None)),
        ((None, 40), (True, 40)),
        ((True, 1), (True, 1)),
    ],
)
def test_a_brightness_switches_on(asked, given) -> None:
    assert wanted(*asked) == given


@pytest.mark.parametrize("asked", [(None, None), (False, 40), (None, 0), (True, 101)])
def test_a_change_that_makes_no_sense_is_refused(asked) -> None:
    with pytest.raises(UnusableChangeError):
        wanted(*asked)


def test_show_lists_the_rooms_and_the_lights_in_none(bridge: StandIn) -> None:
    set_up(bridge)
    code, out, _ = run("home", "show")
    assert code == 0
    assert out.splitlines() == [
        "Philips Hue",
        "  Kitchen  on 80%",
        "    Ceiling  on 80%",
        "    Counter  off",
        "    scenes: Bright, Relax",
        "  Office  on",
        "    Bookshelf  on 1%",
        "    scenes: Relax",
        "  in no room",
        "    desk  off",
        "  zone Upstairs  on 20%",
        "    lights: Bookshelf, Counter, desk",
        "    scenes: Everywhere",
    ]


def test_a_zone_with_no_light_is_neither_on_nor_off(bridge: StandIn) -> None:
    set_up(bridge)
    bridge.resources[UPSTAIRS]["children"] = []
    out = run("home", "show")[1].splitlines()
    assert out[-2:] == ["  zone Upstairs", "    scenes: Everywhere"]
    del bridge.resources[EVERYWHERE]
    assert run("home", "show")[1].splitlines()[-1] == "  zone Upstairs"


def test_set_switches_a_zone_or_a_light_of_it(bridge: StandIn) -> None:
    set_up(bridge)
    assert run("home", "set", "--zone", "upstairs", "--off")[:2] == (0, "Upstairs: off\n")
    done = run("home", "set", "--zone", "Upstairs", "--light", "desk", "--brightness", "30")
    assert done[:2] == (0, "desk: on 30%\n")
    assert bridge.changes() == [
        (f"grouped_light/{UPSTAIRS_LIGHTS}", {"on": {"on": False}}),
        (f"light/{DESK}", {"on": {"on": True}, "dimming": {"brightness": 30}}),
    ]


def test_a_light_in_two_zones_of_a_name_is_one_light(bridge: StandIn) -> None:
    set_up(bridge)
    again = uid(62)
    bridge.resources[again] = {**bridge.resources[UPSTAIRS], "id": again}
    assert run("home", "set", "--zone", "Upstairs", "--light", "desk", "--off")[0] == 0
    assert [path for path, _ in bridge.changes()] == [f"light/{DESK}"]


def test_a_zones_scene_is_recalled_and_a_shared_name_is_told_apart(bridge: StandIn) -> None:
    set_up(bridge)
    assert run("home", "scene", "everywhere")[:2] == (0, "Everywhere: recalled\n")
    bridge.resources[EVERYWHERE]["metadata"]["name"] = "Bright"  # as a scene of the kitchen
    code, _, err = run("home", "scene", "Bright")
    assert code == 1 and "say which with --room or --zone, or " in err, err
    assert run("home", "scene", "Bright", "--zone", "upstairs")[0] == 0
    assert run("home", "scene", "Bright", "--room", "Kitchen")[0] == 0
    assert [path for path, _ in bridge.changes()] == [
        f"scene/{EVERYWHERE}",
        f"scene/{EVERYWHERE}",
        f"scene/{BRIGHT}",
    ]


def test_set_switches_a_room_or_a_light_named_in_any_case(bridge: StandIn) -> None:
    set_up(bridge)
    assert run("home", "set", "--room", "kitchen", "--off")[:2] == (0, "Kitchen: off\n")
    assert run("home", "set", "--light", "DESK", "--brightness", "30")[:2] == (0, "desk: on 30%\n")
    assert run("home", "set", "--room", "Office", "--on")[:2] == (0, "Office: on\n")
    assert bridge.changes() == [
        (f"grouped_light/{KITCHEN_LIGHTS}", {"on": {"on": False}}),
        (f"light/{DESK}", {"on": {"on": True}, "dimming": {"brightness": 30}}),
        (f"grouped_light/{OFFICE_LIGHTS}", {"on": {"on": True}}),
    ]


def test_two_lights_of_a_name_are_told_apart_by_their_room(bridge: StandIn) -> None:
    set_up(bridge)
    bridge.resources[BOOKSHELF]["metadata"]["name"] = "Ceiling"  # the office's, as the kitchen's
    code, _, err = run("home", "set", "--light", "Ceiling", "--off")
    assert code == 1 and "several lights are named 'Ceiling': say which with --room" in err
    assert bridge.changes() == []
    done = run("home", "set", "--room", "office", "--light", "ceiling", "--off")
    assert done[:2] == (0, "Ceiling: off\n")
    # Of the two, the zone has the office's.
    assert run("home", "set", "--zone", "Upstairs", "--light", "ceiling", "--on")[0] == 0
    assert [path for path, _ in bridge.changes()] == [f"light/{BOOKSHELF}"] * 2


def test_scene_recalls_one_and_asks_which_room_where_it_must(bridge: StandIn) -> None:
    set_up(bridge)
    assert run("home", "scene", "bright")[:2] == (0, "Bright: recalled\n")
    code, _, err = run("home", "scene", "Relax")
    assert code == 1 and "several scenes are named 'Relax'" in err
    assert run("home", "scene", "Relax", "--room", "Office")[0] == 0
    assert [path for path, _ in bridge.changes()] == [f"scene/{BRIGHT}", f"scene/{OFFICE_RELAX}"]
    assert RELAX not in str(bridge.changes())


@pytest.mark.parametrize(
    ("args", "problem"),
    [
        (("set", "--on"), "give --room, --zone or --light"),
        (("set", "--room", "Kitchen", "--zone", "Upstairs", "--on"), "not both"),
        (("set", "--zone", "Attic", "--on"), "there is no zone named 'Attic'"),
        (("set", "--zone", "", "--on"), "there is no zone named ''"),
        (("set", "--zone", "Kitchen", "--light", "desk", "--on"), "no zone named 'Kitchen'"),
        (("set", "--zone", "Upstairs", "--light", "Ceiling", "--on"), "no light named 'Ceiling'"),
        (("scene", "Relax", "--zone", "Upstairs"), "there is no scene named 'Relax'"),
        (("scene", "Bright", "--room", "Kitchen", "--zone", "Upstairs"), "not both"),
        (("set", "--room", "Kitchen", "--light", "desk", "--on"), "there is no light named 'desk'"),
        (("set", "--room", "Attic", "--light", "desk", "--on"), "there is no room named 'Attic'"),
        (("set", "--room", "Kitchen"), "switch on or off, or how bright"),
        (("set", "--room", "Kitchen", "--off", "--brightness", "5"), "at once"),
        (("set", "--room", "Kitchen", "--brightness", "200"), "1 to 100"),
        (("set", "--room", "Attic", "--on"), "there is no room named 'Attic'"),
        (("set", "--light", "Kitchen", "--on"), "there is no light named 'Kitchen'"),
        (("scene", "Relax", "--room", "Attic"), "there is no room named 'Attic'"),
        (("scene", "Everywhere", "--room", "Kitchen"), "no scene named 'Everywhere'"),
    ],
)
def test_what_can_not_be_done_is_one_line_and_changes_nothing(
    bridge: StandIn, args: tuple[str, ...], problem: str
) -> None:
    set_up(bridge)
    code, out, err = run("home", *args)
    assert (code, out) == (1, "") and problem in err, err
    assert err.count("\n") == 1 and bridge.changes() == []


def test_without_a_vendor_on_the_line_says_how_to_switch_one_on() -> None:
    code, _, err = run("home", "show")
    assert code == 1
    assert 'solitude config set vendors --json \'{"enabled": ["philips"]}\'' in err


def test_a_vendor_that_is_on_but_not_paired_says_so() -> None:
    enable()
    code, _, err = run("home", "show")
    assert code == 1 and "no Hue bridge is paired" in err


def test_the_commands_are_of_the_profile_named(bridge: StandIn) -> None:
    profiles.create_profile("work")
    set_up(bridge, "work")
    assert run("-p", "work", "home", "show")[0] == 0
    assert run("home", "show")[0] == 1


def test_show_lists_each_hub_with_the_scenes_of_its_whole_home(
    bridge: StandIn, caseta: CasetaStandIn
) -> None:
    set_up_both(bridge, caseta)
    code, out, _ = run("home", "show")
    assert code == 0
    lines = out.splitlines()
    assert lines[lines.index("Lutron Caséta") :] == [
        "Lutron Caséta",
        "  Bedroom",
        "    Fan  fan medium",
        "  Kitchen  on 50%",
        "    Ceiling  on 50%",
        "    Coffee  on",
        "    Pantry  off",
        "  Living Room",
        "    Blind  shade open",
        "  in no room",
        "    Porch  off",
        "  scenes of the whole home: Arriving, Leaving",
    ]
    assert lines[0] == "Philips Hue"


def test_a_name_that_both_hubs_have_is_told_apart_by_the_vendor(
    bridge: StandIn, caseta: CasetaStandIn
) -> None:
    set_up_both(bridge, caseta)
    code, _, err = run("home", "set", "--room", "Kitchen", "--off")
    assert code == 1 and "several rooms are named 'Kitchen': say which with --vendor" in err
    assert bridge.changes() == [] and caseta.commands() == []
    assert run("home", "set", "--room", "Kitchen", "--off", "--vendor", "lutron")[0] == 0
    assert len(caseta.commands()) == 3 and bridge.changes() == []
    assert run("home", "set", "--room", "Kitchen", "--off", "--vendor", "philips")[0] == 0
    assert len(caseta.commands()) == 3 and len(bridge.changes()) == 1
    code, _, err = run("home", "set", "--room", "Kitchen", "--off", "--vendor", "sectra")
    assert code == 1 and "no home vendor named 'sectra' is switched on here" in err


def test_a_scene_of_the_whole_home_is_in_no_room(bridge: StandIn, caseta: CasetaStandIn) -> None:
    set_up_both(bridge, caseta)
    assert run("home", "scene", "arriving")[:2] == (0, "Arriving: recalled\n")
    assert caseta.commands() == [("virtualbutton 1", "PressAndRelease")]
    code, _, err = run("home", "scene", "Arriving", "--room", "Kitchen", "--vendor", "lutron")
    assert code == 1 and "there is no scene named 'Arriving'" in err
    code, _, err = run("home", "scene", "Relax", "--vendor", "lutron")
    assert code == 1 and "there is no scene named 'Relax'" in err
    assert len(caseta.commands()) == 1 and bridge.changes() == []


def test_the_caseta_hub_is_a_hub_once_its_vendor_is_on() -> None:
    enable(None, "lutron")
    assert hub_vendors() == ["lutron"]
    assert hub("lutron").name == "Lutron Caséta"


def test_a_fan_is_set_and_a_shade_moved_by_name(bridge: StandIn, caseta: CasetaStandIn) -> None:
    set_up_both(bridge, caseta)
    assert run("home", "fan", "fan", "medium-high")[:2] == (0, "Fan: medium-high\n")
    assert run("home", "fan", "Fan", "off", "--room", "bedroom")[:2] == (0, "Fan: off\n")
    for said, told in [("close", "closed"), ("40", "40% open"), ("STOP", "stopped")]:
        assert run("home", "shade", "blind", said)[:2] == (0, f"Blind: {told}\n")
    assert run("home", "shade", "Blind", "open", "--vendor", "lutron")[:2] == (0, "Blind: open\n")
    assert caseta.commands() == [
        ("zone 4", "MediumHigh"),
        ("zone 4", "Off"),
        ("zone 5", 0),
        ("zone 5", 40),
        ("zone 5", "Stop"),
        ("zone 5", 100),
    ]
    assert bridge.changes() == []


@pytest.mark.parametrize(
    ("args", "problem"),
    [
        (("fan", "Fan", "high", "--room", "Kitchen"), "there is no fan named 'Fan'"),
        (("fan", "Fan", "high", "--room", "Attic"), "there is no room named 'Attic'"),
        (("fan", "Blind", "high"), "there is no fan named 'Blind'"),
        (("shade", "Fan", "open"), "there is no shade named 'Fan'"),
        (("shade", "Blind", "101"), "open, close, stop, or how far open"),
        (("shade", "Blind", "half"), "open, close, stop, or how far open"),
        (("shade", "Blind", "9" * 5000), "open, close, stop, or how far open"),
        (("set", "--room", "Bedroom", "--off"), "that room has no lights to switch"),
    ],
)
def test_what_can_not_be_moved_is_one_line_and_moves_nothing(
    bridge: StandIn, caseta: CasetaStandIn, args: tuple[str, ...], problem: str
) -> None:
    set_up_both(bridge, caseta)
    code, out, err = run("home", *args)
    assert (code, out) == (1, "") and problem in err, err
    assert err.count("\n") == 1 and caseta.commands() == []


def test_a_speed_there_is_not_is_refused_before_anything_is_asked(caseta: CasetaStandIn) -> None:
    result = CliRunner().invoke(app, ["home", "fan", "Fan", "fast"])
    assert result.exit_code == 2 and "medium-high" in result.output
    assert caseta.asked == []


def test_two_of_a_name_are_told_apart_by_their_room(bridge: StandIn, caseta: CasetaStandIn) -> None:
    set_up_both(bridge, caseta)
    second = {"href": "/device/20", "Name": "Blind", "DeviceType": "SerenaRollerShade"}
    second |= {"AssociatedArea": {"href": "/area/4"}, "LocalZones": [{"href": "/zone/20"}]}
    caseta.house["/device"]["Devices"].append(second)
    caseta.house["/zone/20/status"] = {"ZoneStatus": {"Level": 0}}
    code, _, err = run("home", "shade", "Blind", "open")
    assert code == 1 and "several shades are named 'Blind': say which with --room" in err
    assert run("home", "shade", "Blind", "open", "--room", "Bedroom")[0] == 0
    assert caseta.commands() == [("zone 20", 100)]


def test_a_room_with_lights_is_meant_over_one_of_that_name_with_none(
    bridge: StandIn, caseta: CasetaStandIn
) -> None:
    set_up_both(bridge, caseta)
    caseta.house["/area"]["Areas"][3]["Name"] = "Office"  # the bedroom, which has a fan alone
    assert run("home", "set", "--room", "Office", "--off")[0] == 0
    assert len(bridge.changes()) == 1 and caseta.commands() == []


def unplug(document: str) -> None:
    """Point a hub's settings at a port that nothing listens on."""
    with socket.socket() as unused:
        unused.bind(("127.0.0.1", 0))
        port = unused.getsockname()[1]
    config.save_config(document, {**config.load_config(document), "port": port})


def test_show_lists_the_hubs_that_answer_and_fails_for_the_rest(
    bridge: StandIn, caseta: CasetaStandIn
) -> None:
    set_up_both(bridge, caseta)
    unplug("vendor_philips_hue")
    code, out, err = run("home", "show")
    assert code == 1
    assert out.splitlines()[:2] == ["Lutron Caséta", "  Bedroom"]
    assert err.startswith("left out: the Hue bridge at ") and err.count("\n") == 1, err


@pytest.mark.parametrize(
    ("args", "commands"),
    [
        (("set", "--room", "Kitchen", "--off"), 3),
        (("set", "--light", "Porch", "--off"), 1),
        (("scene", "Arriving"), 1),
        (("fan", "Fan", "low"), 1),
        (("shade", "Blind", "close"), 1),
    ],
)
def test_a_hub_that_is_away_does_not_stop_the_other_being_told(
    bridge: StandIn, caseta: CasetaStandIn, args: tuple[str, ...], commands: int
) -> None:
    set_up_both(bridge, caseta)
    unplug("vendor_philips_hue")
    code, _, err = run("home", *args)
    assert code == 0 and "left out: the Hue bridge at " in err, err
    assert len(caseta.commands()) == commands


def test_a_name_that_is_not_found_says_which_hub_was_not_asked(
    bridge: StandIn, caseta: CasetaStandIn
) -> None:
    set_up_both(bridge, caseta)
    unplug("vendor_philips_hue")
    code, out, err = run("home", "set", "--room", "Office", "--off")
    assert (code, out) == (1, "") and caseta.commands() == []
    away, missing = err.splitlines()
    assert away.startswith("left out: the Hue bridge at ")
    assert missing.startswith("there is no room named 'Office'")


@pytest.mark.parametrize(
    ("document", "problem"),
    [
        ({}, "no Caséta hub is paired"),
        ({"host": "a hub"}, "config document vendor_lutron_caseta is invalid: host"),
    ],
)
def test_a_hub_that_is_not_set_up_is_left_out_too(
    bridge: StandIn, document: dict, problem: str
) -> None:
    set_up(bridge)
    enable(None, "philips", "lutron")
    if document:
        config.save_config("vendor_lutron_caseta", document)
    code, out, err = run("home", "set", "--room", "Office", "--off")
    assert code == 0 and out.startswith("Office: off") and f"left out: {problem}" in err, err
    assert len(bridge.changes()) == 1


def test_with_no_hub_answering_nothing_is_done(bridge: StandIn) -> None:
    set_up(bridge)
    enable(None, "philips", "lutron")
    unplug("vendor_philips_hue")
    code, out, err = run("home", "set", "--room", "Office", "--off")
    assert (code, out) == (1, "") and err.count("\n") == 1, err
    assert "can't be reached" in err and "no Caséta hub is paired" in err
