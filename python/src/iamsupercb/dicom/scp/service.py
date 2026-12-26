"""The listener as a server holds it: following the settings document and reporting on itself."""

import os
import threading
from collections import Counter
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum

from iamsupercb import profiles
from iamsupercb.dicom.scp.server import ScpEvents, ScpListener
from iamsupercb.dicom.scp.settings import AeTitle, ScpSettings, ensure_document, load_scp_settings
from iamsupercb.errors import CoreError
from iamsupercb.log import get_logger

#: How often whoever runs a listener looks at its document.
REFRESH_SECONDS = 3.0

logger = get_logger(__name__)


class ScpState(StrEnum):
    """What the listener is doing."""

    DISABLED = "disabled"
    RUNNING = "running"
    FAILED = "failed"
    NO_AE_TITLES = "no_ae_titles"


@dataclass
class ScpAeTitleStatus:
    """One AE title of a running or stopped listener."""

    ae_title: str
    profile: str
    #: Why it serves nobody, if it doesn't.
    problem: str | None = None
    received: int = 0
    last_activity: datetime | None = None


@dataclass
class ScpStatus:
    """The listener at one moment. It names no path."""

    state: ScpState
    enabled: bool = False
    detail: str | None = None
    host: str | None = None
    port: int | None = None
    tls: bool = False
    started_at: datetime | None = None
    active_associations: int = 0
    #: Open on terms that new associations would not get.
    outdated_associations: int = 0
    ae_titles: list[ScpAeTitleStatus] = field(default_factory=list)


def _problem(entry: AeTitle) -> str | None:
    """Why an AE title serves nobody."""
    try:
        profiles.resolve(entry.profile)
    except CoreError:
        return f"its profile {entry.profile} is gone"
    if not entry.allow_any_caller and not entry.allowed_callers:
        return "no caller is allowed, so it refuses everyone"
    return None


def _needs_restart(settings: ScpSettings) -> tuple[object, ...]:
    """What only a new listening socket can change."""
    files = []
    for name in (settings.tls_certfile, settings.tls_keyfile, settings.tls_cafile):
        try:
            found = os.stat(name) if name else None
        except OSError:
            found = None
        # A renewed certificate is a new file, or a new time on the old one.
        files.append((name, found and (found.st_mtime_ns, found.st_size, found.st_ino)))
    return (
        settings.host,
        settings.port,
        settings.timeout,
        settings.tls_require_client_cert,
        *files,
    )


def restarts_listener(before: ScpSettings, after: ScpSettings) -> bool:
    """Whether a change makes a running listener open its port again."""
    return _needs_restart(before) != _needs_restart(after)


