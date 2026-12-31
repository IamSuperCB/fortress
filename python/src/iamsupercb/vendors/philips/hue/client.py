"""HTTPS to one Hue bridge, whose certificate must be the one pinned when it was paired.

A bridge's certificate names the bridge's ID and no address, so it can't be checked the usual
way. Instead its SHA-256 is compared with the pinned one as soon as the connection is made, and
before anything is sent over it.
"""

import hashlib
import hmac
import http.client
import json
import ssl
import threading
import time
from collections import defaultdict
from dataclasses import dataclass

from iamsupercb.vendors.philips.hue.errors import HueCertificateError, HueError

#: The most of a reply that is read. All a large home holds is well under this.
MAX_REPLY = 4 * 1024 * 1024
#: A bridge answers 429 to more than a few requests at once, and 503 when it is busy.
ATTEMPTS = 4
PAUSE_SECONDS = 0.25
_BUSY = (429, 503)

#: One request at a time to each bridge.
_turns: defaultdict[tuple[str, int], threading.Lock] = defaultdict(threading.Lock)


@dataclass(frozen=True)
class Reply:
    """What a bridge answered."""

    status: int
    #: The JSON it sent, or None if it sent none that can be read.
    body: object
    #: The SHA-256 of the certificate it showed.
    fingerprint: str


class _Pinned(http.client.HTTPSConnection):
    """A connection that sends nothing unless the other end shows the pinned certificate."""

    def __init__(self, host: str, port: int, timeout: float, pin: str | None) -> None:
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        context.minimum_version = ssl.TLSVersion.TLSv1_2
        # Neither a name nor an authority is checked: the certificate itself is, in `connect`.
        context.check_hostname = False
        context.verify_mode = ssl.CERT_NONE
        super().__init__(host, port, timeout=timeout, context=context)
        self._pin = pin
        self.fingerprint = ""

    def connect(self) -> None:
        super().connect()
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
        """Ask the bridge, again for a while if it is too busy.

        Raises:
            HueCertificateError: another certificate was shown; nothing was sent.
            HueError: the bridge can't be reached or did not answer in HTTP.
        """
        with _turns[(self.host, self.port)]:
            for attempt in range(1, ATTEMPTS + 1):
                reply = self._once(method, path, body)
                if reply.status not in _BUSY or attempt == ATTEMPTS:
                    break
                time.sleep(PAUSE_SECONDS * attempt)
        return reply

    def _once(self, method: str, path: str, body: object) -> Reply:
        connection = _Pinned(self.host, self.port, self.timeout, self._pin)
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
