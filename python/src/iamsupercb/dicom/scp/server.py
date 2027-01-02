"""Accepting associations: who may call which AE title, and what each is served with."""

import contextlib
import copy
import math
import socket
import socketserver
import ssl
import sys
import threading
import time
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from iamsupercb import profiles
from iamsupercb.dicom.errors import DicomServerError
from iamsupercb.dicom.netlog import quiet
from iamsupercb.dicom.repo.factory import LazyArchive, archive_of
from iamsupercb.dicom.scp.echo import handle_echo
from iamsupercb.dicom.scp.find import handle_find
from iamsupercb.dicom.scp.get import handle_get
from iamsupercb.dicom.scp.move import handle_move
from iamsupercb.dicom.scp.settings import AeTitle, ScpSettings
from iamsupercb.dicom.scp.store import make_handle_store
from iamsupercb.dicom.sop_classes import QUERY_SOP_CLASSES
from iamsupercb.dicom.tls import build_server_context, warn_if_exposed
from iamsupercb.dicom.transfer_syntaxes import resolve_transfer_syntaxes, without_deflated
from iamsupercb.errors import CoreError
from iamsupercb.log import get_logger

if TYPE_CHECKING:
    from pynetdicom.events import Event

# Rejections are permanent and from the service user, with these reasons.
NO_REASON = 0x01
CALLING_AE_UNKNOWN = 0x03
CALLED_AE_UNKNOWN = 0x07
# The one exception, of the DICOM presentation layer and worth another try.
LOCAL_LIMIT_EXCEEDED = 0x02
#: How many connections may be open that no association was made of, from one address and in all.
#: Each costs two threads until it asks for one or its time runs out. One past either closes the
#: one that has waited longest, so a caller that asks at once still gets in.
MAX_WAITING_PER_ADDRESS = 32
MAX_WAITING = 128
#: How long an association is given to end as the listener stops, before its socket is shut.
ABORT_GRACE = 2
# Explicit and implicit little endian, then the lossless compressions made here.
_PREFERRED = (
    "1.2.840.10008.1.2.1",
    "1.2.840.10008.1.2",
    "1.2.840.10008.1.2.5",
    "1.2.840.10008.1.2.4.80",
    "1.2.840.10008.1.2.4.90",
)

# The settings an association is served on, besides its AE title's entry.
_TERMS = (
    "transfer_syntaxes",
    "repo_type",
    "min_free_mb",
    "tls_certfile",
    "tls_keyfile",
    "tls_cafile",
    "tls_require_client_cert",
)

logger = get_logger(__name__)


@dataclass(frozen=True)
class Route:
    """What an association is served with, as it was when it was accepted."""

    ae_title: str
    profile: str
    entry: AeTitle
    settings: ScpSettings

    @property
    def archive(self) -> LazyArchive:
        """The archive of the profile, made by the first store."""
        requested = self.entry.repo_type or self.settings.repo_type
        return archive_of(self.profile, requested)

    @property
    def transfer_syntaxes(self) -> list[str]:
        """The syntaxes instances are taken in."""
        return resolve_transfer_syntaxes(
            self.entry.transfer_syntaxes or self.settings.transfer_syntaxes
        )

    @property
    def min_free_bytes(self) -> int:
        """The disk space a store must leave."""
        return self.settings.min_free_mb * 1024 * 1024

    def differs_from(self, settings: ScpSettings) -> bool:
        """Whether a new association would now be served differently."""
        entry = settings.ae_titles.get(self.ae_title)
        if entry is None or entry != self.entry:
            return True
        return any(getattr(settings, name) != getattr(self.settings, name) for name in _TERMS)


@dataclass(frozen=True)
class Rejection:
    """Why an association is refused: the code the caller gets, and the reason for the log."""

    diagnostic: int
    reason: str


@dataclass
class Session:
    """One accepted association and what has happened on it."""

    route: Route
    calling: str
    address: str
    #: Which start of the listener accepted it.
    generation: int
    stored: int = 0
    refused: int = 0
    open: bool = False


class ScpEvents:
    """What a listener tells its owner. These do nothing."""

    def accepted(self, ae_title: str) -> None:
        """An association was accepted."""

    def stored(self, ae_title: str) -> None:
        """An instance was stored."""


def route_for(settings: ScpSettings, called: str, calling: str, address: str) -> Route | Rejection:
    """What to serve a caller with, or why not to."""
    entry = settings.ae_titles.get(called)
    if entry is None:
        return Rejection(CALLED_AE_UNKNOWN, "there is no such AE title")
    if not entry.admits(calling, address):
        nobody = "" if entry.allowed_callers else " (no caller is)"
        return Rejection(CALLING_AE_UNKNOWN, f"that caller is not allowed{nobody}")
    try:
        profile = profiles.resolve(entry.profile)
    except CoreError:
        return Rejection(NO_REASON, f"its profile {entry.profile} is gone")
    return Route(called, profile, entry, settings)


