"""Pairing with a Caséta hub, asking it, and `vendors lutron caseta`."""

import itertools
import json
import logging
import socket
import ssl
import time
from collections.abc import Iterator
from types import SimpleNamespace

import pylutron_caseta.pairing
import pytest
from typer.testing import CliRunner

from iamsupercb import config, documents, paths, profiles, turns
from iamsupercb.errors import ConfigInvalidError
from iamsupercb.vendors.lutron.caseta import bridge, client, pairing
from iamsupercb.vendors.lutron.caseta.errors import CasetaError
from iamsupercb.vendors.lutron.caseta.settings import CasetaSettings
from solitude.cli import app
from vendors.caseta_hub import UNASKED, Authority, StandIn, hub, reply

__all__ = ["hub"]

DOCUMENT = "vendor_lutron_caseta"


@pytest.fixture(autouse=True)
def solitude() -> Iterator[None]:
    """Choose the app, and put the log level back."""
    library = logging.getLogger("iamsupercb")
    before = library.level
    paths.use_app("solitude")
    yield
    library.setLevel(before)


def run(*args: str) -> tuple[int, str, str]:
    """A command's exit code and what it printed."""
    result = CliRunner().invoke(app, ["vendors", "lutron", "caseta", *args])
    if result.exception and not isinstance(result.exception, SystemExit):
        raise result.exception
    return result.exit_code, result.stdout, result.stderr


def save(found: StandIn, scope: paths.Scope = None, **other: object) -> CasetaSettings:
    """Settings as a pairing with the stand-in leaves them."""
    given = found.pairing_data()
    values = {"host": "127.0.0.1", "port": found.port, "private_key": given["key"]}
    values |= {"certificate": given["cert"], "hub_ca": given["ca"], **other}
    config.save_config(DOCUMENT, values, scope)
    return CasetaSettings.load(scope)


def pairs(monkeypatch: pytest.MonkeyPatch, outcome: object, *, pressed: bool = True) -> list[str]:
    """Have the library's pairing end in `outcome`: what it gives, or what it raises. Gives the
    addresses it was asked to pair with."""
    asked: list[str] = []

    async def async_pair(server_addr: str, ready=None):
        asked.append(server_addr)
        if pressed:
            ready()
        if isinstance(outcome, BaseException):
            raise outcome
        return outcome

    monkeypatch.setattr(pylutron_caseta.pairing, "async_pair", async_pair)
    return asked


def test_nothing_is_set_until_a_hub_is_paired_and_the_key_is_never_shown(hub: StandIn) -> None:
    settings = CasetaSettings.load()
    assert (settings.host, settings.port, settings.timeout, settings.paired) == (
        "",
        8081,
        10,
        False,
    )
    assert config.load_config(DOCUMENT) == {
        "host": "",
        "port": 8081,
        "timeout": 10,
        "private_key": "",
        "certificate": "",
        "hub_ca": "",
    }
    key = save(hub).private_key.get_secret_value()
    assert documents.shown_document(DOCUMENT)["private_key"] == "<redacted>"
    code, out, _ = run("settings")
    assert (code, json.loads(out)["private_key"]) == (0, "<redacted>")
    assert key.splitlines()[1] not in out


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("host", "a hub"),
        ("host", "hub/path"),
        ("port", 0),
        ("private_key", "secret" * 2000),
        ("colour", "secret"),
    ],
)
def test_a_setting_that_could_not_be_used_is_refused_without_its_value(name, value) -> None:
    with pytest.raises(ConfigInvalidError) as refused:
        documents.parse(DOCUMENT, CasetaSettings, {name: value})
    assert name in str(refused.value) and "secret" not in str(refused.value)


