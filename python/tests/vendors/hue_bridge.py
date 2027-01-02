"""A stand-in Hue bridge: HTTPS on the loopback, with a certificate of its own that, like a
bridge's, names its ID and no address."""

import hashlib
import json
import ssl
import threading
import time
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

BRIDGE_ID = "001788fffe000001"
KEY = "stand-in-application-KEY_0123456789"
RESOURCES = "/clip/v2/resource"


def uid(number: int) -> str:
    """A resource's ID."""
    return f"00000000-0000-4000-8000-{number:012d}"


# A kitchen, which lists devices, an office, which lists a light, a lamp in no room, and a zone of
# lights from all three.
KITCHEN, OFFICE = uid(31), uid(32)
CEILING, COUNTER, BOOKSHELF, DESK = uid(21), uid(22), uid(23), uid(24)
KITCHEN_LIGHTS, OFFICE_LIGHTS = uid(41), uid(42)
RELAX, BRIGHT, OFFICE_RELAX = uid(51), uid(52), uid(53)
UPSTAIRS, UPSTAIRS_LIGHTS, EVERYWHERE = uid(61), uid(43), uid(54)


def _resource(kind: str, ident: str, **parts: Any) -> dict[str, Any]:
    return {"type": kind, "id": ident, **parts}


def _refs(kind: str, *idents: str) -> list[dict[str, str]]:
    return [{"rtype": kind, "rid": ident} for ident in idents]


def house() -> dict[str, dict[str, Any]]:
    """All the resources of the stand-in's house, by ID."""
    found = [_resource("bridge", uid(1), bridge_id=BRIDGE_ID)]
    for device, light, name, on, brightness in (
        (uid(11), CEILING, "Ceiling", True, 79.8),
        (uid(12), COUNTER, "Counter", False, None),
        (uid(13), BOOKSHELF, "Bookshelf", True, 0.4),
        (uid(14), DESK, "desk", False, 40.0),
    ):
        owner = {"rtype": "device", "rid": device}
        lamp = _resource("light", light, owner=owner, metadata={"name": name}, on={"on": on})
        if brightness is not None:
            lamp["dimming"] = {"brightness": brightness}
        services = _refs("light", light)
        found += [_resource("device", device, metadata={"name": name}, services=services), lamp]
    for room, name, children, group in (
        (KITCHEN, "Kitchen", _refs("device", uid(11), uid(12)), KITCHEN_LIGHTS),
        (OFFICE, "Office", _refs("light", BOOKSHELF), OFFICE_LIGHTS),
    ):
        services = _refs("grouped_light", group)
        found.append(
            _resource("room", room, metadata={"name": name}, children=children, services=services)
        )
    found += [
        _resource("grouped_light", KITCHEN_LIGHTS, on={"on": True}, dimming={"brightness": 79.8}),
        _resource("grouped_light", OFFICE_LIGHTS, on={"on": True}),
        _resource("grouped_light", UPSTAIRS_LIGHTS, on={"on": True}, dimming={"brightness": 20.2}),
        _resource(
            "zone",
            UPSTAIRS,
            metadata={"name": "Upstairs"},
            children=_refs("light", COUNTER, BOOKSHELF, DESK),
            services=_refs("grouped_light", UPSTAIRS_LIGHTS),
        ),
    ]
    for scene, name, kind, group in (
        (RELAX, "Relax", "room", KITCHEN),
        (BRIGHT, "Bright", "room", KITCHEN),
        (OFFICE_RELAX, "Relax", "room", OFFICE),
        (EVERYWHERE, "Everywhere", "zone", UPSTAIRS),
    ):
        where = {"rtype": kind, "rid": group}
        found.append(_resource("scene", scene, metadata={"name": name}, group=where))
    return {each["id"]: each for each in found}


@dataclass
class Asked:
    """A request the bridge received."""

    method: str
    path: str
    key: str | None
    body: Any


