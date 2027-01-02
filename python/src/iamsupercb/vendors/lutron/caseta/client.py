"""TLS to one Caséta hub, and LEAP over it: one JSON object a line, each way.

The hub must show a certificate signed by the authority it gave at pairing, and is shown the
certificate it signed for this app then. Its certificate names no address, so no name is checked.
"""

import contextlib
import functools
import json
import socket
import ssl
import tempfile
import time
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from iamsupercb import permissions
from iamsupercb.turns import turn
from iamsupercb.vendors.base import plain
from iamsupercb.vendors.lutron.caseta.errors import (
    CasetaCertificateError,
    CasetaError,
    CasetaRefusedError,
    CasetaUnknownError,
)

#: The most that is read while one answer is waited for. All a large home holds is well under this.
MAX_REPLY = 4 * 1024 * 1024
#: How many `timeout`s one connection may take in all. A look or a change asks many things, and
#: each answer has a `timeout` of its own.
TIMEOUTS_IN_ALL = 3


@functools.lru_cache(maxsize=8)
def _context(certificate: str, private_key: str, hub_ca: str) -> ssl.SSLContext:
    """What a connection is secured with. Made once, so that the key is seldom written out."""
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)  # requires a certificate, trusts none yet
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.check_hostname = False
    context.load_verify_locations(cadata=hub_ca)
    # `ssl` only loads a key from a file: a private one, gone as soon as it is loaded.
    with tempfile.TemporaryDirectory() as folder:
        client = Path(folder) / "client.pem"
        permissions.create_private_file(client, f"{private_key}\n{certificate}".encode())
        context.load_cert_chain(client)
    return context


