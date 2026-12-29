"""What every vendor has in common: where its system is, and whether it answers."""

from dataclasses import dataclass
from typing import Any, ClassVar, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator

from iamsupercb import config, documents, paths
from iamsupercb.dicom import status
from iamsupercb.dicom.errors import DicomError
from iamsupercb.dicom.remote import validate_ae_title
from iamsupercb.errors import ConfigNotFoundError
from iamsupercb.log import get_logger

logger = get_logger(__name__)


class VendorSettings(BaseModel):
    """A profile's connection to one vendor's system, in its document `vendor_<name>`.

    A subclass names the vendor and its defaults. The environment's variables, named by
    `env_prefix`, fill the document when it is first made, and nothing after that.
    """

    model_config = ConfigDict(extra="forbid")

    vendor: ClassVar[str]
    document: ClassVar[str]
    env_prefix: ClassVar[str]

    host: str = Field("localhost", min_length=1)
    port: int = Field(104, ge=1, le=65535)
    #: This app's title when it calls the vendor.
    ae_title: str
    #: The title the vendor's system is called by.
    remote_ae: str
    timeout: int = Field(30, ge=1)

    _check_titles = field_validator("ae_title", "remote_ae")(validate_ae_title)

    @classmethod
    def load(cls, scope: paths.Scope = None) -> Self:
        """A profile's settings, creating the document the first time."""
        value = config.load_or_seed_config(
            cls.document, lambda: cls._from_environment().document_values(), logger, scope
        )
        return documents.parse(cls.document, cls, value)

    @classmethod
    def peek(cls, scope: paths.Scope = None) -> Self:
        """The settings `load` would give, creating nothing."""
        try:
            value = config.load_config(cls.document, scope)
        except ConfigNotFoundError:
            return cls._from_environment()
        return documents.parse(cls.document, cls, value)

    @classmethod
    def _from_environment(cls) -> Self:
        """The settings the environment asks for, with defaults for the rest."""
        values = documents.from_environment(cls, cls.env_prefix)
        return documents.parse_environment(cls, values, cls.env_prefix)

    def document_values(self) -> dict[str, Any]:
        """What a document holding these settings says."""
        return self.model_dump(mode="json")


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
    from iamsupercb.dicom.scu.association import Remote
    from iamsupercb.dicom.scu.echo import c_echo
    from iamsupercb.dicom.scu.settings import ScuSettings

    remote = Remote(settings.host, settings.port, settings.remote_ae)
    # Built, not loaded: a profile's `dicom_scu` document has no say in how a vendor is called.
    scu = ScuSettings(ae_title=settings.ae_title, timeout=settings.timeout)
    try:
        code = c_echo(scu, remote)
    except DicomError as error:
        return VendorStatus(settings.vendor, False, None, str(error))
    if code == status.SUCCESS:
        detail = f"{remote} answered the C-ECHO"
    elif code is None:
        detail = f"{remote} did not answer the C-ECHO"
    else:
        detail = f"{remote} answered the C-ECHO with status 0x{code:04X}"
    return VendorStatus(settings.vendor, code == status.SUCCESS, code, detail)
