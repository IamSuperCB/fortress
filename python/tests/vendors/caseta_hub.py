"""A stand-in Caséta hub: LEAP over TLS on the loopback. It signs with an authority of its own
and, like a hub, takes only callers that authority signed."""

import json
import re
import socketserver
import ssl
import tempfile
import threading
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

VERSION = "1.115"


def _name(named: str) -> x509.Name:
    return x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, named)])


def _key_pem(key: ec.EllipticCurvePrivateKey) -> str:
    return key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    ).decode()


class Authority:
    """One that signs certificates."""

    def __init__(self, named: str = "stand-in hub") -> None:
        self.key = ec.generate_private_key(ec.SECP256R1())
        self.name = _name(named)
        self.pem = self._certificate(self.name, self.key, signs=True)

    def issue(self, named: str) -> tuple[str, str]:
        """A certificate it signed, and that certificate's key."""
        key = ec.generate_private_key(ec.SECP256R1())
        return self._certificate(_name(named), key, signs=False), _key_pem(key)

    def _certificate(
        self, subject: x509.Name, key: ec.EllipticCurvePrivateKey, *, signs: bool
    ) -> str:
        now = datetime.now(UTC)
        made = (
            x509.CertificateBuilder()
            .subject_name(subject)
            .issuer_name(self.name)
            .public_key(key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - timedelta(days=1))
            .not_valid_after(now + timedelta(days=1))
            .add_extension(x509.BasicConstraints(ca=signs, path_length=None), critical=True)
            .sign(self.key, hashes.SHA256())
        )
        return made.public_bytes(serialization.Encoding.PEM).decode()


def _at(kind: str, number: int) -> dict[str, str]:
    return {"href": f"/{kind}/{number}"}


def _device(number: int, name: str, kind: str, room: int | None, zone: int | None) -> dict:
    found: dict[str, Any] = {**_at("device", number), "Name": name, "DeviceType": kind}
    if room is not None:
        found["AssociatedArea"] = _at("area", room)
    if zone is not None:
        found["LocalZones"] = [_at("zone", zone)]
    return found


def house() -> dict[str, Any]:
    """What the hub has, by address."""
    areas = [{**_at("area", 1), "Name": "root"}]
    for number, name in ((2, "Kitchen"), (3, "Living Room"), (4, "Bedroom")):
        areas.append({**_at("area", number), "Name": name, "Parent": _at("area", 1)})
    devices = [
        _device(1, "Smart Bridge", "SmartBridge", 1, None),
        _device(2, "Ceiling", "WallDimmer", 2, 1),
        _device(3, "Pantry", "WallSwitch", 2, 2),
        _device(4, "Coffee", "PlugInSwitch", 2, 3),
        _device(5, "Fan", "CasetaFanSpeedController", 4, 4),
        _device(6, "Blind", "SerenaRollerShade", 3, 5),
        _device(7, "Slats", "SerenaTiltOnlyWoodBlind", 3, 6),
        _device(8, "Remote", "Pico3ButtonRaiseLower", 3, None),
        _device(9, "Garage", "CCO", 3, 7),
        _device(10, "Porch", "WallDimmer", None, 8),
    ]
    buttons = [
        {**_at("virtualbutton", 1), "Name": "Arriving", "IsProgrammed": True},
        {**_at("virtualbutton", 2), "Name": "Button 2", "IsProgrammed": False},
        {**_at("virtualbutton", 3), "IsProgrammed": True},  # a remote's: no name
        {**_at("virtualbutton", 4), "Name": "Leaving", "IsProgrammed": True},
    ]
    found = {
        "/server/1/status/ping": {"PingResponse": {"LEAPVersion": VERSION}},
        "/area": {"Areas": areas},
        "/device": {"Devices": devices},
        "/virtualbutton": {"VirtualButtons": buttons},
    }
    for zone, status in {
        1: {"Level": 50},
        2: {"Level": 0},
        3: {"Level": 100},
        4: {"Level": 50, "FanSpeed": "Medium"},
        5: {"Level": 100},
        6: {"Level": 0},
        7: {"CCOLevel": "Open"},
        8: {"Level": 0},
    }.items():
        found[f"/zone/{zone}/status"] = {"ZoneStatus": {**status, "Zone": _at("zone", zone)}}
    return found


_COMMAND = re.compile(r"/(zone|virtualbutton)/([0-9]+)/commandprocessor")


def reply(asked: dict, body: object = None, status: str = "200 OK") -> bytes:
    """An answer to a request, as a hub sends it."""
    header = {**asked["Header"], "StatusCode": status}
    message: dict[str, Any] = {"CommuniqueType": "ReadResponse", "Header": header}
    if body is not None:
        message["Body"] = body
    return json.dumps(message).encode() + b"\r\n"


