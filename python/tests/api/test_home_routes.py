"""`/api/profiles/{profile}/home` and `.../vendors/philips/hue`: who may see and switch what."""

import logging
import socket
from collections.abc import Iterator

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from vendors.caseta_hub import StandIn as CasetaStandIn
from vendors.caseta_hub import hub as caseta
from vendors.hue_bridge import (
    BRIDGE_ID,
    DESK,
    KEY,
    KITCHEN,
    KITCHEN_LIGHTS,
    RELAX,
    UPSTAIRS,
    UPSTAIRS_LIGHTS,
    StandIn,
    bridge,
    uid,
)

from api.sectra import KEY_HOLDER
from api.webapp import client_of, make_app, signed_in
from iamsupercb import config, paths, profiles
from iamsupercb.home import hubs
from iamsupercb.home.errors import HomeError
from iamsupercb.vendors.philips.hue import pairing

__all__ = ["bridge", "caseta"]

HOME = "/api/profiles/default/home"
HUE = "/api/profiles/default/vendors/philips/hue"
CASETA = "/api/profiles/default/vendors/lutron/caseta"
CHANGES = [
    ("put", f"{HOME}/philips/rooms/{KITCHEN}", {"on": False}),
    ("put", f"{HOME}/philips/lights/{DESK}", {"brightness": 40}),
    ("post", f"{HOME}/philips/scenes/{RELAX}/recall", None),
    ("put", f"{HOME}/philips/zones/{UPSTAIRS}", {"on": True}),
]
ROUTES = [("get", HOME, None), ("get", f"{HOME}/philips", None), *CHANGES]
ROUTES.append(("get", f"{HUE}/settings", None))
ROUTES.append(("get", f"{HUE}/status", None))


@pytest.fixture(autouse=True)
def keep_the_log_level() -> Iterator[None]:
    library = logging.getLogger("iamsupercb")
    before = library.level
    yield
    library.setLevel(before)


def enable(scope: str = "default") -> None:
    config.save_config("vendors", {"enabled": ["philips"]}, scope)


def set_up(found: StandIn) -> StandIn:
    """Switch the vendor on and pair the default profile with the stand-in."""
    enable()
    pairing.pair(pairing.asked_of("127.0.0.1", found.port), wait=1)
    found.asked.clear()
    return found


def ask(client: TestClient, method: str, address: str, body: object = None):
    return client.request(method.upper(), address, json=body)


@pytest.mark.parametrize(("method", "address", "body"), ROUTES)
def test_every_route_needs_a_session(app: FastAPI, bridge: StandIn, method, address, body) -> None:
    set_up(bridge)
    assert ask(client_of(app), method, address, body).status_code == 401
    assert bridge.asked == []


@pytest.mark.parametrize(("method", "address", "body"), ROUTES)
def test_everyone_signed_in_may_see_and_switch(bridge: StandIn, method, address, body) -> None:
    app = make_app("multitude")
    set_up(bridge)
    response = ask(signed_in(app, KEY_HOLDER), method, address, body)
    assert response.status_code in (200, 204), response.text
    assert response.headers["cache-control"] == "no-store"
    assert KEY not in response.text


def test_no_hub_until_the_profile_switches_one_on(app: FastAPI, bridge: StandIn) -> None:
    owner = signed_in(app)
    assert owner.get(HOME).json() == {"hubs": []}
    for method, address, body in CHANGES:
        response = ask(owner, method, address, body)
        assert response.status_code == 404 and "switched on" in response.json()["detail"]
    response = owner.get(f"{HOME}/philips")
    assert response.status_code == 404 and "switched on" in response.json()["detail"]
    for address in (f"{HUE}/settings", f"{HUE}/status"):
        response = owner.get(address)
        assert response.status_code == 404 and "not enabled" in response.json()["detail"]
    assert bridge.asked == []


