"""A profile's Caséta hub, in its document `vendor_lutron_caseta`."""

from typing import Any, ClassVar

from pydantic import ConfigDict, Field, SecretStr

from iamsupercb.profile_settings import ProfileSettings

#: A certificate or a key in PEM is a few thousand characters.
_LONGEST_PEM = 8192


class CasetaSettings(ProfileSettings):
    """Where a Caséta hub is, and what `pair` got from it."""

    # `hide_input_in_errors`: a refused key must not be repeated by its error.
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)

    vendor: ClassVar[str] = "lutron"
    document = "vendor_lutron_caseta"
    env_prefix = "IAMSUPERCB_VENDORS_LUTRON_CASETA_"

    #: The hub's address on your network, an IP address or a name. Empty until it is given.
    host: str = Field("", max_length=253, pattern=r"^[A-Za-z0-9._:%-]*$")
    #: A hub takes LEAP on 8081.
    port: int = Field(8081, ge=1, le=65535)
    timeout: int = Field(10, ge=1, le=300)
    #: The three that `pair` writes, all in PEM: the key made for this app, the certificate the
    #: hub signed for it, and the hub's own authority, which the hub must show it is signed by.
    private_key: SecretStr = Field(SecretStr(""), max_length=_LONGEST_PEM)
    certificate: str = Field("", max_length=_LONGEST_PEM)
    hub_ca: str = Field("", max_length=_LONGEST_PEM)

    @property
    def paired(self) -> bool:
        """Whether there is all it takes to ask the hub."""
        key = self.private_key.get_secret_value()
        return bool(self.host and key and self.certificate and self.hub_ca)

    def document_values(self) -> dict[str, Any]:
        """The document, which holds the key itself and not the stars it is shown as."""
        return {**super().document_values(), "private_key": self.private_key.get_secret_value()}