class Connection:
    """An open connection to a hub, which answers nothing after the moment `until`."""

    def __init__(self, secured: ssl.SSLSocket, name: str, timeout: float, until: float) -> None:
        self._socket, self._name, self._timeout = secured, name, timeout
        self._until = until
        self._waiting = bytearray()

    def read(self, url: str) -> dict[str, Any]:
        """What the hub has at an address, such as `/device`."""
        return self.request("ReadRequest", url)

    def request(self, kind: str, url: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
        """Ask one thing, and give the body of the answer, which may be empty.

        Raises:
            CasetaUnknownError: the hub has nothing there.
            CasetaRefusedError: it would not.
            CasetaError: what came was no answer.
        """
        tag = uuid.uuid4().hex
        message: dict[str, Any] = {
            "CommuniqueType": kind,
            "Header": {"ClientTag": tag, "Url": url},
        }
        if body is not None:
            message["Body"] = body
        deadline = min(time.monotonic() + self._timeout, self._until)
        self._socket.settimeout(self._left(deadline))
        self._socket.sendall(json.dumps(message).encode() + b"\r\n")
        header, reply = self._answer(tag, deadline)
        said = plain(header.get("StatusCode"))  # such as `200 OK`
        status = said.partition(" ")[0]
        found = reply.get("Body")
        found = found if isinstance(found, dict) else {}
        if len(status) == 3 and status.startswith("2"):
            return found
        if status == "404":
            raise CasetaUnknownError(f"the Caséta hub at {self._name} has nothing with that ID")
        why = plain(found.get("Message")) or said or "it gave no status"
        raise CasetaRefusedError(f"the Caséta hub at {self._name} would not do that: {why}")

    def _answer(self, tag: str, deadline: float) -> tuple[dict[str, Any], dict[str, Any]]:
        """The answer with this tag, and its header. A hub also says things unasked: those are
        passed over."""
        read = 0
        while True:
            line = self._line(deadline)
            read += len(line)
            if read > MAX_REPLY:
                raise CasetaError(f"the Caséta hub at {self._name} sent more than is read")
            try:
                reply = json.loads(line)
            except (ValueError, RecursionError):
                reply = None
            if not isinstance(reply, dict):
                raise CasetaError(
                    f"what answers at {self._name} does not answer as a Caséta hub does"
                )
            header = reply.get("Header")
            if isinstance(header, dict) and header.get("ClientTag") == tag:
                return header, reply

    def _line(self, deadline: float) -> bytes:
        while (end := self._waiting.find(b"\n")) < 0:
            if len(self._waiting) > MAX_REPLY:
                raise CasetaError(f"the Caséta hub at {self._name} sent more than is read")
            self._socket.settimeout(self._left(deadline))
            found = self._socket.recv(65536)
            if not found:
                raise CasetaError(f"the Caséta hub at {self._name} closed the connection")
            self._waiting += found
        line = bytes(self._waiting[: end + 1])
        del self._waiting[: end + 1]
        return line

    def _left(self, deadline: float) -> float:
        """The seconds left, so that a hub can't stretch one answer out for ever."""
        left = deadline - time.monotonic()
        if left <= 0:
            raise TimeoutError
        return left


class SmartHub:
    """One hub at an address, with what pairing gave."""

    def __init__(
        self,
        host: str,
        port: int,
        timeout: float,
        certificate: str,
        private_key: str,
        hub_ca: str,
    ) -> None:
        self.host, self.port, self.timeout = host, port, timeout
        self._pems = (certificate, private_key, hub_ca)

    def __str__(self) -> str:
        return f"{self.host}:{self.port}"

    @property
    def identity(self) -> tuple[str, ...]:
        """What tells one hub, as one pairing reaches it, from another."""
        return (str(self), *self._pems)

    @contextlib.contextmanager
    def turn(self) -> Iterator[None]:
        """The hub to oneself.

        Raises:
            CasetaError: too much is asked of it at once.
        """
        with turn((self.host, self.port), self.timeout, self._too_busy):
            yield

    @contextlib.contextmanager
    def connection(self) -> Iterator[Connection]:
        """A connection for one operation, which has the hub to itself until it is done, and
        `TIMEOUTS_IN_ALL` times `timeout` at most.

        Raises:
            CasetaCertificateError: what answered is not the hub; nothing was sent to it.
            CasetaError: the hub can't be reached, what it was told is no longer good, or too much
                is asked of it at once.
        """
        with self.turn(), self.opened() as connection:
            yield connection

    @contextlib.contextmanager
    def opened(self) -> Iterator[Connection]:
        """A connection, for one who has the turn already: see `connection`."""
        context = self._context()
        in_all = TIMEOUTS_IN_ALL * self.timeout
        until = time.monotonic() + in_all
        try:
            with (
                socket.create_connection((self.host, self.port), self.timeout) as raw,
                context.wrap_socket(raw) as secured,
            ):
                yield Connection(secured, str(self), self.timeout, until)
        except ssl.SSLCertVerificationError:
            raise CasetaCertificateError(
                f"what answers at {self} is not the hub that was paired, so nothing was sent "
                "to it: if the hub was reset or replaced, pair it again"
            ) from None
        except ssl.SSLError as error:
            raise CasetaError(
                f"the Caséta hub at {self} would not make a secure connection "
                f"({error.reason}): if it was reset, pair it again"
            ) from None
        except TimeoutError:
            slow = f"did not answer in {self.timeout} seconds"
            if time.monotonic() >= until:
                slow = f"did not finish answering in {in_all} seconds"
            raise CasetaError(f"the Caséta hub at {self} {slow}") from None
        # `UnicodeError`: a name such as `a..b` can't be looked up at all.
        except (OSError, UnicodeError) as error:
            reason = getattr(error, "strerror", None) or type(error).__name__
            raise CasetaError(f"the Caséta hub at {self} can't be reached: {reason}") from None

    def _too_busy(self) -> CasetaError:
        return CasetaError(f"the Caséta hub at {self} is busy with other requests: try again")

    def _context(self) -> ssl.SSLContext:
        try:
            return _context(*self._pems)
        except (ssl.SSLError, ValueError, TypeError):
            raise CasetaError(
                "the certificate or key in vendor_lutron_caseta can't be used: pair the hub again"
            ) from None
