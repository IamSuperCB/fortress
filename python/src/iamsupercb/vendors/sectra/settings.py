"""A profile's Sectra settings, in its document `vendor_sectra`."""

from typing import Any

from pydantic import ConfigDict, Field, SecretStr, field_validator

from iamsupercb import paths
from iamsupercb.dicom.remote import validate_ae_title
from iamsupercb.vendors.base import VendorSettings
from iamsupercb.vendors.sectra.launcher.errors import LauncherError
from iamsupercb.vendors.sectra.launcher.keys import decode_key
from iamsupercb.vendors.sectra.launcher.shared_secret import MAX_AGE_SECONDS, MAX_SKEW_SECONDS

#: An absurd number must be a settings error, not an overflow.
_LARGEST_SECONDS = 2**31 - 1


def _default_title() -> str:
    """This app's calling AE title for Sectra."""
    return f"{paths.app_name().upper()[:9]}_SECTRA"


class SectraSettings(VendorSettings):
    """The connection fields of `VendorSettings`, what a Uniview URL launch needs, and what a
    search and retrieval need."""

    # `hide_input_in_errors`: a refused shared secret must not be repeated by its error.
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)

    vendor = "sectra"
    document = "vendor_sectra"
    env_prefix = "IAMSUPERCB_VENDORS_SECTRA_"

    ae_title: str = Field(default_factory=_default_title)
    remote_ae: str = "SECTRA"
    #: The URL launch shared secret: an AES-256 key in base64, or empty while launching is not
    #: set up.
    launch_shared_secret: SecretStr = SecretStr("")
    #: The launch address without its `?`, such as `https://<host>/uniview/#/apiLaunch`.
    launch_url: str = ""
    #: The site's integration group names for patient IDs and accession numbers.
    mrn_integration_id: str = ""
    acc_no_integration_id: str = ""
    #: How old a sealed query may be when it is opened here, and how far ahead its clock may be.
    #: Neither changes how long Sectra itself accepts one.
    max_age_seconds: int = Field(MAX_AGE_SECONDS, ge=0, le=_LARGEST_SECONDS)
    max_skew_seconds: int = Field(MAX_SKEW_SECONDS, ge=0, le=_LARGEST_SECONDS)
    #: The AE title of this server that Sectra sends a retrieved study to: one that serves the
    #: profile. Empty means the only one there is.
    move_destination: str = ""
    #: For a site whose Sectra knows patients by several issuers: the one to search with.
    issuer_of_patient_id: str = Field("", max_length=64)

    @field_validator("launch_shared_secret")
    @classmethod
    def _secret_is_a_32_byte_key(cls, value: SecretStr) -> SecretStr:
        """Empty, or base64 that decodes to a 32-byte key."""
        if value.get_secret_value():
            try:
                decode_key(value.get_secret_value())
            except LauncherError as error:
                raise ValueError(str(error)) from None
        return value

    @field_validator("launch_url")
    @classmethod
    def _url_is_http(cls, value: str) -> str:
        """Empty, or a web address."""
        if value and not value.lower().startswith(("http://", "https://")):
            raise ValueError("launch_url must start with http:// or https://")
        return value

    @field_validator("move_destination")
    @classmethod
    def _destination_is_a_title(cls, value: str) -> str:
        """Empty, or an AE title."""
        return validate_ae_title(value) if value else value

    @field_validator("issuer_of_patient_id")
    @classmethod
    def _issuer_is_plain_text(cls, value: str) -> str:
        """What Sectra can be searched with."""
        value = value.strip()
        if not (value.isascii() and value.isprintable()) or set(value) & set("*?\\"):
            raise ValueError("issuer_of_patient_id is plain ASCII without *, ? or \\")
        return value

    def document_values(self) -> dict[str, Any]:
        """The document, which holds the secret itself and not the stars it is shown as."""
        return {
            **super().document_values(),
            "launch_shared_secret": self.launch_shared_secret.get_secret_value(),
        }