def test_pairing_keeps_what_the_hub_gave_and_then_asks_it(
    hub: StandIn, monkeypatch: pytest.MonkeyPatch
) -> None:
    given = hub.pairing_data()
    asked = pairs(monkeypatch, given)
    config.save_config(DOCUMENT, {"port": hub.port})
    code, out, err = run("pair", "--host", "127.0.0.1")
    assert (code, err) == (0, "")
    assert out.splitlines() == [
        "press the small black button on the back of the hub now (up to 3 minutes)",
        "paired with the Caséta hub at 127.0.0.1",
        f"[PASS] the Caséta hub at 127.0.0.1:{hub.port} answered (LEAP 1.115)",
    ]
    assert asked == ["127.0.0.1"]
    saved = config.load_config(DOCUMENT)
    assert (saved["private_key"], saved["certificate"], saved["hub_ca"]) == (
        given["key"],
        given["cert"],
        given["ca"],
    )
    assert hub.urls() == ["/server/1/status/ping"]


@pytest.mark.parametrize(
    ("outcome", "pressed", "problem"),
    [
        (TimeoutError(), False, "did not answer"),
        (TimeoutError(), True, "not pressed in time"),
        (ssl.SSLCertVerificationError("x"), False, "is not a Lutron hub"),
        (ConnectionRefusedError(111, "Connection refused"), False, "Connection refused"),
        # What the library raises of an answer that is not a hub's, or a hub that hangs up.
        (AttributeError("x"), True, "did not pair as a Caséta hub does"),
        (ValueError("x"), False, "did not pair as a Caséta hub does"),
        ({"key": "only"}, True, "did not pair as a Caséta hub does"),
    ],
)
def test_a_pairing_that_goes_wrong_says_why_and_saves_nothing(
    monkeypatch: pytest.MonkeyPatch, outcome: object, pressed: bool, problem: str
) -> None:
    pairs(monkeypatch, outcome, pressed=pressed)
    code, out, err = run("pair", "--host", "192.0.2.9")
    assert code == 1 and problem in err and err.count("\n") == 1, (out, err)
    assert not config.load_config(DOCUMENT)["private_key"]


def test_pairing_needs_an_address() -> None:
    code, _, err = run("pair")
    assert code == 1 and "--host" in err


def test_the_librarys_own_pairing_is_called_as_it_is() -> None:
    """Not faked: it makes its key and its request, and only then finds no hub. A name with an
    empty label is never looked up, so nothing leaves the machine."""
    with pytest.raises(CasetaError, match="can't be reached"):
        pairing.pair(pairing.asked_of("a..b", None))


def test_without_a_pairing_nothing_is_asked() -> None:
    code, _, err = run("status")
    assert code == 1 and "[FAIL] no Caséta hub is paired" in err
    code, _, err = run("devices")
    assert code == 1 and "no Caséta hub is paired" in err


def test_a_hub_signed_by_another_authority_is_refused_and_told_nothing(hub: StandIn) -> None:
    save(hub, hub_ca=Authority("another").pem)
    code, _, err = run("status")
    assert code == 1 and "is not the hub that was paired" in err and "nothing was sent" in err
    assert hub.asked == []


def test_a_caller_the_hub_did_not_sign_is_turned_away(hub: StandIn) -> None:
    given = hub.pairing_data(Authority("another"))
    save(hub, private_key=given["key"], certificate=given["cert"])
    found = bridge.check_hub(CasetaSettings.load())
    assert not found.reachable and f"127.0.0.1:{hub.port}" in found.detail
    assert hub.asked == []


def test_what_is_no_certificate_or_key_says_to_pair_again(hub: StandIn) -> None:
    save(hub, private_key="not a key")
    code, _, err = run("status")
    assert code == 1 and "pair the hub again" in err and "not a key" not in err


@pytest.mark.parametrize(
    ("answer", "problem"),
    [
        (lambda asked: b"hello\r\n", "does not answer as a Caséta hub does"),
        (lambda asked: b"[1]\r\n", "does not answer as a Caséta hub does"),
        (lambda asked: None, "closed the connection"),
        (lambda asked: UNASKED, "did not answer in 1 seconds"),
        (lambda asked: reply(asked, {"Message": "busy"}, "503 Busy"), "would not do that: busy"),
        (lambda asked: reply(asked, None, "401 Unauthorized"), "401 Unauthorized"),
        (lambda asked: reply(asked, None, "404 NotFound"), "has nothing with that ID"),
    ],
)
def test_an_answer_that_is_no_answer_says_so(hub: StandIn, answer, problem: str) -> None:
    save(hub, timeout=1)
    hub.scripted = [answer]
    found = bridge.check_hub(CasetaSettings.load())
    assert not found.reachable and problem in found.detail, found.detail