#: What a hub says of its own accord, which answers nothing.
UNASKED = b'{"CommuniqueType": "UpdateResponse", "Header": {"Url": "/zone/1/status"}}\r\n'


@dataclass
class StandIn:
    """What the hub does, and what it was asked."""

    authority: Authority = field(default_factory=Authority)
    port: int = 0
    #: Every request, as it came.
    asked: list[dict] = field(default_factory=list)
    #: Given instead of the usual answers, in order: what to send, or None to hang up.
    scripted: list[Callable[[dict], bytes | None]] = field(default_factory=list)
    house: dict[str, Any] = field(default_factory=house)

    def answer(self, asked: dict) -> bytes | None:
        if self.scripted:
            return self.scripted.pop(0)(asked)
        if asked["CommuniqueType"] == "CreateRequest":
            return self._command(asked)
        body = self.house.get(asked["Header"]["Url"])
        if body is None:
            return UNASKED + reply(asked, {"Message": "Not found"}, "404 NotFound")
        return UNASKED + reply(asked, body)

    def _command(self, asked: dict) -> bytes:
        """Do as told: move or stop a zone, or press a button."""
        url, command = asked["Header"]["Url"], asked["Body"]["Command"]
        found = _COMMAND.fullmatch(url)
        status = self.house.get(f"/zone/{found[2]}/status") if found else None
        if found and found[1] == "zone" and status:
            if command["CommandType"] == "GoToLevel":
                [each] = command["Parameter"]
                status["ZoneStatus"]["Level"] = each["Value"]
            elif command["CommandType"] == "GoToFanSpeed":
                status["ZoneStatus"]["FanSpeed"] = command["FanSpeedParameters"]["FanSpeed"]
            return reply(asked, status, "201 Created")
        buttons = [each["href"] for each in self.house["/virtualbutton"]["VirtualButtons"]]
        if found and found[1] == "virtualbutton" and f"/virtualbutton/{found[2]}" in buttons:
            return reply(asked, None, "201 Created")
        return reply(asked, {"Message": "Not found"}, "404 NotFound")

    def urls(self) -> list[str]:
        return [each["Header"]["Url"] for each in self.asked]

    def commands(self) -> list[tuple[str, object]]:
        """What it was told to do: a zone and a level, a speed or a word, or a button."""
        found = []
        for each in self.asked:
            if each["CommuniqueType"] != "CreateRequest":
                continue
            kind, number = _COMMAND.fullmatch(each["Header"]["Url"]).groups()
            command = each["Body"]["Command"]
            if "Parameter" in command:
                what = command["Parameter"][0]["Value"]
            else:
                parameters = command.get("FanSpeedParameters", {})
                what = parameters.get("FanSpeed", command["CommandType"])
            found.append((f"{kind} {number}", what))
        return found

    def pairing_data(self, signer: Authority | None = None) -> dict[str, str]:
        """What a pairing with this hub gives: a certificate it signed, the key of that, and its
        authority. `signer` gives a certificate the hub did not sign."""
        certificate, key = (signer or self.authority).issue("pylutron_caseta")
        return {"key": key, "cert": certificate, "ca": self.authority.pem, "version": VERSION}


class _Server(socketserver.ThreadingTCPServer):
    """A server that says nothing of a caller who hangs up, as one refusing a certificate
    does."""

    daemon_threads = True

    def handle_error(self, request: object, client_address: object) -> None:
        pass


def stand_in() -> Iterator[StandIn]:
    """Run one until the caller is done with it."""
    hub = StandIn()
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.verify_mode = ssl.CERT_REQUIRED
    context.load_verify_locations(cadata=hub.authority.pem)
    with tempfile.TemporaryDirectory() as folder:
        shown = Path(folder) / "hub.pem"
        certificate, key = hub.authority.issue("stand-in hub server")
        shown.write_text(key + certificate)
        context.load_cert_chain(shown)

    class Handler(socketserver.BaseRequestHandler):
        def handle(self) -> None:
            with (
                context.wrap_socket(self.request, server_side=True) as secured,
                secured.makefile("rb") as lines,
            ):
                for line in lines:
                    asked = json.loads(line)
                    hub.asked.append(asked)
                    answer = hub.answer(asked)
                    if answer is None:
                        return
                    secured.sendall(answer)

    server = _Server(("127.0.0.1", 0), Handler)
    hub.port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield hub
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


@pytest.fixture
def hub() -> Iterator[StandIn]:
    """A stand-in hub."""
    yield from stand_in()