def test_the_home_of_a_profile_is_its_hubs_and_their_rooms(app: FastAPI, bridge: StandIn) -> None:
    set_up(bridge)
    found = signed_in(app).get(HOME).json()
    [hue] = found["hubs"]
    assert (hue["vendor"], hue["name"], hue["problem"]) == ("philips", "Philips Hue", None)
    assert [room["name"] for room in hue["rooms"]] == ["Kitchen", "Office"]
    assert hue["rooms"][0]["id"] == KITCHEN and hue["rooms"][0]["brightness"] == 80
    assert [scene["name"] for scene in hue["rooms"][0]["scenes"]] == ["Bright", "Relax"]
    assert [light["name"] for light in hue["other_lights"]] == ["desk"]
    [zone] = hue["zones"]
    assert (zone["id"], zone["name"], zone["on"], zone["brightness"]) == (
        UPSTAIRS,
        "Upstairs",
        True,
        20,
    )
    assert [light["name"] for light in zone["lights"]] == ["Bookshelf", "Counter", "desk"]
    assert [scene["name"] for scene in zone["scenes"]] == ["Everywhere"]


class SilentHub:
    """A second home system, which only says that it can't be reached."""

    vendor = "sectra"
    name = "Silent"
    asked = 0

    def overview(self) -> None:
        SilentHub.asked += 1
        raise HomeError("the silent hub can't be reached")


def test_one_hub_is_asked_on_its_own_and_a_silent_one_hides_no_other(
    app: FastAPI, bridge: StandIn, monkeypatch: pytest.MonkeyPatch
) -> None:
    set_up(bridge)
    config.save_config("vendors", {"enabled": ["sectra", "philips"]}, "default")
    monkeypatch.setitem(hubs.HUBS, "sectra", lambda scope: SilentHub())
    monkeypatch.setattr(SilentHub, "asked", 0)
    owner = signed_in(app)
    hue = owner.get(f"{HOME}/philips").json()
    assert (hue["vendor"], hue["problem"], SilentHub.asked) == ("philips", None, 0)
    silent, listed = owner.get(HOME).json()["hubs"]
    assert listed == hue
    assert "can't be reached" in silent["problem"] and silent["rooms"] == []
    assert owner.get(f"{HOME}/sectra").json() == silent
    assert owner.get(f"{HOME}/nothing").status_code == 404


def test_a_change_reaches_the_bridge_and_the_log_says_who(
    app: FastAPI, bridge: StandIn, caplog: pytest.LogCaptureFixture
) -> None:
    set_up(bridge)
    owner = signed_in(app)
    with caplog.at_level(logging.INFO, "iamsupercb"):
        for method, address, body in CHANGES:
            assert ask(owner, method, address, body).status_code == 204
    assert bridge.changes() == [
        (f"grouped_light/{KITCHEN_LIGHTS}", {"on": {"on": False}}),
        (f"light/{DESK}", {"on": {"on": True}, "dimming": {"brightness": 40}}),
        (f"scene/{RELAX}", {"recall": {"action": "active"}}),
        (f"grouped_light/{UPSTAIRS_LIGHTS}", {"on": {"on": True}}),
    ]
    said = [each.getMessage() for each in caplog.records if each.getMessage().startswith("Home:")]
    assert len(said) == 4 and all("os:tester" in line for line in said)
    assert KITCHEN in said[0] and "Kitchen" not in " ".join(said)


@pytest.mark.parametrize(
    "body",
    [{}, {"on": "yes"}, {"brightness": 0}, {"brightness": 101}, {"on": False, "brightness": 5}]
    + [{"on": True, "colour": "red"}],
)
def test_a_change_that_makes_no_sense_reaches_no_bridge(
    app: FastAPI, bridge: StandIn, body: dict
) -> None:
    set_up(bridge)
    response = signed_in(app).put(f"{HOME}/philips/rooms/{KITCHEN}", json=body)
    assert response.status_code == 422, response.text
    assert bridge.asked == []