def _supported_contexts(syntaxes: list[str]) -> list[Any]:
    """What a caller may ask for: echo, the queries, and storage in the syntaxes given.

    A deflated syntax is never among them: the library inflates what comes in one without a limit,
    so a few hundred kilobytes can take gigabytes of memory.
    """
    from pynetdicom import DEFAULT_TRANSFER_SYNTAXES, AllStoragePresentationContexts
    from pynetdicom.presentation import build_context
    from pynetdicom.sop_class import Verification

    ranked = {uid: rank for rank, uid in enumerate(_PREFERRED)}

    def offered(uids: list[str]) -> list[str]:
        # The library picks the first of these that the caller offers.
        return sorted(without_deflated(uids), key=lambda uid: ranked.get(uid, len(ranked)))

    ordered, plain = offered(syntaxes), offered(DEFAULT_TRANSFER_SYNTAXES)
    queries = [uid for operations in QUERY_SOP_CLASSES.values() for uid in operations.values()]
    contexts = [build_context(uid, plain) for uid in (Verification, *queries)]
    # With no syntax left to take them in, instances are not taken at all.
    for storage in AllStoragePresentationContexts if ordered else ():
        context = build_context(storage.abstract_syntax, ordered)
        # For C-GET the caller is the one that stores.
        context.scu_role = context.scp_role = True
        contexts.append(context)
    return contexts


def _entity() -> Any:
    """An application entity that can also call under the AE title that was called."""
    from pynetdicom import AE

    class Entity(AE):
        def associate(self, *args: Any, calling_ae_title: str | None = None, **kwargs: Any) -> Any:
            """Associate, under another AE title if one is given."""
            if calling_ae_title is None:
                return super().associate(*args, **kwargs)
            caller = copy.copy(self)
            caller.ae_title = calling_ae_title
            return AE.associate(caller, *args, **kwargs)

    return Entity(ae_title="IAMSUPERCB")


class _Waiting:
    """The connections that no association was made of, oldest first: those yet to ask for one,
    and those refused one."""

    def __init__(self) -> None:
        self.from_one, self.in_all = MAX_WAITING_PER_ADDRESS, MAX_WAITING
        self._lock = threading.Lock()
        self._open: dict[socket.socket, str] = {}
        self._said = -math.inf

    def __contains__(self, connection: object) -> bool:
        with self._lock:
            return connection in self._open

    def add(self, connection: socket.socket, address: str) -> None:
        """Note a new one, making room for it."""
        with self._lock:
            for ended in [each for each in self._open if each.fileno() == -1]:
                del self._open[ended]
            same = [each for each, found in self._open.items() if found == address]
            if len(same) >= self.from_one:
                self._close(same[0])
            elif len(self._open) >= self.in_all:
                self._close(next(iter(self._open)))
            self._open[connection] = address

    def taken(self, connection: socket.socket) -> None:
        """Forget one that an association is being made of."""
        with self._lock:
            self._open.pop(connection, None)

    def end_all(self) -> None:
        """End every one, as the listener stops: none has been let in."""
        with self._lock:
            while self._open:
                self._end(self._open.popitem()[0])

    @staticmethod
    def _end(connection: socket.socket) -> None:
        """Shut one down, for the thread that has it to close."""
        # Not a TLS socket's own `shutdown`, which pulls the session from under that thread.
        with contextlib.suppress(OSError):
            socket.socket.shutdown(connection, socket.SHUT_RDWR)

    def _close(self, connection: socket.socket) -> None:
        """End one to make room. Said once a minute at most."""
        address = self._open.pop(connection)
        self._end(connection)
        if time.monotonic() - self._said >= 60:
            self._said = time.monotonic()
            logger.warning(
                "connections that ask for nothing are being closed to make room, as from %s",
                address,
            )


def _says_something(connection: socket.socket) -> bool:
    """Whether a caller sends anything before it hangs up. A check of the port does not."""
    try:
        # Looked at below TLS, whose socket can't look without taking.
        return bool(socket.socket.recv(connection, 1, socket.MSG_PEEK))
    except ConnectionError:
        return False


