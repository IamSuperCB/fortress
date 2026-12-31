"""Pairing: getting a bridge to give this app a key, which takes a press of its button."""

import time

from iamsupercb import config, documents, paths
from iamsupercb.log import get_logger
from iamsupercb.vendors.base import plain
from iamsupercb.vendors.philips.hue.bridge import connected, resources
from iamsupercb.vendors.philips.hue.client import Bridge, Reply
from iamsupercb.vendors.philips.hue.errors import HueError
from iamsupercb.vendors.philips.hue.settings import HueSettings

#: How long the button is waited for, and how often the bridge is asked meanwhile.
WAIT_SECONDS = 30
EVERY_SECONDS = 2.0
_BUTTON_NOT_PRESSED = 101

logger = get_logger(__name__)


def _key(bridge: Bridge, reply: Reply) -> str:
    """The key in an answer to a pairing, or empty while the button has not been pressed."""
    body = reply.body
    first = body[0] if isinstance(body, list) and body and isinstance(body[0], dict) else {}
    success, error = first.get("success"), first.get("error")
    if isinstance(success, dict) and isinstance(success.get("username"), str):
        return success["username"]
    if isinstance(error, dict):
        if error.get("type") == _BUTTON_NOT_PRESSED:
            return ""
        said = plain(error.get("description"))
        raise HueError(f"the Hue bridge at {bridge} would not pair: {said}")
    raise HueError(
        f"what answers at {bridge} did not answer as a Hue bridge does (status {reply.status})"
    )


def _bridge_id(settings: HueSettings) -> str:
    """The ID of a bridge just paired, or empty if it does not say."""
    try:
        found = resources(connected(settings), "bridge")
    except HueError as error:
        # The key is given already, so it is kept: `status` will say what is wrong.
        logger.warning("Hue bridge paired, but it could not be asked for its ID: %s", error)
        return ""
    return plain(found[0].get("bridge_id"), 64) if found else ""


def asked_of(host: str | None, port: int | None, scope: paths.Scope = None) -> HueSettings:
    """A profile's settings with the address to pair with, where one is given."""
    settings = HueSettings.load(scope)
    given = {name: value for name, value in (("host", host), ("port", port)) if value is not None}
    wanted = documents.parse(
        settings.document, HueSettings, {**settings.document_values(), **given}
    )
    if not wanted.host:
        raise HueError("no address: give the bridge's with --host (the Hue app shows it)")
    return wanted


def pair(
    settings: HueSettings, scope: paths.Scope = None, wait: float = WAIT_SECONDS
) -> HueSettings:
    """Get a key from the bridge at the settings' address, and keep it with the certificate the
    bridge showed. It blocks until the button is pressed, for up to `wait` seconds.

    Raises:
        HueError: the bridge can't be reached or would not pair, or the button was not pressed.
    """
    asking = {"devicetype": f"{paths.app_name()}#iamsupercb"}
    deadline = time.monotonic() + wait
    pin = None
    while True:
        bridge = Bridge(settings.host, settings.port, settings.timeout, pin)
        reply = bridge.request("POST", "/api", asking)
        # From the first answer on, it must be the same one that answers.
        pin = reply.fingerprint
        key = _key(bridge, reply)
        if key:
            break
        if time.monotonic() >= deadline:
            raise HueError("the button of the bridge was not pressed in time: run it again")
        time.sleep(EVERY_SECONDS)
    values = {**settings.document_values(), "application_key": key, "certificate_sha256": pin}
    paired = documents.parse(settings.document, HueSettings, {**values, "bridge_id": ""})
    paired = paired.model_copy(update={"bridge_id": _bridge_id(paired)})
    config.save_config(paired.document, paired.document_values(), scope)
    logger.info("Hue bridge %s paired", paired.bridge_id or "of unknown ID")
    return paired
