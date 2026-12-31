"""Which vendors there are, and which of them a profile uses, in its document `vendors`."""

from pydantic import BaseModel, ConfigDict, model_validator

from iamsupercb import config, documents, paths
from iamsupercb.errors import ConfigNotFoundError
from iamsupercb.profile_settings import ProfileSettings
from iamsupercb.vendors.lutron.caseta.settings import CasetaSettings
from iamsupercb.vendors.philips.hue.settings import HueSettings
from iamsupercb.vendors.sectra.settings import SectraSettings

DOCUMENT = "vendors"

#: Every vendor, and the model of its settings.
VENDORS: dict[str, type[ProfileSettings]] = {
    SectraSettings.vendor: SectraSettings,
    HueSettings.vendor: HueSettings,
    CasetaSettings.vendor: CasetaSettings,
}


class VendorsSettings(BaseModel):
    """The vendors a profile has switched on."""

    model_config = ConfigDict(extra="forbid")

    enabled: list[str] = []

    @model_validator(mode="after")
    def _known_and_once(self) -> "VendorsSettings":
        """Vendors there are, each listed once."""
        if set(self.enabled) - set(VENDORS):
            raise ValueError(f"enabled names a vendor there isn't: they are {', '.join(VENDORS)}")
        if len(set(self.enabled)) != len(self.enabled):
            raise ValueError("enabled lists a vendor twice")
        return self


def enabled_vendors(scope: paths.Scope = None) -> list[str]:
    """The vendors a profile has switched on: none while it has no such document."""
    try:
        value = config.load_config(DOCUMENT, scope)
    except ConfigNotFoundError:
        return []
    return documents.parse(DOCUMENT, VendorsSettings, value).enabled
