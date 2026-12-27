"""Access and refresh tokens."""

import secrets
import time
from collections.abc import Callable
from dataclasses import dataclass

import jwt

from iamsupercb.errors import CoreError
from iamsupercb.fastapi.auth.principal import Principal
from iamsupercb.fastapi.auth.stores import Clock, SpentTokens

_REQUIRED = ["iss", "sub", "amr", "display", "type", "jti", "sid", "auth_time", "iat", "exp"]


class TokenError(CoreError):
    """A token can't be used. It never says why."""

    def __init__(self) -> None:
        super().__init__("that token can't be used")


@dataclass(frozen=True)
class TokenPair:
    """What a sign-in gives."""

    access_token: str
    refresh_token: str
    expires_in: int
    token_type: str = "bearer"


@dataclass(frozen=True)
class Decoded:
    """What a valid token says."""

    principal: Principal
    token_id: str
    expires: float
    #: Which sign-in the token descends from, and when that was.
    sign_in: str
    signed_in: int


class TokenService:
    """Signs tokens, reads them, and renews a sign-in once for each refresh token."""

    def __init__(
        self,
        *,
        secret: str,
        algorithm: str,
        issuer: str,
        access_seconds: int,
        refresh_seconds: int,
        session_seconds: int,
        spent: SpentTokens,
        clock: Clock = time.time,
    ) -> None:
        self._secret = secret
        self._algorithm = algorithm
        self.issuer = issuer
        self._lifetimes = {"access": access_seconds, "refresh": refresh_seconds}
        self._session_seconds = session_seconds
        self._spent = spent
        self._clock = clock

    def _ends(self, signed_in: int) -> int:
        """When a sign-in is over, however often it has been renewed."""
        return signed_in + self._session_seconds

    def _issue(self, principal: Principal, kind: str, sign_in: str, signed_in: int) -> str:
        """One signed token."""
        now = int(self._clock())
        claims = {
            "iss": self.issuer,
            "sub": principal.subject,
            "amr": principal.method,
            "display": principal.display,
            "via": principal.admitted_as,
            "type": kind,
            "jti": secrets.token_urlsafe(16),
            "sid": sign_in,
            "auth_time": signed_in,
            "iat": now,
            "exp": min(now + self._lifetimes[kind], self._ends(signed_in)),
        }
        return jwt.encode(claims, self._secret, algorithm=self._algorithm)

    def _pair(self, principal: Principal, sign_in: str, signed_in: int) -> TokenPair:
        """An access token and a refresh token of one sign-in."""
        left = self._ends(signed_in) - int(self._clock())
        return TokenPair(
            access_token=self._issue(principal, "access", sign_in, signed_in),
            refresh_token=self._issue(principal, "refresh", sign_in, signed_in),
            expires_in=min(self._lifetimes["access"], left),
        )

    def issue_pair(self, principal: Principal) -> TokenPair:
        """The tokens of a new sign-in."""
        return self._pair(principal, secrets.token_urlsafe(16), int(self._clock()))

    def decode(self, token: str, kind: str, expired_too: bool = False) -> Decoded:
        """Read a token of one kind that is signed by this app, and has not expired unless
        `expired_too`."""
        try:
            claims = jwt.decode(
                token,
                self._secret,
                algorithms=[self._algorithm],
                issuer=self.issuer,
                # Times are checked below, against this service's clock.
                options={
                    "require": _REQUIRED,
                    "verify_exp": False,
                    "verify_iat": False,
                    "verify_nbf": False,
                },
            )
        except (jwt.PyJWTError, ValueError):
            raise TokenError from None
        if claims["type"] != kind or not (expired_too or self._clock() < claims["exp"]):
            raise TokenError
        principal = Principal(
            subject=claims["sub"],
            method=claims["amr"],
            display=claims["display"],
            admitted_as=claims.get("via", ""),
        )
        return Decoded(principal, claims["jti"], claims["exp"], claims["sid"], claims["auth_time"])

    def refresh(self, token: str, admitted: Callable[[Principal], bool]) -> TokenPair:
        """Trade a refresh token for a new pair, once, if its holder is still let in."""
        found = self.decode(token, "refresh")
        ends = self._ends(found.signed_in)
        # Checked here too, as the setting may have been lowered since the token was made.
        if self._clock() >= ends or not admitted(found.principal):
            raise TokenError
        if not self._spent.spend(
            found.token_id, found.expires, found.sign_in, ends, found.principal.subject
        ):
            raise TokenError
        return self._pair(found.principal, found.sign_in, found.signed_in)

    def revoke(self, token: str) -> None:
        """End the sign-in a refresh token descends from, whichever of its tokens this is."""
        # An expired one counts too: a later token of the same sign-in may still work.
        found = self.decode(token, "refresh", expired_too=True)
        self._spent.end(found.sign_in, self._ends(found.signed_in))