def _server_class(timeout: float, waiting: _Waiting) -> type:
    """A server that shakes hands on each connection's own thread. The library does it while
    accepting, so one silent connection would keep every other caller out."""
    from pynetdicom.transport import ThreadedAssociationServer

    class Server(ThreadedAssociationServer):
        daemon_threads = True
        block_on_close = False
        # The standard library's 5 drops callers who arrive while a few are being accepted.
        request_queue_size = 128

        def get_request(self) -> tuple[Any, Any]:
            client, address = self.socket.accept()
            # It has none of its own, and the library's timers don't reach a read or a write
            # that waits: a caller that stopped halfway through a message was held for ever.
            client.settimeout(timeout)
            if self.ssl_context:
                client = self.ssl_context.wrap_socket(
                    client, server_side=True, do_handshake_on_connect=False
                )
            return client, address

        def verify_request(self, request: Any, client_address: Any) -> bool:
            waiting.add(request, client_address[0])
            return True

        def process_request_thread(self, request: Any, client_address: Any) -> None:
            if isinstance(request, ssl.SSLSocket):
                try:
                    if not _says_something(request):  # so no handshake was tried
                        self.shutdown_request(request)
                        return
                    request.do_handshake()
                except (OSError, ValueError):
                    if request in waiting:  # and so not closed here, to make room
                        logger.warning("TLS handshake with %s failed", client_address[0])
                    self.shutdown_request(request)
                    return
            super().process_request_thread(request, client_address)

        def shutdown(self) -> None:
            # The library's also takes the server off a list this one was never put on.
            socketserver.TCPServer.shutdown(self)
            self.server_close()

        def handle_error(self, request: Any, client_address: Any) -> None:
            if request in waiting:
                logger.warning("a connection from %s failed", client_address[0])

    return Server


def _reject(association: Any, diagnostic: int, result: int = 0x01, source: int = 0x01) -> None:
    """Refuse an association that was asked for."""
    # Set first: the library sets it only once the refusal is sent, and goes on to accept
    # an association that has not been marked.
    association.is_rejected = True
    association.acse.send_reject(result, source, diagnostic)
    association.kill()


def _hang_up(association: Any) -> None:
    """Shut a connection's socket, which ends a read or a write that waits on it."""
    with contextlib.suppress(OSError, AttributeError):  # or it has just hung up
        association.dul.socket.socket.shutdown(socket.SHUT_RDWR)


