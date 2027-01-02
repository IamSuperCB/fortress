"""Opening an association to another system, and reading what comes back."""

import contextlib
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from iamsupercb.dicom import status
from iamsupercb.dicom.errors import DicomError, InvalidQueryError, InvalidValueError
from iamsupercb.dicom.netlog import quiet
from iamsupercb.dicom.remote import validate_ae_title
from iamsupercb.dicom.repo import matching
from iamsupercb.dicom.scu.settings import ScuSettings
from iamsupercb.dicom.tls import build_client_context

if TYPE_CHECKING:
    from pydicom.dataset import Dataset
    from pynetdicom.association import Association


@dataclass(frozen=True)
class Remote:
    """The system being asked."""

    host: str
    port: int
    ae_title: str

    def __str__(self) -> str:
        return f"{self.ae_title} at {self.host}:{self.port}"


@dataclass
class Outcome:
    """How a C-GET or C-MOVE ended."""

    status: int | None = None
    completed: int = 0
    failed: int = 0
    warning: int = 0

    def __str__(self) -> str:
        return f"completed={self.completed} failed={self.failed} warning={self.warning}"


def resolve_remote(
    settings: ScuSettings,
    host: str | None = None,
    port: int | None = None,
    ae_title: str | None = None,
) -> Remote:
    """The system to ask: what was given, and the settings' defaults for the rest."""
    host = settings.default_remote_host if host is None else host.strip()
    port = settings.default_remote_port if port is None else port
    title = settings.default_remote_ae if ae_title is None else validate_ae_title(ae_title)
    if not host or not 1 <= port <= 65535:
        raise InvalidValueError("a remote needs a host and a port from 1 to 65535")
    return Remote(host, port, title)


def declare_characters(identifier: "Dataset") -> None:
    """Name the character set of a query that holds more than ASCII, so that it arrives as typed
    and not with a `?` for each letter, which would be matched as any one."""
    if "SpecificCharacterSet" in identifier:
        return
    text = "".join(
        value
        for element in identifier.iterall()
        if element.VR != "SQ"
        for value in matching.values(element.value)
    )
    if text.isascii():
        return
    try:
        text.encode()
    except UnicodeEncodeError:  # such as an argument whose bytes are not UTF-8
        raise InvalidQueryError("a filter holds what is not text") from None
    # Latin-1 where it will do, which more systems know than UTF-8.
    latin = all(ord(letter) < 256 for letter in text)
    identifier.SpecificCharacterSet = "ISO_IR 100" if latin else "ISO_IR 192"


def _explain(association: "Association", remote: Remote) -> DicomError:
    """Why there is no association."""
    if association.is_rejected:
        reason = association.acceptor.primitive.reason_str
        return DicomError(f"{remote} refused the association: {reason}")
    if association.rejected_contexts:
        return DicomError(f"{remote} accepts none of what was asked of it")
    return DicomError(
        f"no association with {remote}: nothing answered there, or the TLS or DICOM "
        "handshake failed"
    )


def _deflated_unasked(association: "Association") -> bool:
    """Whether a context was accepted in a deflated syntax that was not offered for it. The
    network library takes whatever the other side names, offered or not."""
    offered = {
        context.context_id: context.transfer_syntax
        for context in association.requestor.requested_contexts
    }
    return any(
        uid.is_transfer_syntax and uid.is_deflated and uid not in offered[context.context_id]
        for context in association.accepted_contexts
        for uid in context.transfer_syntax
    )


@contextlib.contextmanager
def open_association(
    settings: ScuSettings,
    remote: Remote,
    contexts: list[Any],
    calling: str | None = None,
    **options: Any,
) -> Iterator["Association"]:
    """An association with a remote, released when the block ends."""
    from pynetdicom import AE, evt
    from pynetdicom.association import Association

    unasked = []

    def check_the_answer(event: Any) -> None:
        if _deflated_unasked(event.assoc):
            unasked.append(True)
            # The class's own: in a handler the instance's does not wait, and what the other side
            # sends would be served meanwhile.
            Association.abort(event.assoc)

    # Run before the association starts to serve what comes on it.
    handlers = [*options.pop("evt_handlers", []), (evt.EVT_ESTABLISHED, check_the_answer)]
    quiet()
    entity = AE(ae_title=validate_ae_title(calling or settings.ae_title))
    for name in ("acse_timeout", "dimse_timeout", "network_timeout", "connection_timeout"):
        setattr(entity, name, settings.timeout)
    if settings.tls:
        context = build_client_context(
            settings.tls_cafile, settings.tls_certfile, settings.tls_keyfile, settings.tls_verify
        )
        options["tls_args"] = (context, settings.tls_server_hostname or remote.host)
    try:
        association = entity.associate(
            remote.host,
            remote.port,
            contexts,
            ae_title=remote.ae_title,
            max_pdu=settings.max_pdu_length,
            evt_handlers=handlers,
            **options,
        )
    except (OSError, ValueError, RuntimeError):  # a host that can't be a host, and the like
        raise DicomError(f"no association with {remote}: that address can't be used") from None
    if unasked:
        raise DicomError(
            f"{remote} accepted a deflated syntax that was not offered, so nothing was asked of it"
        )
    if not association.is_established:
        raise _explain(association, remote)
    try:
        yield association
    finally:
        if association.is_established:
            association.release()


def operation_succeeded(code: int | None) -> bool:
    """Whether a final status says all went well."""
    return code == status.SUCCESS


def tally_suboperations(responses: Iterable[tuple["Dataset", Any]]) -> Outcome:
    """The final status and counts of the responses to a C-GET or C-MOVE."""
    outcome = Outcome()
    for response, _ in responses:
        outcome.status = status.status_code(response)
        for name, keyword in (
            ("completed", "NumberOfCompletedSuboperations"),
            ("failed", "NumberOfFailedSuboperations"),
            ("warning", "NumberOfWarningSuboperations"),
        ):
            if response is not None and keyword in response:
                setattr(outcome, name, response.get(keyword))
    return outcome