class ScpService(ScpEvents):
    """Start, follow, stop and describe the listener. `refresh` may be called at any time, and
    does nothing until `start`."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        # Separate, as association threads report while `stop` waits for them.
        self._counts = threading.Lock()
        self._received: Counter[str] = Counter()
        self._activity: dict[str, datetime] = {}
        self._listener: ScpListener | None = None
        self._settings: ScpSettings | None = None
        self._applied: tuple[object, ...] | None = None
        self._started_at: datetime | None = None
        self._state = ScpState.DISABLED
        self._detail: str | None = None
        self._said: tuple[ScpState, str | None] | None = None
        self._stopped = True
        self._fault: str | None = None

    def accepted(self, ae_title: str) -> None:
        """Note that an AE title was used."""
        with self._counts:
            self._activity[ae_title] = datetime.now(UTC)

    def stored(self, ae_title: str) -> None:
        """Count what an AE title received."""
        with self._counts:
            self._received[ae_title] += 1
            self._activity[ae_title] = datetime.now(UTC)

    def start(self) -> None:
        """Do what the document says."""
        with self._lock:
            self._stopped = False
            try:
                ensure_document()
            except (CoreError, OSError):
                pass  # `refresh` reports what stops it serving
            self.tend(force=True)

    def tend(self, force: bool = False) -> None:
        """`refresh` for a timer: what it raises is logged, once for each kind, and goes no
        further."""
        try:
            self.refresh(force)
        except Exception as error:  # noqa: BLE001 - whoever keeps time must not be stopped by this
            kind = type(error).__name__
            if kind != self._fault:
                self._fault = kind
                logger.error("The DICOM SCP could not be brought up to date (%s)", kind)
        else:
            self._fault = None

    def refresh(self, force: bool = False) -> None:
        """Apply the document if it changed. With `force`, try again what failed."""
        with self._lock:
            if self._stopped:
                return
            try:
                settings = load_scp_settings()
            except CoreError as error:
                # What was meant can't be told, and it may have been to let fewer in.
                self._settings = self._applied = None
                self._halt()
                self._report(ScpState.FAILED, str(error))
                return
            applied = _needs_restart(settings)
            unchanged = settings == self._settings and applied == self._applied
            if unchanged and not force:
                return
            restart = applied != self._applied
            self._settings, self._applied = settings, applied
            self._apply(settings, restart)

    def _apply(self, settings: ScpSettings, restart: bool) -> None:
        """Bring the listener into line with the settings."""
        if not settings.enabled:
            self._halt()
            self._report(ScpState.DISABLED)
            return
        if not settings.ae_titles:
            self._halt()
            self._report(ScpState.NO_AE_TITLES)
            return
        listener = self._listener
        if listener is not None and listener.listening and not restart:
            listener.apply(settings)
            self._announce(settings)
            return
        if listener is None:
            listener = self._listener = ScpListener(settings, self)
        # Associations that are open are left to finish.
        listener.close()
        listener.apply(settings)
        self._started_at = None
        try:
            listener.start()
        except CoreError as error:
            self._report(ScpState.FAILED, str(error))
            return
        self._started_at = datetime.now(UTC)
        self._announce(settings)

    def _announce(self, settings: ScpSettings) -> None:
        """Say what is being served."""
        self._state, self._detail, self._said = ScpState.RUNNING, None, None
        titles = ", ".join(
            f"{title} -> {entry.profile}" for title, entry in settings.ae_titles.items()
        )
        tls = " (TLS)" if settings.tls_certfile else ""
        logger.info(
            "DICOM SCP listening on %s:%d%s for %s", settings.host, settings.port, tls, titles
        )

    def _report(self, state: ScpState, detail: str | None = None) -> None:
        """Record a state in which nothing listens, and log it when it is new."""
        self._state, self._detail, self._started_at = state, detail, None
        if self._said == (state, detail):
            return
        self._said = (state, detail)
        if state == ScpState.FAILED:
            logger.error("The DICOM SCP did not start: %s", detail)
        elif state == ScpState.NO_AE_TITLES:
            logger.warning("DICOM SCP is on but has no AE title, so it does not listen")
        else:
            logger.info("DICOM SCP is off (`enabled` is false in the core document dicom_scp)")

    def _halt(self) -> None:
        """Stop listening and end what is open."""
        if self._listener is not None:
            self._listener.stop()
        self._started_at = None

    def stop(self) -> None:
        """Stop for good, ending every open association."""
        with self._lock:
            self._stopped = True
            self._halt()
            self._state, self._detail = ScpState.DISABLED, None

    def status(self) -> ScpStatus:
        """What the listener is doing and has done."""
        with self._lock:
            settings = self._settings
            found = ScpStatus(self._state, detail=self._detail, started_at=self._started_at)
            if settings is None:
                return found
            found.enabled = settings.enabled
            found.host, found.port = settings.host, settings.port
            found.tls = bool(settings.tls_certfile)
            if self._listener is not None:
                sessions = self._listener.sessions()
                found.active_associations = len(sessions)
                found.outdated_associations = sum(
                    session.generation != self._listener.generation
                    or session.route.differs_from(settings)
                    for session in sessions
                )
            with self._counts:
                found.ae_titles = [
                    ScpAeTitleStatus(
                        title,
                        entry.profile,
                        _problem(entry),
                        self._received[title],
                        self._activity.get(title),
                    )
                    for title, entry in settings.ae_titles.items()
                ]
            return found
