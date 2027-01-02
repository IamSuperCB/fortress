"""Pairing with a Hue bridge, asking it, and `vendors philips hue`."""

import json
import logging
import socket
import time
from collections.abc import Iterator

import pytest
from typer.testing import CliRunner

from iamsupercb import config, documents, paths, profiles, turns
from iamsupercb.errors import ConfigInvalidError
from iamsupercb.vendors.philips.hue import client, pairing
from iamsupercb.vendors.philips.hue.bridge import check_bridge
from iamsupercb.vendors.philips.hue.client import Bridge
from iamsupercb.vendors.philips.hue.errors import HueError
from iamsupercb.vendors.philips.hue.settings import HueSettings
from solitude.cli import app
from vendors.hue_bridge import BRIDGE_ID, KEY, StandIn, bridge, stand_in

__all__ = ["bridge"]

DOCUMENT = "vendor_philips_hue"


@pytest.fixture(autouse=True)
def solitude(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Choose the app, don't wait between asks, and put the log level back."""
    library = logging.getLogger("iamsupercb")
    before = library.level
    paths.use_app("solitude")
    monkeypatch.setattr(pairing, "EVERY_SECONDS", 0)
    monkeypatch.setattr(client, "PAUSE_SECONDS", 0)
    yield
    library.setLevel(before)


def run(*args: str) -> tuple[int, str, str]:
    """A command's exit code and what it printed."""
    result = CliRunner().invoke(app, list(args))
    if result.exception and not isinstance(result.exception, SystemExit):
        raise result.exception
    return result.exit_code, result.stdout, result.stderr


def hue(*args: str) -> tuple[str, ...]:
    return ("vendors", "philips", "hue", *args)


def paired(found: StandIn, scope: paths.Scope = None) -> HueSettings:
    """Settings paired with a stand-in."""
    return pairing.pair(pairing.asked_of("127.0.0.1", found.port, scope), scope, wait=5)


def test_nothing_is_set_until_a_bridge_is_paired_and_the_key_is_never_shown() -> None:
    settings = HueSettings.load()
    assert (settings.host, settings.port, settings.timeout, settings.paired) == ("", 443, 10, False)
    assert config.load_config(DOCUMENT) == {
        "host": "",
        "port": 443,
        "timeout": 10,
        "application_key": "",
        "bridge_id": "",
        "certificate_sha256": "",
    }
    config.save_config(DOCUMENT, {**config.load_config(DOCUMENT), "application_key": KEY})
    assert documents.shown_document(DOCUMENT)["application_key"] == "<redacted>"
    code, out, _ = run(*hue("settings"))
    assert (code, json.loads(out)["application_key"]) == (0, "<redacted>")
    assert KEY not in out


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("host", "a bridge"),
        ("host", "bridge/path"),
        ("port", 0),
        ("application_key", "secret\r\nX-Other: 1"),
        ("certificate_sha256", "abc"),
    ],
)
def test_a_setting_that_could_not_be_used_is_refused_without_its_value(name, value) -> None:
    with pytest.raises(ConfigInvalidError, match=name) as refused:
        documents.check_document(DOCUMENT, {name: value})
    assert "secret" not in str(refused.value) and "X-Other" not in str(refused.value)


def test_pairing_waits_for_the_button_and_keeps_the_key_and_the_certificate(
    bridge: StandIn,
) -> None:
    bridge.presses_after = 2
    code, out, err = run(*hue("pair", "--host", "127.0.0.1", "--port", str(bridge.port)))
    assert (code, err) == (0, "")
    assert f"paired with the Hue bridge {BRIDGE_ID}" in out
    assert bridge.fingerprint in out and KEY not in out
    settings = HueSettings.load()
    assert settings.application_key.get_secret_value() == KEY
    assert (settings.bridge_id, settings.certificate_sha256) == (BRIDGE_ID, bridge.fingerprint)
    assert (settings.host, settings.port, settings.paired) == ("127.0.0.1", bridge.port, True)
    # Three asks for a key, without one of the app's own, then the bridge's ID with the new one.
    assert [(each.method, each.path, each.key) for each in bridge.asked] == [
        ("POST", "/api", None),
        ("POST", "/api", None),
        ("POST", "/api", None),
        ("GET", "/clip/v2/resource/bridge", KEY),
    ]
    assert bridge.asked[0].body == {"devicetype": "solitude#iamsupercb"}


