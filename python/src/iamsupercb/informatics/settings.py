"""A profile's connection to the archive that studies are searched in and retrieved from, in its
document `informatics`."""

from pydantic import ConfigDict, Field, field_validator

from iamsupercb import paths
from iamsupercb.dicom.connection import ConnectionSettings
from iamsupercb.dicom.remote import validate_ae_title


def _default_title() -> str:
    """This app's calling AE title for the archive."""
    return f"{paths.app_name().upper()[:11]}_INFO"


class InformaticsSettings(ConnectionSettings):
    """The connection fields, and what a search and a retrieval need besides."""

    model_config = ConfigDict(extra="forbid")

    document = "informatics"
    env_prefix = "IAMSUPERCB_INFORMATICS_"

    ae_title: str = Field(default_factory=_default_title)
    remote_ae: str = "ARCHIVE"
    #: The AE title of this server that the archive sends a retrieved study to: one that serves
    #: the profile. Empty means the only one there is.
    move_destination: str = ""
    #: For an archive that knows patients by several issuers: the one to search with.
    issuer_of_patient_id: str = Field("", max_length=64)

    @field_validator("move_destination")
    @classmethod
    def _destination_is_a_title(cls, value: str) -> str:
        """Empty, or an AE title."""
        return validate_ae_title(value) if value else value

    @field_validator("issuer_of_patient_id")
    @classmethod
    def _issuer_is_plain_text(cls, value: str) -> str:
        """What an archive can be searched with."""
        value = value.strip()
        if not (value.isascii() and value.isprintable()) or set(value) & set("*?\\"):
            raise ValueError("issuer_of_patient_id is plain ASCII without *, ? or \\")
        return value
