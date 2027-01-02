"""A profile's Sectra settings, in its document `vendor_sectra`."""

from typing import Any

from pydantic import ConfigDict, Field, SecretStr, field_validator, model_validator

from iamsupercb import paths
from iamsupercb.values import value_problem
from iamsupercb.vendors.base import VendorSettings
from iamsupercb.vendors.sectra.launcher.errors import LauncherError
from iamsupercb.vendors.sectra.launcher.keys import decode_key
from iamsupercb.vendors.sectra.launcher.shared_secret import MAX_AGE_SECONDS, MAX_SKEW_SECONDS
from iamsupercb.vendors.sectra.launcher.url import is_launch_address

#: An absurd number must be a settings error, not an overflow.
_LARGEST_SECONDS = 2**31 - 1
#: Now of the `informatics` document. Versions up to 0.3.2 wrote them, empty, into every new one.
_MOVED = ("move_destination", "issuer_of_patient_id")


def _default_title() -> str:
    """This app's calling AE title for Sectra."""
    return f"{paths.app_name().upper()[:9]}_SECTRA"


class SectraSettings(VendorSettings):
    """The connection fields of `VendorSettings`, and what a Uniview URL launch needs."""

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

    @model_validator(mode="before")
    @classmethod
    def _without_what_moved(cls, data: Any) -> Any:
        """Ignore an empty field that moved, and refuse a set one, so it is not lost unnoticed."""
        if not isinstance(data, dict):
            return data
        held = [name for name in _MOVED if data.get(name)]
        if held:
            raise ValueError(f"{' and '.join(held)} moved to the informatics document")
        return {name: value for name, value in data.items() if name not in _MOVED}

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
    def _url_can_take_a_query(cls, value: str) -> str:
        """Empty, or a web address a sealed query can be put after."""
        if value and not is_launch_address(value):
            raise ValueError(
                "launch_url must be an absolute http or https address without a query "
                "(no ?, whitespace or control characters)"
            )
        return value

    @field_validator("mrn_integration_id", "acc_no_integration_id")
    @classmethod
    def _id_is_one_a_launch_can_hold(cls, value: str) -> str:
        """Empty, or an identifier. A launch trims the spaces around it."""
        if problem := value_problem(value.strip()):
            raise ValueError(problem)
        return value

    def document_values(self) -> dict[str, Any]:
        """The document, which holds the secret itself and not the stars it is shown as."""
        return {
            **super().document_values(),
            "launch_shared_secret": self.launch_shared_secret.get_secret_value(),
        }