def test_a_zone_that_is_not_there_is_not_found(app: FastAPI, bridge: StandIn) -> None:
    set_up(bridge)
    owner = signed_in(app)
    for ident in (uid(99), KITCHEN):  # a room is no zone
        response = owner.put(f"{HOME}/philips/zones/{ident}", json={"on": True})
        assert response.status_code == 404, response.text
    assert bridge.changes() == []


def test_a_caseta_home_has_no_zones(app: FastAPI, caseta: CasetaStandIn) -> None:
    set_up_caseta(caseta)
    owner = signed_in(app)
    assert owner.get(f"{HOME}/lutron").json()["zones"] == []
    response = owner.put(f"{HOME}/lutron/zones/1", json={"on": True})
    assert response.status_code == 404 and "no zones" in response.json()["detail"]


@pytest.mark.parametrize("ident", [uid(99), "kitchen", "%2e%2e"])
def test_an_unknown_id_is_not_found(app: FastAPI, bridge: StandIn, ident: str) -> None:
    set_up(bridge)
    response = signed_in(app).put(f"{HOME}/philips/rooms/{ident}", json={"on": True})
    assert response.status_code == 404, response.text
    assert bridge.changes() == []


def test_without_a_paired_bridge_the_home_says_so_and_a_change_is_409(app: FastAPI) -> None:
    enable()
    owner = signed_in(app)
    [hue] = owner.get(HOME).json()["hubs"]
    assert "no Hue bridge is paired" in hue["problem"] and hue["rooms"] == []
    for method, address, body in CHANGES:
        assert ask(owner, method, address, body).status_code == 409
    assert owner.get(f"{HUE}/status").json()["reachable"] is False
    assert owner.get(f"{HUE}/settings").json()["paired"] is False


def test_a_bridge_that_can_not_be_reached_is_502(app: FastAPI, bridge: StandIn) -> None:
    set_up(bridge)
    with socket.socket() as unused:
        unused.bind(("127.0.0.1", 0))
        port = unused.getsockname()[1]
    document = config.load_config("vendor_philips_hue", "default")
    config.save_config("vendor_philips_hue", {**document, "port": port}, "default")
    owner = signed_in(app)
    [hue] = owner.get(HOME).json()["hubs"]
    assert "can't be reached" in hue["problem"]
    for method, address, body in CHANGES:
        response = ask(owner, method, address, body)
        assert response.status_code == 502 and "can't be reached" in response.json()["detail"]
        assert KEY not in response.text


def test_the_bridge_is_shown_without_its_key(app: FastAPI, bridge: StandIn) -> None:
    set_up(bridge)
    owner = signed_in(app)
    assert owner.get(f"{HUE}/settings").json() == {
        "vendor": "philips",
        "host": "127.0.0.1",
        "port": bridge.port,
        "timeout": 10,
        "bridge_id": BRIDGE_ID,
        "paired": True,
    }
    status = owner.get(f"{HUE}/status").json()
    assert status["reachable"] is True and status["vendor"] == "philips"


def test_each_profile_has_its_own_home(app: FastAPI, bridge: StandIn) -> None:
    set_up(bridge)
    profiles.create_profile("work")
    owner = signed_in(app)
    assert owner.get("/api/profiles/work/home").json() == {"hubs": []}
    assert owner.get("/api/profiles/nobody/home").status_code == 404
    assert paths.active_profile() == "default"


def test_bad_settings_name_the_document_and_no_value(app: FastAPI) -> None:
    enable()
    config.save_config("vendor_philips_hue", {"host": "a secret place"}, "default")
    owner = signed_in(app)
    for response in (owner.get(HOME), owner.get(f"{HOME}/philips")):
        assert "vendor_philips_hue" in response.text and "secret place" not in response.text
    assert owner.get(f"{HOME}/philips").status_code == 422


