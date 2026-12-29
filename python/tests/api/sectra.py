"""A profile with Sectra on, for the tests of its routes."""

from fastapi.testclient import TestClient
from vendors.launcher_helpers import KEY_B64

from api.webapp import make_app, signed_in
from iamsupercb import config
from iamsupercb.fastapi.auth.principal import Principal
from iamsupercb.vendors.sectra.launcher import open_launch_query
from iamsupercb.vendors.sectra.settings import SectraSettings

SECTRA = "/api/profiles/default/vendors/sectra"
LAUNCH_URL = "https://pacs.example.test/uniview/#/apiLaunch"
SET_UP = {
    "launch_shared_secret": KEY_B64,
    "launch_url": LAUNCH_URL,
    "mrn_integration_id": "MRN_GRP",
    "acc_no_integration_id": "ACC_GRP",
}

#: Someone of each way of signing in who is not the server's account, and their PACS user.
KEY_HOLDER = Principal("ed25519:abc", "ed25519", "laptop")
MICROSOFT_USER = Principal("msal:1234", "msal", "Ann Smith", "ann@corp.test")
PASSWORD_USER = Principal("os:other", "os_user", "other")


def enable(profile: str | None = None, **settings: object) -> None:
    """Switch Sectra on in a profile, with these settings."""
    config.save_config("vendors", {"enabled": ["sectra"]}, profile)
    config.save_config("vendor_sectra", settings, profile)


def browser(who: Principal | None = None, app: str = "solitude") -> TestClient:
    """A signed-in browser, by password unless someone else is named, with Sectra set up."""
    web = make_app(app)
    enable(**SET_UP)
    return signed_in(web, who)


def opened(url: str) -> dict[str, str]:
    """The parameters inside a launch URL, opened with the same key."""
    settings = SectraSettings(launch_shared_secret=KEY_B64)
    return open_launch_query(settings, url.partition("?")[2]).parameters
