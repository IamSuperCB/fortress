"""Signing in with Microsoft Entra ID, by its authorization-code flow."""

import re
import secrets
import threading
import time
import warnings
from collections.abc import Callable, Mapping
from typing import Any

from iamsupercb.errors import CoreError
from iamsupercb.fastapi.auth.principal import Principal
from iamsupercb.fastapi.auth.settings import AuthSettings
from iamsupercb.fastapi.auth.stores import Clock, ExpiringStore
from iamsupercb.log import get_logger

#: How long someone has to finish signing in at Microsoft.
FLOW_SECONDS = 600
#: How long Microsoft has to answer a request.
TIMEOUT_SECONDS = 10
#: What may be logged of a value from outside: an OAuth error code, such as `access_denied`, or
#: an object ID. The callback's `?error=` gets this far, so anyone can choose what is there.
_LOGGABLE = re.compile(r"[A-Za-z0-9_.-]{1,64}")
#: The claims that can name a user on the allowed list. Not `preferred_username`, which can be
#: renamed or passed to someone else, nor `email`, which Entra does not verify. `upn` is sent only
#: if the app registration asks for it. It is tried first, so that someone listed by both is
#: admitted by a name a PACS can be told.
_USER_CLAIMS = ("upn", "oid")

logger = get_logger(__name__)


class MsalError(CoreError):
    """A Microsoft sign-in did not work."""


class MsalForbidden(MsalError):
    """Microsoft knows the user, but this app does not let them in."""


def build_client(settings: AuthSettings, http_client: Any = None) -> Any:
    """Microsoft's client for this app, which asks Microsoft about the directory."""
    import msal

    # The answer comes back in the address (a GET) on purpose: a form post from Microsoft's site
    # would arrive without the cookie that ties a sign-in to its browser.
    warnings.filterwarnings("ignore", message="response_mode='form_post' is recommended")

    class Forgetful(msal.TokenCache):
        """A token cache that keeps nothing."""

        def add(self, event: dict, now: float | None = None) -> None:
            """Drop Microsoft's tokens: only the identity in them is wanted."""

    return msal.ConfidentialClientApplication(
        settings.msal_client_id,
        authority=f"https://login.microsoftonline.com/{settings.msal_tenant_id}",
        client_credential=settings.msal_client_secret.get_secret_value(),
        token_cache=Forgetful(),
        exclude_scopes=["offline_access"],
        http_client=http_client,
        timeout=TIMEOUT_SECONDS,
    )


def _reason(error: object) -> str:
    """What to log of the `error` in Microsoft's answer."""
    if error is None:
        return "no identity"
    if isinstance(error, str) and _LOGGABLE.fullmatch(error):
        return error
    return "an error that is not a code"


class MicrosoftSignIn:
    """Starts and finishes Microsoft sign-ins."""

    def __init__(
        self,
        settings: AuthSettings,
        clock: Clock = time.monotonic,
        client_factory: Callable[[AuthSettings], Any] = build_client,
    ) -> None:
        self._settings = settings
        self.client_factory = client_factory
        self._client: Any = None
        self._flows: ExpiringStore[tuple[dict, str]] = ExpiringStore(clock=clock)
        self._lock = threading.Lock()

    def _get_client(self) -> Any:
        """The client, built on first use, which asks Microsoft about the directory."""
        if self._client is None:
            # Waiting for whoever is asking would hold one of the server's threads for each.
            if not self._lock.acquire(blocking=False):
                raise MsalError("still connecting to Microsoft")
            try:
                if self._client is None:
                    self._client = self.client_factory(self._settings)
            finally:
                self._lock.release()
        return self._client

    def is_allowed(self, entry: str) -> bool:
        """Whether an object ID or user principal name is on the allowed list."""
        return entry.casefold() in {user.casefold() for user in self._settings.msal_allowed_users}

    def start(self, redirect_uri: str, address: str = "") -> tuple[str, str]:
        """Where to send the browser, and the value its cookie must bring back."""
        try:
            flow = self._get_client().initiate_auth_code_flow(
                self._settings.msal_scopes, redirect_uri=redirect_uri, response_mode="query"
            )
            address, state = flow["auth_uri"], flow["state"]
        except MsalError as error:
            logger.warning("Microsoft sign-in could not start: %s", error)
            raise
        except Exception as error:  # noqa: BLE001 - msal raises whatever its HTTP client does
            logger.warning("Microsoft sign-in could not start: %s", type(error).__name__)
            raise MsalError("Microsoft sign-in could not start") from None
        browser = secrets.token_urlsafe(32)
        self._flows.put(state, (flow, browser), FLOW_SECONDS, address)
        return address, browser

    def complete(self, response: Mapping[str, str], browser: str | None) -> Principal:
        """Who Microsoft says signed in, if this browser started it and they are let in."""
        pending = self._flows.take(response.get("state", ""))
        # Someone who is sent another person's callback address lacks the cookie.
        if pending is None or not secrets.compare_digest(
            (browser or "").encode(), pending[1].encode()
        ):
            raise MsalError("this sign-in did not start in this browser, or took too long")
        try:
            result = self._get_client().acquire_token_by_auth_code_flow(pending[0], dict(response))
        except Exception as error:  # noqa: BLE001 - a bad state or nonce, or the network
            logger.warning("Microsoft sign-in failed: %s", type(error).__name__)
            raise MsalError("Microsoft sign-in failed") from None
        claims = result.get("id_token_claims")
        if not claims or not claims.get("oid"):
            logger.warning("Microsoft sign-in failed: %s", _reason(result.get("error")))
            raise MsalError("Microsoft sign-in failed")
        return self._admit(claims)

    def _admit(self, claims: Mapping[str, Any]) -> Principal:
        """The user in Microsoft's claims, if the directory and the list both let them in."""
        if str(claims.get("tid", "")).casefold() != self._settings.msal_tenant_id.casefold():
            logger.warning(
                "refused: the account's directory is not msal_tenant_id, "
                "which must be the directory's ID and not its domain name"
            )
            raise MsalForbidden("that account is from another directory")
        for name in _USER_CLAIMS:
            value = claims.get(name)
            if isinstance(value, str) and self.is_allowed(value):
                return Principal(
                    subject=f"msal:{claims['oid']}",
                    method="msal",
                    display=claims.get("name") or claims.get("preferred_username") or value,
                    admitted_as=value,
                )
        oid = str(claims["oid"])
        logger.warning(
            "refused: the account with object ID %s is not on msal_allowed_users",
            oid if _LOGGABLE.fullmatch(oid) else "unknown",
        )
        raise MsalForbidden("that account is not on the allowed list")