def test_a_button_nobody_presses_saves_nothing(bridge: StandIn) -> None:
    bridge.presses_after = None
    code, _, err = run(
        *hue("pair", "--host", "127.0.0.1", "--port", str(bridge.port), "--wait", "0")
    )
    assert code == 1 and "not pressed in time" in err
    settings = HueSettings.load()
    assert (settings.host, settings.paired) == ("", False)


def test_a_status_asks_the_paired_bridge(bridge: StandIn) -> None:
    paired(bridge)
    code, out, _ = run(*hue("status"))
    assert code == 0
    assert out == f"[PASS] the Hue bridge {BRIDGE_ID} at 127.0.0.1:{bridge.port} answered\n"
    assert bridge.asked[-1].key == KEY


def test_without_a_pairing_nothing_is_asked() -> None:
    code, out, err = run(*hue("status"))
    assert (code, out) == (1, "") and "no Hue bridge is paired" in err
    code, _, err = run(*hue("pair"))
    assert code == 1 and "give the bridge's with --host" in err


def test_another_certificate_is_refused_and_is_sent_nothing(
    bridge: StandIn, tmp_path_factory: pytest.TempPathFactory
) -> None:
    settings = paired(bridge)
    impostor_runs = stand_in(tmp_path_factory.mktemp("impostor"))
    impostor = next(impostor_runs)
    try:
        found = check_bridge(settings.model_copy(update={"port": impostor.port}))
        assert not found.reachable
        assert "another certificate" in found.detail and "pair it again" in found.detail
        # Not a request reached it, so neither did the key.
        assert impostor.asked == []
    finally:
        impostor_runs.close()


def test_a_key_is_never_sent_without_a_pinned_certificate() -> None:
    for pin in (None, ""):
        with pytest.raises(ValueError, match="pinned"):
            Bridge("127.0.0.1", 443, 1, pin, KEY)


def test_a_key_the_bridge_no_longer_knows_says_to_pair_again(bridge: StandIn) -> None:
    settings = paired(bridge)
    bridge.scripted.append((403, b"<html>Forbidden</html>"))
    found = check_bridge(settings)
    assert not found.reachable and "refused the application key: pair it again" in found.detail


def test_a_busy_bridge_is_asked_again_and_then_given_up_on(bridge: StandIn) -> None:
    settings = paired(bridge)
    bridge.asked.clear()
    bridge.scripted += [(429, b""), (503, b"")]
    assert check_bridge(settings).reachable
    assert len(bridge.asked) == 3
    bridge.asked.clear()
    bridge.scripted += [(429, b"")] * client.ATTEMPTS
    found = check_bridge(settings)
    assert not found.reachable and "status 429" in found.detail
    assert len(bridge.asked) == client.ATTEMPTS


@pytest.mark.parametrize(
    ("answer", "problem"),
    [
        ((200, {"errors": [{"description": "not\x1b[31m now\n"}], "data": []}), "not?[31m now?"),
        ((500, {"errors": [], "data": []}), "status 500"),
        ((200, b"not JSON"), "status 200, not what was asked"),
        ((200, ["a", "list"]), "status 200, not what was asked"),
        ((200, b"[" * 100_000), "status 200, not what was asked"),
    ],
)
def test_an_answer_that_is_no_answer_says_so(bridge: StandIn, answer, problem) -> None:
    settings = paired(bridge)
    bridge.scripted.append(answer)
    found = check_bridge(settings)
    assert not found.reachable and problem in found.detail, found.detail


def test_only_so_much_of_an_answer_is_read(bridge: StandIn, monkeypatch) -> None:
    settings = paired(bridge)
    monkeypatch.setattr(client, "MAX_REPLY", 10)
    assert "sent more than is read" in check_bridge(settings).detail


