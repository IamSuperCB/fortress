"""A profile's connection to another DICOM system, kept in a settings document of its own, and
whether that system answers."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

from pydantic import Field, field_validator

from iamsupercb.dicom import status
from iamsupercb.dicom.errors import DicomError
from iamsupercb.dicom.remote import validate_ae_title
from iamsupercb.profile_settings import ProfileSettings
from iamsupercb.turns import turn

if TYPE_CHECKING:
    from iamsupercb.dicom.scu.association import Remote
    from iamsupercb.dicom.scu.settings import ScuSettings


class ConnectionSettings(ProfileSettings):
    """Where a system is and who calls whom. A subclass names the document and its defaults."""

    host: str = Field("localhost", min_length=1)
    port: int = Field(104, ge=1, le=65535)
    #: This app's title when it calls the system.
    ae_title: str
    #: The title the system is called by.
    remote_ae: str
    timeout: int = Field(30, ge=1)

    _check_titles = field_validator("ae_title", "remote_ae")(validate_ae_title)


@dataclass(frozen=True)
class Reach:
    """Whether a system answered a C-ECHO."""

    reachable: bool
    #: The DIMSE status, or None if there was no answer to give one.
    status_code: int | None
    detail: str


def caller(settings: ConnectionSettings) -> tuple["ScuSettings", "Remote"]:
    """Who this app is when it calls the system of `settings`, and that system."""
    from iamsupercb.dicom.scu.association import Remote
    from iamsupercb.dicom.scu.settings import ScuSettings

    # Built, not loaded: a profile's `dicom_scu` document has no say in how this system is called.
    scu = ScuSettings(ae_title=settings.ae_title, timeout=settings.timeout)
    return scu, Remote(settings.host, settings.port, settings.remote_ae)


def check_connection(settings: ConnectionSettings) -> Reach:
    """Send a C-ECHO to the system and say how it went. It blocks until then.

    One at a time for each system, and only a few wait (see `iamsupercb.turns`): an archive that
    accepts and never answers would otherwise hold a thread of the server for everyone who asks.
    """
    from iamsupercb.dicom.scu.echo import c_echo

    scu, remote = caller(settings)

    def busy() -> DicomError:
        return DicomError(f"{remote} is being asked already: try again shortly")

    try:
        with turn((settings.host, settings.port), settings.timeout, busy):
            code = c_echo(scu, remote)
    except DicomError as error:
        return Reach(False, None, str(error))
    if code == status.SUCCESS:
        detail = f"{remote} answered the C-ECHO"
    elif code is None:
        detail = f"{remote} did not answer the C-ECHO"
    else:
        detail = f"{remote} answered the C-ECHO with status 0x{code:04X}"
    return Reach(code == status.SUCCESS, code, detail)
