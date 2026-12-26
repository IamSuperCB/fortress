"""DIMSE status codes, as the standard names them."""

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pydicom.dataset import Dataset

SUCCESS = 0x0000
PENDING = 0xFF00
PENDING_WARNING = 0xFF01
CANCEL = 0xFE00
SUB_OPERATIONS_WARNING = 0xB000
UNABLE_TO_PROCESS = 0xC000
IDENTIFIER_MISMATCH = 0xA900
OUT_OF_RESOURCES = 0xA700
DESTINATION_UNKNOWN = 0xA801
#: This package's own status for a C-STORE it could not persist.
STORE_REJECTED = 0xC210


def status_code(status: "Dataset | None") -> int | None:
    """The `Status` of a response, or None after a timeout or an abort."""
    # `pynetdicom` answers those with an empty dataset, not with None.
    return None if status is None else status.get("Status")