def test_a_bridge_that_says_nothing_is_given_up_on(bridge: StandIn) -> None:
    settings = paired(bridge)
    with socket.create_server(("127.0.0.1", 0)) as silent:
        port = silent.getsockname()[1]
        found = check_bridge(settings.model_copy(update={"port": port, "timeout": 1}))
    assert not found.reachable and "did not answer in 1 seconds" in found.detail


@pytest.mark.parametrize(
    "answer",
    [(200, {"errors": [], "data": []}), (0, b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\n\r\n{}")],
    ids=["body", "headers"],
)
def test_a_bridge_that_drips_its_answer_is_given_up_on_in_time(
    bridge: StandIn, answer: tuple[int, object]
) -> None:
    settings = paired(bridge)
    bridge.scripted.append(answer)
    bridge.drip = 0.2  # every byte well within the timeout, all of them far beyond it
    started = time.monotonic()
    found = check_bridge(settings.model_copy(update={"timeout": 1}))
    assert not found.reachable and "did not answer in 1 seconds" in found.detail, found.detail
    assert time.monotonic() - started < 3


def test_asking_a_busy_bridge_again_ends_with_the_timeout(
    bridge: StandIn, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = paired(bridge)
    asked = len(bridge.asked)
    monkeypatch.setattr(client, "PAUSE_SECONDS", 0.8)
    bridge.scripted += [(503, {})] * 4
    found = check_bridge(settings.model_copy(update={"timeout": 1}))
    assert "status 503" in found.detail, found.detail
    assert len(bridge.asked) - asked == 2  # a third try would be past the timeout


def test_a_bridge_with_too_much_asked_of_it_is_not_waited_for(
    bridge: StandIn, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = paired(bridge)
    asked = len(bridge.asked)
    monkeypatch.setattr(turns, "MAX_WAITING", 0)
    with turns.turn((settings.host, settings.port), 1, lambda: HueError("held")):
        found = check_bridge(settings)
    assert not found.reachable and "is busy with other requests" in found.detail, found.detail
    assert len(bridge.asked) == asked
    assert check_bridge(settings).reachable


def test_an_answer_that_is_not_http_says_so(bridge: StandIn) -> None:
    settings = paired(bridge)
    bridge.scripted.append((0, b"hello there\r\n"))
    assert "did not answer in HTTP" in check_bridge(settings).detail


@pytest.mark.parametrize("host", ["127.0.0.1", "a..b"])
def test_a_bridge_that_is_not_there_is_one_line(bridge: StandIn, host: str) -> None:
    settings = paired(bridge)
    with socket.socket() as unused:
        unused.bind(("127.0.0.1", 0))
        port = unused.getsockname()[1]
    found = check_bridge(settings.model_copy(update={"host": host, "port": port}))
    assert not found.reachable and "can't be reached" in found.detail


@pytest.mark.parametrize(
    ("answer", "problem"),
    [
        ([{"error": {"type": 7, "description": "invalid value"}}], "would not pair: invalid value"),
        ({"not": "a list"}, "did not answer as a Hue bridge does"),
        ([{"success": {"username": "bad key\n"}}], "application_key"),
    ],
)
def test_a_pairing_that_goes_wrong_saves_nothing(bridge: StandIn, answer, problem) -> None:
    bridge.scripted.append((200, answer))
    code, _, err = run(*hue("pair", "--host", "127.0.0.1", "--port", str(bridge.port)))
    assert code == 1 and problem in err, err
    assert err.count("\n") == 1 and "bad key" not in err
    assert not HueSettings.load().paired


def test_a_bridge_that_will_not_give_its_id_keeps_the_key_all_the_same(bridge: StandIn) -> None:
    bridge.scripted += [
        (200, [{"success": {"username": KEY}}]),
        (500, {"errors": [], "data": []}),
    ]
    settings = paired(bridge)
    assert (settings.paired, settings.bridge_id) == (True, "")
    assert check_bridge(settings).detail.startswith("the Hue bridge at 127.0.0.1")


def test_each_profile_pairs_its_own_bridge(bridge: StandIn) -> None:
    profiles.create_profile("work")
    paired(bridge, "work")
    assert HueSettings.load("work").paired and not HueSettings.load().paired
    assert run("-p", "work", *hue("status"))[0] == 0
    assert run(*hue("status"))[0] == 1
