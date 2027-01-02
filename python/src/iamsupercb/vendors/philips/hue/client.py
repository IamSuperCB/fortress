"""HTTPS to one Hue bridge, whose certificate must be the one pinned when it was paired.

A bridge's certificate names the bridge's ID and no address, so it can't be checked the usual
way. Instead its SHA-256 is compared with the pinned one as soon as the connection is made, and
before anything is sent over it.
"""

import hashlib
import hmac
import http.client
import json
import math
import ssl
import time
from dataclasses import dataclass
from typing import Any

from iamsupercb.turns import turn
from iamsupercb.vendors.philips.hue.errors import HueCertificateError, HueError

#: The most of a reply that is read. All a large home holds is well under this.
MAX_REPLY = 4 * 1024 * 1024
#: A bridge answers 429 to more than a few requests at once, and 503 when it is busy.
ATTEMPTS = 4
PAUSE_SECONDS = 0.25
_BUSY = (429, 503)


@dataclass(frozen=True)
class Reply:
    """What a bridge answered."""

    status: int
    #: The JSON it sent, or None if it sent none that can be read.
    body: object
    #: The SHA-256 of the certificate it showed.
    fingerprint: str


def _left(until: float) -> float:
    """The seconds until a moment of `time.monotonic`.

    Raises:
        TimeoutError: it is past.
    """
    left = until - time.monotonic()
    if left <= 0:
        raise TimeoutError
    return left


class _Timed(ssl.SSLSocket):
    """A socket whose reads are all over by one moment, however little each of them brings. A
    timeout alone starts anew with every byte."""

    until = math.inf

    def recv_into(self, buffer: Any, nbytes: int | None = None, flags: int = 0) -> int:
        self.settimeout(_left(self.until))
        return super().recv_into(buffer, nbytes, flags)


class _Pinned(http.client.HTTPSConnection):
    """A connection that sends nothing unless the other end shows the pinned certificate, and that
    is over by the moment `until`."""

    def __init__(self, host: str, port: int, until: float, pin: str | None) -> None:
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        context.minimum_version = ssl.TLSVersion.TLSv1_2
        # Neither a name nor an authority is checked: the certificate itself is, in `connect`.
        context.check_hostname = False
        context.verify_mode = ssl.CERT_NONE
        context.sslsocket_class = _Timed
        super().__init__(host, port, context=context)
        self._tls, self._until, self._pin = context, until, pin
        self.fingerprint = ""

    def connect(self) -> None:
        # In two steps, so that the handshake has only what connecting left.
        self.timeout = _left(self._until)
        http.client.HTTPConnection.connect(self)
        self.sock.settimeout(_left(self._until))
        self.sock = self._tls.wrap_socket(self.sock, server_hostname=self.host)
        self.sock.until = self._until
        shown = self.sock.getpeercert(binary_form=True) or b""
        self.fingerprint = hashlib.sha256(shown).hexdigest()
        if self._pin is not None and not hmac.compare_digest(self.fingerprint, self._pin):
            self.close()
            raise HueCertificateError(
                f"what answers at {self.host}:{self.port} shows another certificate than the "
                "bridge did when it was paired, so nothing was sent to it: if the bridge was "
                "reset or replaced, pair it again"
            )


class Bridge:
    """One bridge at an address.

    With `pin` None any certificate is taken, which only the start of a pairing does; no key is
    sent then.
    """

    def __init__(
        self, host: str, port: int, timeout: float, pin: str | None, key: str = ""
    ) -> None:
        if key and not pin:
            raise ValueError("an application key is only sent to a pinned certificate")
        self.host, self.port, self.timeout = host, port, timeout
        self._pin, self._key = pin, key

    def __str__(self) -> str:
        return f"{self.host}:{self.port}"

    def request(self, method: str, path: str, body: object = None) -> Reply:
        """Ask the bridge, again for a while if it is too busy. All of it takes `timeout` seconds at
        most.

        Raises:
            HueCertificateError: another certificate was shown; nothing was sent.
            HueError: the bridge can't be reached, did not answer in HTTP, or has too much asked of
                it at once.
        """
        with turn((self.host, self.port), self.timeout, self._too_busy):
            until = time.monotonic() + self.timeout
            for attempt in range(1, ATTEMPTS + 1):
                reply = self._once(method, path, body, until)
                pause = PAUSE_SECONDS * attempt
                over = time.monotonic() + pause >= until
                if reply.status not in _BUSY or attempt == ATTEMPTS or over:
                    break
                time.sleep(pause)
        return reply

    def _too_busy(self) -> HueError:
        return HueError(f"the Hue bridge at {self} is busy with other requests: try again")

    def _once(self, method: str, path: str, body: object, until: float) -> Reply:
        connection = _Pinned(self.host, self.port, until, self._pin)
        try:
            connection.connect()
            headers = {"Accept": "application/json"}
            if self._key:
                headers["hue-application-key"] = self._key
            data = None
            if body is not None:
                headers["Content-Type"] = "application/json"
                data = json.dumps(body).encode()
            connection.request(method, path, body=data, headers=headers)
            response = connection.getresponse()
            raw = response.read(MAX_REPLY + 1)
        except TimeoutError:
            raise HueError(
                f"the Hue bridge at {self} did not answer in {self.timeout} seconds"
            ) from None
        # `UnicodeError`: a name such as `a..b` can't be looked up at all.
        except (OSError, UnicodeError) as error:
            reason = getattr(error, "strerror", None) or type(error).__name__
            raise HueError(f"the Hue bridge at {self} can't be reached: {reason}") from None
        except http.client.HTTPException:
            raise HueError(f"the Hue bridge at {self} did not answer in HTTP") from None
        finally:
            connection.close()
        if len(raw) > MAX_REPLY:
            raise HueError(f"the Hue bridge at {self} sent more than is read")
        try:
            parsed = json.loads(raw)
        except (ValueError, RecursionError):
            parsed = None
        return Reply(response.status, parsed, connection.fingerprint)
