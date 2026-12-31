"""What is asked of a paired bridge, over its API (version 2)."""

from typing import Any

from iamsupercb.vendors.base import VendorStatus, plain
from iamsupercb.vendors.philips.hue.client import Bridge, Reply
from iamsupercb.vendors.philips.hue.errors import HueError, HueNotPairedError, HueUnknownError
from iamsupercb.vendors.philips.hue.settings import HueSettings

_RESOURCES = "/clip/v2/resource"
_REFUSED = (401, 403)


def connected(settings: HueSettings) -> Bridge:
    """The bridge of settings that are paired.

    Raises:
        HueNotPairedError: they are not.
    """
    if not settings.paired:
        raise HueNotPairedError("no Hue bridge is paired: see `vendors philips hue pair`")
    return Bridge(
        settings.host,
        settings.port,
        settings.timeout,
        settings.certificate_sha256,
        settings.application_key.get_secret_value(),
    )


def _data(bridge: Bridge, reply: Reply) -> list[dict[str, Any]]:
    """What a reply of the API holds, if it did what was asked."""
    if reply.status in _REFUSED:
        raise HueError(f"the Hue bridge at {bridge} refused the application key: pair it again")
    if reply.status == 404:
        raise HueUnknownError(f"the Hue bridge at {bridge} has nothing with that ID")
    body = reply.body if isinstance(reply.body, dict) else {}
    errors, data = body.get("errors"), body.get("data")
    if errors:
        first = errors[0] if isinstance(errors, list) and isinstance(errors[0], dict) else {}
        said = plain(first.get("description")) or f"status {reply.status}"
        raise HueError(f"the Hue bridge at {bridge} reports: {said}")
    if reply.status >= 400 or not isinstance(data, list):
        raise HueError(
            f"the Hue bridge at {bridge} answered with status {reply.status}, not what was asked"
        )
    return [item for item in data if isinstance(item, dict)]


def resources(bridge: Bridge, kind: str = "") -> list[dict[str, Any]]:
    """Every resource of one kind, such as `light`, or of all kinds, each naming its `type`."""
    return _data(bridge, bridge.request("GET", f"{_RESOURCES}/{kind}".rstrip("/")))


def one(bridge: Bridge, kind: str, ident: str) -> dict[str, Any]:
    """One resource. `ident` must have been checked to be an ID."""
    found = _data(bridge, bridge.request("GET", f"{_RESOURCES}/{kind}/{ident}"))
    if not found:
        raise HueUnknownError(f"the Hue bridge at {bridge} has nothing with that ID")
    return found[0]


def change(bridge: Bridge, kind: str, ident: str, body: dict[str, Any]) -> None:
    """Change one resource. `ident` must have been checked to be an ID."""
    _data(bridge, bridge.request("PUT", f"{_RESOURCES}/{kind}/{ident}", body))


def check_bridge(settings: HueSettings) -> VendorStatus:
    """Ask the paired bridge about itself and say how it went. It blocks until then."""
    try:
        bridge = connected(settings)
        resources(bridge, "bridge")
    except HueError as error:
        return VendorStatus(settings.vendor, False, None, str(error))
    named = f"the Hue bridge {settings.bridge_id}".rstrip()
    return VendorStatus(settings.vendor, True, None, f"{named} at {bridge} answered")
