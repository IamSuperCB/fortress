"""Whether a vendor's system answers, what is safe to show of what one says, and what the vendors
that are DICOM systems have in common: where the system is, and the C-ECHO that asks it."""

from dataclasses import dataclass
from typing import ClassVar

from iamsupercb.dicom.connection import ConnectionSettings, check_connection


def plain(value: object, longest: int = 200) -> str:
    """Text a vendor's system sent, as one short line that is safe to show."""
    text = value if isinstance(value, str) else ""
    return "".join(c if c.isprintable() else "?" for c in text)[:longest]


class VendorSettings(ConnectionSettings):
    """A profile's connection to one vendor's DICOM system, in its document `vendor_<name>`.

    A subclass names the vendor and its defaults, and what else a connection needs.
    """

    vendor: ClassVar[str]


@dataclass(frozen=True)
class VendorStatus:
    """Whether a vendor's system answered."""

    vendor: str
    reachable: bool
    #: The DIMSE status of a C-ECHO, or None where there is none.
    status_code: int | None
    detail: str


def check_status(settings: VendorSettings) -> VendorStatus:
    """Send a C-ECHO to the vendor's system and say how it went. It blocks until then."""
    found = check_connection(settings)
    return VendorStatus(settings.vendor, found.reachable, found.status_code, found.detail)