def test_a_look_that_is_slow_at_every_answer_ends_after_three_timeouts(
    hub: StandIn, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = save(hub, timeout=1)
    usual = hub.answer
    monkeypatch.setattr(hub, "answer", lambda asked: (time.sleep(0.5), usual(asked))[1])
    started = time.monotonic()
    with pytest.raises(CasetaError, match="did not finish answering in 3 seconds"):
        bridge.survey(settings)
    assert time.monotonic() - started < 4


def test_a_hub_with_too_much_asked_of_it_is_not_waited_for(
    hub: StandIn, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = save(hub)
    monkeypatch.setattr(turns, "MAX_WAITING", 0)
    with turns.turn((settings.host, settings.port), 1, lambda: CasetaError("held")):
        found = bridge.check_hub(settings)
    assert not found.reachable and "is busy with other requests" in found.detail, found.detail
    assert hub.asked == []
    assert bridge.check_hub(settings).reachable


@pytest.mark.parametrize("answer", [b"x" * 5000, UNASKED * 100])
def test_only_so_much_of_an_answer_is_read(
    hub: StandIn, monkeypatch: pytest.MonkeyPatch, answer: bytes
) -> None:
    save(hub)
    monkeypatch.setattr(client, "MAX_REPLY", 4096)
    hub.scripted = [lambda asked: answer]
    found = bridge.check_hub(CasetaSettings.load())
    assert "sent more than is read" in found.detail


@pytest.mark.parametrize("host", ["127.0.0.1", "a..b"])
def test_a_hub_that_is_not_there_is_one_line(hub: StandIn, host: str) -> None:
    with socket.socket() as unused:
        unused.bind(("127.0.0.1", 0))
        port = unused.getsockname()[1]
    save(hub, host=host, port=port)
    code, _, err = run("status")
    assert code == 1 and "can't be reached" in err and err.count("\n") == 1, err


def test_devices_lists_every_device_by_room_and_what_is_shown(hub: StandIn) -> None:
    save(hub)
    code, out, err = run("devices")
    assert (code, err) == (0, "")
    assert out.splitlines() == [
        "Kitchen",
        "  Ceiling (WallDimmer): light that dims; Level 50",
        "  Pantry (WallSwitch): light; Level 0",
        "  Coffee (PlugInSwitch): light, left alone when its room is switched on; Level 100",
        "Living Room",
        "  Blind (SerenaRollerShade): shade; Level 100",
        "  Slats (SerenaTiltOnlyWoodBlind): not shown",
        "  Remote (Pico3ButtonRaiseLower): not shown",
        # A contact closure may open a door: it is no light.
        "  Garage (CCO): not shown",
        "Bedroom",
        "  Fan (CasetaFanSpeedController): fan; Level 50, FanSpeed Medium",
        "in no room",
        "  Smart Bridge (SmartBridge): not shown",
        "  Porch (WallDimmer): light that dims; Level 0",
        "scenes of the whole home: Arriving, Leaving",
    ]
    # One connection, and nothing but reading.
    assert {each["CommuniqueType"] for each in hub.asked} == {"ReadRequest"}


def test_devices_raw_gives_the_answers_as_they_came(hub: StandIn) -> None:
    save(hub)
    code, out, _ = run("devices", "--raw")
    found = json.loads(out)
    assert code == 0 and found["/device"] == hub.house["/device"]
    assert found["/zone/7/status"] == hub.house["/zone/7/status"]


def test_a_zone_the_hub_will_not_tell_of_does_not_stop_the_listing(hub: StandIn) -> None:
    save(hub)
    del hub.house["/zone/1/status"]
    hub.house["/zone/2/status"] = {}
    hub.house["/virtualbutton"] = {"VirtualButtons": []}
    code, out, _ = run("devices")
    assert code == 0
    assert "  Ceiling (WallDimmer): light that dims; state not told" in out.splitlines()
    assert "  Pantry (WallSwitch): light; state not told" in out.splitlines()
    assert "  Fan (CasetaFanSpeedController): fan; Level 50, FanSpeed Medium" in out.splitlines()
    assert out.splitlines()[-1] == "scenes of the whole home: none"


def test_what_a_hub_sends_that_is_no_thing_is_left_out() -> None:
    answers = {
        "/area": {"Areas": [None, {"href": "/area/x", "Parent": {}}, {"href": "/area/2"}]},
        "/device": {
            "Devices": [
                "junk",
                {"href": "/device/../1"},
                {"href": "/device/4", "Name": "a\x1b[2Jb", "DeviceType": "WallDimmer"},
                {"href": "/device/5", "DeviceType": "WallSwitch", "LocalZones": "junk"},
            ]
        },
        "/virtualbutton": {"VirtualButtons": "junk"},
    }
    found = bridge.inventory(answers)
    assert (found.rooms, found.scenes) == ({}, [])
    assert [(each.name, each.kind, each.zone) for each in found.devices] == [
        ("a?[2Jb", "dimmer", None),
        ("Device 5", "switch", None),
    ]


def test_each_profile_pairs_its_own_hub(hub: StandIn) -> None:
    profiles.create_profile("work")
    save(hub, "work")
    assert bridge.check_hub(CasetaSettings.load("work")).reachable
    assert not bridge.check_hub(CasetaSettings.load()).reachable


def test_status_says_that_the_hub_answered(hub: StandIn) -> None:
    save(hub)
    code, out, _ = run("status")
    assert code == 0
    assert out == f"[PASS] the Caséta hub at 127.0.0.1:{hub.port} answered (LEAP 1.115)\n"


def test_a_pairing_is_kept_though_the_hub_then_does_not_answer(
    hub: StandIn, monkeypatch: pytest.MonkeyPatch
) -> None:
    pairs(monkeypatch, hub.pairing_data())
    hub.scripted = [lambda asked: None]
    config.save_config(DOCUMENT, {"port": hub.port})
    code, out, err = run("pair", "--host", "127.0.0.1")
    assert code == 1 and "[FAIL]" in err and "closed the connection" in err
    assert "paired with the Caséta hub" in out
    assert config.load_config(DOCUMENT)["private_key"]


def test_a_switch_that_switches_nothing_is_said_to(hub: StandIn) -> None:
    save(hub)
    spare = {"href": "/device/11", "Name": "Spare", "DeviceType": "WallSwitch"}
    hub.house["/device"]["Devices"].append(spare)
    code, out, _ = run("devices")
    assert code == 0 and "  Spare (WallSwitch): not shown: it switches nothing" in out


def test_what_is_told_to_a_hub_goes_with_the_request(hub: StandIn) -> None:
    body = {"Command": {"CommandType": "PressAndRelease"}}
    with (
        bridge.connected(save(hub)).connection() as connection,
        pytest.raises(CasetaError, match="nothing with that ID"),
    ):
        connection.request("CreateRequest", "/virtualbutton/9/commandprocessor", body)
    assert (hub.asked[0]["CommuniqueType"], hub.asked[0]["Body"]) == ("CreateRequest", body)


def test_an_answer_can_not_be_stretched_out_past_the_timeout(
    hub: StandIn, monkeypatch: pytest.MonkeyPatch
) -> None:
    save(hub, timeout=1)
    # Two seconds pass once the answer's own limit is set, which is still within the three
    # that the connection has.
    ticks = itertools.chain([0, 0], itertools.repeat(2))
    monkeypatch.setattr(client, "time", SimpleNamespace(monotonic=lambda: next(ticks)))
    found = bridge.check_hub(CasetaSettings.load())
    assert "did not answer in 1 seconds" in found.detail
    assert hub.asked == []
