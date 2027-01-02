"""One app's identity provider: every way in, and the tokens they give."""

import secrets
import time

from iamsupercb import paths
from iamsupercb.fastapi.auth.methods import ed25519, os_user
from iamsupercb.fastapi.auth.methods.msal import MicrosoftSignIn
from iamsupercb.fastapi.auth.principal import (
    MethodInfo,
    MethodUnavailable,
    Principal,
    SignInFailed,
)
from iamsupercb.fastapi.auth.settings import AuthSettings
from iamsupercb.fastapi.auth.stores import Clock, ExpiringStore, SpentTokens
from iamsupercb.fastapi.auth.tokens import TokenPair, TokenService
from iamsupercb.log import get_logger

#: How long the one-time code from a Microsoft sign-in lasts.
CODE_SECONDS = 60

logger = get_logger(__name__)


class IdentityProvider:
    """Signs people in to one app and checks what they bring back."""

    def __init__(
        self,
        app: str,
        settings: AuthSettings,
        clock: Clock = time.time,
        monotonic: Clock = time.monotonic,
    ) -> None:
        self.settings = settings
        # One app's tokens mean nothing to another.
        self.issuer = f"{settings.issuer}:{app}"
        self.lockout = os_user.LoginLockout(
            settings.login_max_attempts, settings.login_lockout_seconds, monotonic
        )
        self.keys = ed25519.KeyRegistry()
        self.microsoft = MicrosoftSignIn(settings, monotonic)
        self._challenges: ExpiringStore = ExpiringStore(clock=monotonic)
        self._codes: ExpiringStore[tuple[Principal, str]] = ExpiringStore(clock=monotonic)
        self.tokens = TokenService(
            secret=settings.jwt_secret_key.get_secret_value(),
            algorithm=settings.jwt_algorithm,
            issuer=self.issuer,
            access_seconds=settings.access_expire_minutes * 60,
            refresh_seconds=settings.refresh_expire_minutes * 60,
            session_seconds=settings.session_expire_minutes * 60,
            spent=SpentTokens(paths.ephemeral_dir(paths.CORE) / "spent_tokens.json", clock),
            clock=clock,
        )

    def _signed_in(self, principal: Principal) -> TokenPair:
        """Note the sign-in and give the tokens."""
        logger.info("signed in: %s", principal.subject)
        return self.tokens.issue_pair(principal)

    def password_sign_in(self, password: str, address: str = "") -> TokenPair:
        """Sign in as the account the server runs as."""
        username = os_user.server_account()
        if username is None or not os_user.info(True).available:
            raise MethodUnavailable
        self.lockout.begin(address)
        if not os_user.authenticate(username, password):
            logger.info("a password was refused")
            raise SignInFailed
        self.lockout.succeeded(address)
        return self._signed_in(os_user.principal(username))

    def key_challenge(self, key_id: str, address: str = "") -> ed25519.Challenge:
        """Something for the holder of a key to sign."""
        seconds = self.settings.challenge_ttl_seconds
        return ed25519.start_challenge(key_id, self.issuer, self._challenges, seconds, address)

    def key_sign_in(self, challenge_id: str, signature: str) -> TokenPair:
        """Sign in with a signed challenge."""
        principal = ed25519.verify_challenge(challenge_id, signature, self._challenges, self.keys)
        if principal is None:
            raise SignInFailed
        return self._signed_in(principal)

    def one_time_code(self, principal: Principal, address: str = "") -> tuple[str, str]:
        """A code to trade once for tokens, and the value its browser's cookie must bring."""
        code, browser = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
        self._codes.put(code, (principal, browser), CODE_SECONDS, address)
        return code, browser

    def redeem(self, code: str, browser: str | None) -> TokenPair:
        """Tokens for a one-time code, in the browser that was given it."""
        found = self._codes.take(code)
        # Someone sent another person's `/?code=` address would be signed in as that person.
        if found is None or not secrets.compare_digest((browser or "").encode(), found[1].encode()):
            raise SignInFailed
        return self._signed_in(found[0])

    def _admitted(self, principal: Principal) -> bool:
        """Whether someone who signed in before would still be let in."""
        if principal.method == "os_user":
            return (
                self.settings.os_user_enabled
                and principal.subject == f"os:{os_user.server_account()}"
            )
        if principal.method == "ed25519":
            key_id = principal.subject.removeprefix("ed25519:")
            return self.settings.ed25519_enabled and self.keys.public_key(key_id) is not None
        if principal.method == "msal":
            return self.settings.msal_enabled and self.microsoft.is_allowed(principal.admitted_as)
        return False

    def refresh(self, refresh_token: str) -> TokenPair:
        """A new pair for a refresh token, which is thereby used up."""
        return self.tokens.refresh(refresh_token, self._admitted)

    def sign_out(self, refresh_token: str) -> None:
        """End the sign-in a refresh token belongs to."""
        self.tokens.revoke(refresh_token)

    def authenticate(self, access_token: str) -> Principal:
        """Who an access token belongs to."""
        return self.tokens.decode(access_token, "access").principal

    def methods(self) -> list[MethodInfo]:
        """Every way of signing in, and whether it can work now."""
        keys_on = self.settings.ed25519_enabled
        usable_key = keys_on and self.keys.has_usable_key()
        return [
            os_user.info(self.settings.os_user_enabled),
            MethodInfo(
                id="ed25519",
                enabled=keys_on,
                available=usable_key,
                reason=None if usable_key or not keys_on else "No key is registered.",
            ),
            MethodInfo(
                id="msal",
                enabled=self.settings.msal_enabled,
                available=self.settings.msal_enabled,
            ),
        ]

    def any_method_available(self) -> bool:
        """Whether anyone at all could sign in."""
        return any(method.available for method in self.methods())
