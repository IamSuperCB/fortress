"""Calling a listener on this machine, for the tests. Only synthetic data is sent."""

import socket
import time
from pathlib import Path
from typing import Any

from pydicom.dataset import Dataset
from pynetdicom import AE, StoragePresentationContexts, build_role, evt
from pynetdicom.presentation import build_context
from pynetdicom.sop_class import Verification

from dicom.datasets import SECONDARY_CAPTURE
from iamsupercb.dicom.sop_classes import resolve_query_uid


def free_port() -> int:
    """A port nothing is listening on."""
    with socket.socket() as found:
        found.bind(("127.0.0.1", 0))
        return found.getsockname()[1]


def associate(
    port: int,
    contexts: list[Any] | None = None,
    *,
    called: str = "TESTAPP",
    calling: str = "CT1",
    **options: Any,
) -> Any:
    """An association with a listener on the loopback, which may have been refused."""
    entity = AE(ae_title=calling)
    entity.acse_timeout = entity.dimse_timeout = entity.network_timeout = 5
    entity.connection_timeout = 5
    wanted = contexts or [build_context(Verification)]
    return entity.associate("127.0.0.1", port, wanted, ae_title=called, **options)


def refusal(association: Any) -> str:
    """The reason an association was refused."""
    assert association.is_rejected, "the association was not refused"
    return association.acceptor.primitive.reason_str


def storing(port: int, *datasets: Dataset, syntaxes: list[str] | None = None) -> list[int]:
    """Send instances, and return the status of each."""
    syntaxes = syntaxes or [datasets[0].file_meta.TransferSyntaxUID]
    association = associate(port, [build_context(SECONDARY_CAPTURE, syntaxes)])
    assert association.is_established
    codes = [association.send_c_store(dataset).Status for dataset in datasets]
    association.release()
    return codes


def finding(
    port: int, query: Dataset, model: str = "study", **options: Any
) -> tuple[list[int], list[Dataset]]:
    """The statuses and matches of a C-FIND."""
    sop_class = resolve_query_uid(model, "find")
    association = associate(port, [build_context(sop_class)], **options)
    assert association.is_established
    codes, matches = [], []
    for status, match in association.send_c_find(query, sop_class):
        codes.append(status.Status)
        if match is not None:
            matches.append(match)
    association.release()
    return codes, matches


def getting(
    port: int, query: Dataset, syntaxes: list[str] | None = None, storage: bool = True
) -> tuple[Any, list[Dataset]]:
    """The final response of a C-GET, and what arrived."""
    arrived: list[Dataset] = []

    def keep(event: Any) -> int:
        dataset = event.dataset
        dataset.file_meta = event.file_meta
        arrived.append(dataset)
        return 0

    sop_class = resolve_query_uid("study", "get")
    contexts, roles = [build_context(sop_class)], []
    for offered in StoragePresentationContexts:
        if storage or offered.abstract_syntax != SECONDARY_CAPTURE:
            contexts.append(build_context(offered.abstract_syntax, syntaxes))
            roles.append(build_role(offered.abstract_syntax, scp_role=True))
    association = associate(port, contexts, ext_neg=roles, evt_handlers=[(evt.EVT_C_STORE, keep)])
    assert association.is_established
    responses = [status for status, _ in association.send_c_get(query, sop_class)]
    association.release()
    return responses[-1], arrived


def moving(port: int, query: Dataset, destination: str) -> Any:
    """The final response of a C-MOVE."""
    sop_class = resolve_query_uid("study", "move")
    association = associate(port, [build_context(sop_class)])
    assert association.is_established
    responses = [status for status, _ in association.send_c_move(query, destination, sop_class)]
    association.release()
    return responses[-1]


class Receiver:
    """A destination that keeps what it is sent, and notes who sent it."""

    def __init__(self, syntaxes: list[str] | None = None, ssl_context: Any = None) -> None:
        self.port = free_port()
        self.arrived: list[Dataset] = []
        self.callers: list[str] = []
        entity = self.entity = AE(ae_title="DEST")
        entity.acse_timeout = 1
        entity.add_supported_context(SECONDARY_CAPTURE, syntaxes)
        self.closed = False
        self.server = entity.start_server(
            ("127.0.0.1", self.port),
            block=False,
            ssl_context=ssl_context,
            evt_handlers=[(evt.EVT_C_STORE, self._keep)],
        )

    def _keep(self, event: Any) -> int:
        dataset = event.dataset
        dataset.file_meta = event.file_meta
        self.arrived.append(dataset)
        self.callers.append(event.assoc.requestor.ae_title)
        return 0

    def listed(self, **more: Any) -> dict[str, Any]:
        """This destination as an AE title lists it."""
        return {"ae_title": "DEST", "host": "127.0.0.1", "port": self.port, **more}

    def close(self) -> None:
        if not self.closed:
            self.closed = True
            self.server.shutdown()
            # Let a connection that asked for nothing time out, and leave no thread behind.
            deadline = time.monotonic() + 3
            while self.entity.active_associations and time.monotonic() < deadline:
                time.sleep(0.05)


def damaged(data: bytes, tag: bytes, vr: bytes) -> bytes:
    """A file or data set with one element given an unknown VR, so that it can't be decoded."""
    assert data.count(tag + vr) == 1
    return data.replace(tag + vr, tag + b"ZZ")


def written(folder: Path, name: str, data: bytes) -> Path:
    """A file in a folder."""
    path = folder / name
    path.write_bytes(data)
    return path
