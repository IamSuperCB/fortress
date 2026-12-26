"""C-STORE: sending files to another system, over one association."""

from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path

from iamsupercb.dicom import status
from iamsupercb.dicom.contexts import accepted_syntaxes, store_contexts
from iamsupercb.dicom.errors import DicomError
from iamsupercb.dicom.repo import files
from iamsupercb.dicom.scp.retrieval import convert_for_peer
from iamsupercb.dicom.scu.association import Remote, open_association
from iamsupercb.dicom.scu.settings import ScuSettings
from iamsupercb.dicom.transfer_syntaxes import resolve_transfer_syntaxes

_DROPPED = "the association was dropped, so the rest were not sent"


@dataclass
class Stored:
    """What a store did."""

    sent: int = 0
    total: int = 0
    #: Each file that was not sent, and why.
    failures: list[tuple[Path, str]] = field(default_factory=list)
    #: Why the files after some point weren't tried.
    error: str | None = None

    @property
    def failed(self) -> int:
        """How many files did not arrive."""
        return self.total - self.sent

    def __str__(self) -> str:
        return f"sent={self.sent} failed={self.failed} total={self.total}"


def _described(path: Path) -> tuple[str, str]:
    """The SOP class and transfer syntax of a file."""
    header = files.read(path, headers_only=True)
    meta = getattr(header, "file_meta", None) or {}
    sop_class, syntax = header.get("SOPClassUID"), meta.get("TransferSyntaxUID")
    if not files.is_uid(sop_class) or not files.is_uid(syntax):
        raise DicomError("it has no usable SOP Class UID or transfer syntax")
    return str(sop_class), str(syntax)


def c_store(
    settings: ScuSettings,
    remote: Remote,
    paths: Iterable[Path],
    calling: str | None = None,
) -> Stored:
    """Send files. One that can't be read or sent never stops the others."""
    wanted = list(paths)
    done = Stored(total=len(wanted))
    ready: list[tuple[Path, tuple[str, str]]] = []
    for path in wanted:
        try:
            ready.append((path, _described(path)))
        except Exception:  # noqa: BLE001 - a file and its elements fail in many ways
            done.failures.append((path, "it can't be read as a DICOM instance"))
    if not ready:
        return done
    allowed = resolve_transfer_syntaxes(settings.transfer_syntaxes)
    contexts = store_contexts([described for _, described in ready], allowed)
    if not contexts:
        done.failures += [(path, "its transfer syntax is not allowed") for path, _ in ready]
        return done
    with open_association(settings, remote, contexts, calling) as association:
        accepted = accepted_syntaxes(association)
        for path, _ in ready:
            if not association.is_established:
                done.error = _DROPPED
                break
            try:
                dataset = files.read(path)
                convert_for_peer(dataset, accepted)
                code = status.status_code(association.send_c_store(dataset))
            except DicomError as error:
                done.failures.append((path, str(error)))
                continue
            except Exception as error:  # noqa: BLE001 - a file fails in many ways
                done.failures.append((path, f"it could not be sent ({type(error).__name__})"))
                continue
            if code is None:  # a timeout or an abort, which ends the association
                done.failures.append((path, "the remote did not answer"))
                done.error = _DROPPED
                break
            # A warning status, 0xBxxx, means it was stored.
            if code == status.SUCCESS or code & 0xF000 == 0xB000:
                done.sent += 1
            else:
                reason = f"the remote did not keep it: status 0x{code:04X}"
                done.failures.append((path, reason))
    return done