def test_a_hub_whose_settings_do_not_fit_hides_no_other(app: FastAPI, bridge: StandIn) -> None:
    set_up(bridge)
    config.save_config("vendors", {"enabled": ["lutron", "philips"]}, "default")
    config.save_config("vendor_lutron_caseta", {"port": 0}, "default")
    response = signed_in(app).get(HOME)
    assert response.status_code == 200, response.text
    caseta_hub, hue = response.json()["hubs"]
    assert (hue["problem"], bool(hue["rooms"])) == (None, True)
    assert (caseta_hub["vendor"], caseta_hub["name"]) == ("lutron", "Lutron Caséta")
    assert caseta_hub["problem"] == "config document vendor_lutron_caseta is invalid: port"
    assert caseta_hub["rooms"] == caseta_hub["scenes"] == []


#: What can be asked of a profile with a Caséta hub: a room, a light and a scene by their numbers.
CASETA_CHANGES = [
    ("put", f"{HOME}/lutron/rooms/2", {"on": False}),
    ("put", f"{HOME}/lutron/lights/2", {"brightness": 40}),
    ("post", f"{HOME}/lutron/scenes/1/recall", None),
    ("put", f"{HOME}/lutron/fans/5", {"speed": "high"}),
    ("put", f"{HOME}/lutron/shades/6", {"position": 40}),
    ("post", f"{HOME}/lutron/shades/6/stop", None),
]
CASETA_READS = [
    ("get", f"{HOME}/lutron", None),
    ("get", f"{CASETA}/settings", None),
    ("get", f"{CASETA}/status", None),
]


def set_up_caseta(found: CasetaStandIn) -> CasetaStandIn:
    """Switch the vendor on and give the default profile what pairing would."""
    config.save_config("vendors", {"enabled": ["lutron"]}, "default")
    given = found.pairing_data()
    values = {"host": "127.0.0.1", "port": found.port, "private_key": given["key"]}
    values |= {"certificate": given["cert"], "hub_ca": given["ca"]}
    config.save_config("vendor_lutron_caseta", values, "default")
    return found


@pytest.mark.parametrize(("method", "address", "body"), CASETA_READS + CASETA_CHANGES)
def test_the_caseta_routes_need_a_session(
    app: FastAPI, caseta: CasetaStandIn, method, address, body
) -> None:
    set_up_caseta(caseta)
    assert ask(client_of(app), method, address, body).status_code == 401
    assert caseta.asked == []


@pytest.mark.parametrize(("method", "address", "body"), CASETA_READS + CASETA_CHANGES)
def test_everyone_signed_in_may_see_and_switch_a_caseta_home(
    caseta: CasetaStandIn, method, address, body
) -> None:
    app = make_app("multitude")
    set_up_caseta(caseta)
    response = ask(signed_in(app, KEY_HOLDER), method, address, body)
    assert response.status_code in (200, 204), response.text
    assert response.headers["cache-control"] == "no-store"
    assert "PRIVATE KEY" not in response.text


def test_a_caseta_home_has_scenes_of_its_own(app: FastAPI, caseta: CasetaStandIn) -> None:
    set_up_caseta(caseta)
    found = signed_in(app).get(f"{HOME}/lutron").json()
    assert (found["vendor"], found["name"], found["problem"]) == ("lutron", "Lutron Caséta", None)
    assert found["scenes"] == [{"id": "1", "name": "Arriving"}, {"id": "4", "name": "Leaving"}]
    bedroom, kitchen, living = found["rooms"]
    assert (kitchen["name"], kitchen["fans"], kitchen["shades"]) == ("Kitchen", [], [])
    assert bedroom["fans"] == [{"id": "5", "name": "Fan", "speed": "medium"}]
    assert living["shades"] == [{"id": "6", "name": "Blind", "position": 100}]
    assert (found["other_fans"], found["other_shades"]) == ([], [])
    assert [light["name"] for light in found["other_lights"]] == ["Porch"]