@dataclass
class StandIn:
    """What the bridge does, and what it was asked."""

    port: int = 0
    fingerprint: str = ""
    #: How many pairings are answered "button not pressed" first, or None for all of them.
    presses_after: int | None = 0
    asked: list[Asked] = field(default_factory=list)
    #: Answers given first, in order: a status and a body, as bytes or as what JSON holds. With
    #: status 0 the bytes are sent as they are, in place of an answer in HTTP.
    scripted: list[tuple[int, object]] = field(default_factory=list)
    #: Seconds before each byte of an answer, which then comes one at a time.
    drip: float = 0
    resources: dict[str, dict[str, Any]] = field(default_factory=house)

    def changes(self) -> list[tuple[str, Any]]:
        """What it was told to change: the path under `resource/`, and the body."""
        return [
            (each.path.removeprefix(f"{RESOURCES}/"), each.body)
            for each in self.asked
            if each.method == "PUT"
        ]

    def answer(self, asked: Asked) -> tuple[int, object]:
        if self.scripted:
            return self.scripted.pop(0)
        if (asked.method, asked.path) == ("POST", "/api"):
            return 200, self._pairing()
        if asked.key != KEY:
            return 403, {"errors": [{"description": "unauthorized user"}], "data": []}
        return self._resource(asked)

    def _resource(self, asked: Asked) -> tuple[int, object]:
        missing = 404, {"errors": [{"description": "Not Found"}], "data": []}
        if asked.path == RESOURCES:
            return 200, {"errors": [], "data": list(self.resources.values())}
        kind, _, ident = asked.path.removeprefix(f"{RESOURCES}/").partition("/")
        if not ident:
            found = [each for each in self.resources.values() if each["type"] == kind]
            return 200, {"errors": [], "data": found}
        item = self.resources.get(ident)
        if item is None or item["type"] != kind:
            return missing
        if asked.method == "PUT":
            for name in ("on", "dimming"):
                if name in asked.body:
                    item[name] = {**item.get(name, {}), **asked.body[name]}
            return 200, {"errors": [], "data": [{"rid": ident, "rtype": kind}]}
        return 200, {"errors": [], "data": [item]}

    def _pairing(self) -> list[dict[str, Any]]:
        if self.presses_after is None or self.presses_after > 0:
            if self.presses_after:
                self.presses_after -= 1
            return [{"error": {"type": 101, "description": "link button not pressed"}}]
        return [{"success": {"username": KEY}}]


def _certificate(folder: Path) -> tuple[Path, Path, str]:
    """A self-signed certificate, its key and its SHA-256."""
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, BRIDGE_ID)])
    now = datetime.now(UTC)
    made = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(days=1))
        .not_valid_after(now + timedelta(days=1))
        .sign(key, hashes.SHA256())
    )
    certificate, private = folder / "bridge.pem", folder / "bridge.key"
    certificate.write_bytes(made.public_bytes(serialization.Encoding.PEM))
    private.write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    shown = made.public_bytes(serialization.Encoding.DER)
    return certificate, private, hashlib.sha256(shown).hexdigest()


class _Quiet(ThreadingHTTPServer):
    """A server that says nothing of a caller who hangs up, as one refusing the certificate
    does."""

    daemon_threads = True

    def handle_error(self, request: object, client_address: object) -> None:
        pass


def stand_in(folder: Path) -> Iterator[StandIn]:
    """Run one until the caller is done with it."""
    certificate, private, fingerprint = _certificate(folder)
    bridge = StandIn(fingerprint=fingerprint)

    class Handler(BaseHTTPRequestHandler):
        def _handle(self) -> None:
            length = int(self.headers.get("Content-Length") or 0)
            body = json.loads(self.rfile.read(length)) if length else None
            asked = Asked(self.command, self.path, self.headers.get("hue-application-key"), body)
            bridge.asked.append(asked)
            status, answer = bridge.answer(asked)
            data = answer if isinstance(answer, bytes) else json.dumps(answer).encode()
            if not status:
                self._send(data)
                return
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self._send(data)

        def _send(self, data: bytes) -> None:
            if not bridge.drip:
                self.wfile.write(data)
                return
            for byte in data:
                time.sleep(bridge.drip)
                self.wfile.write(bytes([byte]))

        do_GET = do_POST = do_PUT = _handle

        def log_message(self, format: str, *args: object) -> None:
            pass

    server = _Quiet(("127.0.0.1", 0), Handler)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(certificate, private)
    server.socket = context.wrap_socket(server.socket, server_side=True)
    bridge.port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield bridge
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


@pytest.fixture
def bridge(tmp_path_factory: pytest.TempPathFactory) -> Iterator[StandIn]:
    """A stand-in bridge whose button counts as pressed."""
    yield from stand_in(tmp_path_factory.mktemp("bridge"))
