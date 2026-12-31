"""A profile's Hue bridge, in its document `vendor_philips_hue`."""

import re
from typing import Any, ClassVar

from pydantic import ConfigDict, Field, SecretStr, field_validator

from iamsupercb.profile_settings import ProfileSettings

#: What an application key is made of. It is sent in a header, so nothing else may be in it.
_KEY = re.compile(r"[A-Za-z0-9_-]{0,128}")


class HueSettings(ProfileSettings):
    """Where a Hue bridge is, and what `pair` learnt of it."""

    # `hide_input_in_errors`: a refused key must not be repeated by its error.
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)

    vendor: ClassVar[str] = "philips"
    document = "vendor_philips_hue"
    env_prefix = "IAMSUPERCB_VENDORS_PHILIPS_HUE_"

    #: The bridge's address on your network, an IP address or a name. Empty until it is given.
    host: str = Field("", max_length=253, pattern=r"^[A-Za-z0-9._:%-]*$")
    #: A bridge serves 443.
    port: int = Field(443, ge=1, le=65535)
    timeout: int = Field(10, ge=1, le=300)
    #: The three that `pair` writes: the key the bridge gave, its ID, and the certificate it
    #: showed, which every later connection must show again.
    application_key: SecretStr = SecretStr("")
    bridge_id: str = Field("", max_length=64)
    certificate_sha256: str = Field("", pattern=r"^([0-9a-f]{64})?$")

    @field_validator("application_key")
    @classmethod
    def _key_fits_a_header(cls, value: SecretStr) -> SecretStr:
        """Empty, or what a bridge gives."""
        if not _KEY.fullmatch(value.get_secret_value()):
            raise ValueError("application_key is letters, digits, _ and -")
        return value

    @property
    def paired(self) -> bool:
        """Whether there is all it takes to ask the bridge."""
        key = self.application_key.get_secret_value()
        return bool(self.host and key and self.certificate_sha256)

    def document_values(self) -> dict[str, Any]:
        """The document, which holds the key itself and not the stars it is shown as."""
        return {
            **super().document_values(),
            "application_key": self.application_key.get_secret_value(),
        }
