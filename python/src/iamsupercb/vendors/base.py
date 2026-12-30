"""What every vendor has in common: where its system is, and whether it answers."""

from dataclasses import dataclass
from typing import ClassVar

from iamsupercb.dicom.connection import ConnectionSettings, check_connection


class VendorSettings(ConnectionSettings):
    """A profile's connection to one vendor's system, in its document `vendor_<name>`.

    A subclass names the vendor and its defaults, and what else a connection needs.
    """

    vendor: ClassVar[str]


@dataclass(frozen=True)
class VendorStatus:
    """Whether a vendor's system answered a C-ECHO."""

    vendor: str
    reachable: bool
    #: The DIMSE status, or None if there was no answer to give one.
    status_code: int | None
    detail: str


def check_status(settings: VendorSettings) -> VendorStatus:
    """Send a C-ECHO to the vendor's system and say how it went. It blocks until then."""
    found = check_connection(settings)
    return VendorStatus(settings.vendor, found.reachable, found.status_code, found.detail)
