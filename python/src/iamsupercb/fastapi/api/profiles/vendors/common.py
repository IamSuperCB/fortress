"""What the vendor routes share: the profile's opt-in."""

from collections.abc import Callable

from fastapi import HTTPException

from iamsupercb.fastapi.api.profiles.scope import Profile, readable_settings
from iamsupercb.vendors.registry import enabled_vendors


def only_if_enabled(vendor: str) -> Callable[[str], None]:
    """A dependency that hides a vendor's routes from a profile that has not switched it on."""

    def check(profile: Profile) -> None:
        with readable_settings():
            enabled = enabled_vendors(profile)
        if vendor not in enabled:
            raise HTTPException(404, f"The {vendor} vendor is not enabled for this profile.")

    return check