class ScpListener:
    """One port serving every AE title of the settings. `settings` may be replaced while it
    runs: each new association is served by what they then are."""

    def __init__(self, settings: ScpSettings, events: ScpEvents | None = None) -> None:
        quiet()
        self.settings = settings
        self.events = events or ScpEvents()
        self.generation = 0
        self._ae = _entity()
        # The library counts every connection, asked or not, so the limit is kept here.
        self._ae.maximum_associations = sys.maxsize
        self._admitting = threading.Lock()
        self._waiting = _Waiting()
        self._server: Any = None
        self._thread: threading.Thread | None = None

    @property
    def listening(self) -> bool:
        """Whether the port is open."""
        return self._server is not None

    def apply(self, settings: ScpSettings) -> None:
        """Take new settings, for the associations from now on. The port stays as it is."""
        self.settings = settings
        self._ae.maximum_pdu_size = settings.max_pdu_length
        # Room too for a caller that opens at once as many as it may use.
        self._waiting.from_one = max(MAX_WAITING_PER_ADDRESS, settings.maximum_associations)
        self._waiting.in_all = max(MAX_WAITING, settings.maximum_associations)

    def start(self) -> None:
        """Bind the port and serve on a thread of its own."""
        from pynetdicom import evt
        from pynetdicom.presentation import build_context
        from pynetdicom.sop_class import Verification

        settings = self.settings
        context = None
        if settings.tls_certfile:
            context = build_server_context(
                settings.tls_certfile,
                settings.tls_keyfile,
                settings.tls_cafile,
                settings.tls_require_client_cert,
            )
        self.apply(settings)
        for name in ("acse_timeout", "dimse_timeout", "network_timeout", "connection_timeout"):
            setattr(self._ae, name, settings.timeout)
        handlers = [
            (evt.EVT_REQUESTED, self._on_requested),
            (evt.EVT_ACCEPTED, self._on_accepted),
            (evt.EVT_CONN_CLOSE, self._on_hung_up),
            (evt.EVT_RELEASED, self._on_closed),
            (evt.EVT_ABORTED, self._on_closed),
            (evt.EVT_C_ECHO, handle_echo),
            (evt.EVT_C_STORE, make_handle_store(self.events.stored)),
            (evt.EVT_C_FIND, handle_find),
            (evt.EVT_C_GET, handle_get),
            (evt.EVT_C_MOVE, handle_move),
        ]
        try:
            server = self._ae.make_server(
                (settings.host, settings.port),
                # Only an echo, should an association ever get past the routing.
                contexts=[build_context(Verification)],
                ssl_context=context,
                evt_handlers=handlers,
                server_class=_server_class(settings.timeout, self._waiting),
            )
        except (OSError, OverflowError, UnicodeError) as error:
            reason = getattr(error, "strerror", None) or "that is not a usable address"
            raise DicomServerError(
                f"can't listen on {settings.host}:{settings.port}: {reason}"
            ) from None
        self.generation += 1
        self._server = server
        self._thread = threading.Thread(target=server.serve_forever, name="dicom-scp", daemon=True)
        self._thread.start()
        warn_if_exposed(settings.host, context is not None, "the DICOM SCP")

    def close(self) -> None:
        """Stop accepting. Open associations carry on."""
        if self._server is not None:
            self._server.shutdown()
            self._server = None
            if self._thread is not None:
                self._thread.join()

    def stop(self) -> None:
        """Stop accepting and end every open association, and every connection that has none."""
        self.close()
        # Also one still shaking hands, which could go on to ask and store.
        self._waiting.end_all()
        found = self._associations()

        def cut_off() -> None:
            for association in found:
                _hang_up(association)

        # One halfway through a message can't be told to go until that times out.
        cut = threading.Timer(ABORT_GRACE, cut_off)
        cut.start()
        try:
            for association in found:
                # The library can't abort a connection that has asked for nothing yet.
                if association.is_established:
                    association.abort()
                    continue
                _hang_up(association)
                # Its thread would otherwise wait out the timeout for a request that can't come.
                association.dul.to_user_queue.put(None)
        finally:
            cut.cancel()

    def _associations(self) -> list[Any]:
        """The connections that callers have open."""
        return [found for found in self._ae.active_associations if found.is_acceptor]

    def sessions(self) -> list[Session]:
        """What is open and was accepted."""
        found = (getattr(association, "scp_session", None) for association in self._associations())
        return [session for session in found if session is not None and session.open]

    def _on_requested(self, event: "Event") -> None:
        """Decide whether to take an association, and with what."""
        association = event.assoc
        try:
            request = association.requestor.primitive
            calling, called = request.calling_ae_title, request.called_ae_title
            address = association.requestor.address
            found = route_for(self.settings, called, calling, address)
            if isinstance(found, Rejection):
                logger.warning(
                    "Association refused: %r -> %r from %s: %s",
                    calling,
                    called,
                    address,
                    found.reason,
                )
                _reject(association, found.diagnostic)
                return
            association.acceptor.supported_contexts = _supported_contexts(found.transfer_syntaxes)
            # One at a time, so that callers arriving together can't all find room.
            with self._admitting:
                others = sum(
                    hasattr(each, "scp_session") and each is not association
                    for each in self._associations()
                )
                room = others < self.settings.maximum_associations
                if room:
                    association.scp_session = Session(found, calling, address, self.generation)
            # Refused with the lock let go: the refusal can be kept waiting by the caller, and
            # every later one would wait for the lock.
            if not room:
                logger.warning(
                    "Association refused: %r -> %r from %s: too many are open",
                    calling,
                    called,
                    address,
                )
                _reject(association, LOCAL_LIMIT_EXCEEDED, result=0x02, source=0x03)
                return
            self._waiting.taken(association.dul.socket.socket)
        except Exception as error:  # noqa: BLE001 - whatever fails here must refuse
            logger.error("Association refused: it could not be checked (%s)", type(error).__name__)
            _reject(association, NO_REASON)

    def _on_accepted(self, event: "Event") -> None:
        """Note an association that was taken."""
        session = getattr(event.assoc, "scp_session", None)
        if session is None:
            return
        session.open = True
        accepted = len(event.assoc.accepted_contexts)
        logger.info(
            "Association accepted: %r -> %r from %s (profile %s; presentation contexts: "
            "%d accepted, %d refused)",
            session.calling,
            session.route.ae_title,
            session.address,
            session.route.profile,
            accepted,
            len(event.assoc.rejected_contexts),
        )
        if not accepted:
            logger.warning(
                "the association from %r has no presentation context, so nothing can be sent on it",
                session.calling,
            )
        self.events.accepted(session.route.ae_title)

    def _on_hung_up(self, event: "Event") -> None:
        """End a wait for a request that can't come now, which the library would sit out."""
        association = event.assoc
        # Its states while it awaits a request, and after it could not take what came.
        if association.requestor.primitive is None and (
            association.dul.state_machine.current_state in ("Sta2", "Sta13")
        ):
            association.dul.to_user_queue.put(None)

    def _on_closed(self, event: "Event") -> None:
        """Sum up an association that has ended."""
        session = getattr(event.assoc, "scp_session", None)
        if session is None or not session.open:
            return
        session.open = False
        logger.info(
            "Association %r -> %r from %s %s: stored %d instance(s), refused %d",
            session.calling,
            session.route.ae_title,
            session.address,
            "released" if event.event.name == "EVT_RELEASED" else "aborted",
            session.stored,
            session.refused,
        )


def start_scp(settings: ScpSettings, events: ScpEvents | None = None) -> ScpListener:
    """A listener that is serving."""
    listener = ScpListener(settings, events)
    listener.start()
    return listener