def test_a_change_reaches_the_caseta_hub(app: FastAPI, caseta: CasetaStandIn) -> None:
    set_up_caseta(caseta)
    owner = signed_in(app)
    for method, address, body in CASETA_CHANGES:
        assert ask(owner, method, address, body).status_code == 204
    assert caseta.commands() == [
        ("zone 1", 0),
        ("zone 2", 0),
        ("zone 3", 0),
        ("zone 1", 40),
        ("virtualbutton 1", "PressAndRelease"),
        ("zone 4", "High"),
        ("zone 5", 40),
        ("zone 5", "Stop"),
    ]
    assert owner.put(f"{HOME}/lutron/lights/5", json={"on": True}).status_code == 404  # the fan
    assert owner.put(f"{HOME}/lutron/lights/3", json={"brightness": 5}).status_code == 422
    assert len(caseta.commands()) == 8


def test_the_caseta_hub_is_shown_without_its_key(app: FastAPI, caseta: CasetaStandIn) -> None:
    set_up_caseta(caseta)
    owner = signed_in(app)
    assert owner.get(f"{CASETA}/settings").json() == {
        "vendor": "lutron",
        "host": "127.0.0.1",
        "port": caseta.port,
        "timeout": 10,
        "paired": True,
    }
    status = owner.get(f"{CASETA}/status").json()
    assert status["reachable"] is True and status["vendor"] == "lutron"


def test_without_the_vendor_on_there_are_no_caseta_routes(app: FastAPI) -> None:
    owner = signed_in(app)
    for address in (f"{CASETA}/settings", f"{CASETA}/status"):
        response = owner.get(address)
        assert response.status_code == 404 and "not enabled" in response.json()["detail"]


@pytest.mark.parametrize(
    ("what", "body"),
    [
        ("fans/5", {}),
        ("fans/5", {"speed": "fast"}),
        ("fans/5", {"speed": "High"}),
        ("fans/5", {"speed": "high", "on": True}),
        ("shades/6", {}),
        ("shades/6", {"position": 101}),
        ("shades/6", {"position": -1}),
        ("shades/6", {"position": 50.5}),
        ("shades/6", {"position": "open"}),
    ],
)
def test_a_fan_or_shade_change_that_makes_no_sense_reaches_no_hub(
    app: FastAPI, caseta: CasetaStandIn, what: str, body: dict
) -> None:
    set_up_caseta(caseta)
    response = signed_in(app).put(f"{HOME}/lutron/{what}", json=body)
    assert response.status_code == 422, response.text
    assert caseta.asked == []


def test_an_unknown_fan_or_shade_is_not_found_and_the_log_says_who(
    app: FastAPI, caseta: CasetaStandIn, caplog: pytest.LogCaptureFixture
) -> None:
    set_up_caseta(caseta)
    owner = signed_in(app)
    assert owner.put(f"{HOME}/lutron/fans/6", json={"speed": "low"}).status_code == 404
    assert owner.put(f"{HOME}/lutron/shades/5", json={"position": 0}).status_code == 404
    assert owner.post(f"{HOME}/lutron/shades/2/stop").status_code == 404
    assert caseta.commands() == []
    with caplog.at_level(logging.INFO, "iamsupercb"):
        assert owner.post(f"{HOME}/lutron/shades/6/stop").status_code == 204
    [said] = [each.getMessage() for each in caplog.records if each.getMessage().startswith("Home:")]
    assert "shade stopped 6 of lutron" in said and "Blind" not in said and "os:tester" in said


def test_a_hue_bridge_has_no_fans_or_shades(app: FastAPI, bridge: StandIn) -> None:
    set_up(bridge)
    owner = signed_in(app)
    for method, address, body in [
        ("put", f"{HOME}/philips/fans/1", {"speed": "low"}),
        ("put", f"{HOME}/philips/shades/1", {"position": 0}),
        ("post", f"{HOME}/philips/shades/1/stop", None),
    ]:
        response = ask(owner, method, address, body)
        assert response.status_code == 404 and "has no" in response.json()["detail"]
    assert bridge.changes() == []
