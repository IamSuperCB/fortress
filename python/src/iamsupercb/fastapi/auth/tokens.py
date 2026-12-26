"""Access and refresh tokens."""

import secrets
import time
from collections.abc import Callable
from dataclasses import dataclass

import jwt

from iamsupercb.errors import CoreError
from iamsupercb.fastapi.auth.principal import Principal
from iamsupercb.fastapi.auth.stores import Clock, SpentTokens

_REQUIRED = ["iss", "sub", "amr", "display", "type", "jti", "iat", "exp"]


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


class TokenService:
    """Signs tokens, reads them, and lets a refresh token be used once."""

    def __init__(
        self,
        *,
        secret: str,
        algorithm: str,
        issuer: str,
        access_seconds: int,
        refresh_seconds: int,
        spent: SpentTokens,
        clock: Clock = time.time,
    ) -> None:
        self._secret = secret
        self._algorithm = algorithm
        self.issuer = issuer
        self._lifetimes = {"access": access_seconds, "refresh": refresh_seconds}
        self._spent = spent
        self._clock = clock

    def _issue(self, principal: Principal, kind: str) -> str:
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
            "iat": now,
            "exp": now + self._lifetimes[kind],
        }
        return jwt.encode(claims, self._secret, algorithm=self._algorithm)

    def issue_pair(self, principal: Principal) -> TokenPair:
        """A new access token and refresh token."""
        return TokenPair(
            access_token=self._issue(principal, "access"),
            refresh_token=self._issue(principal, "refresh"),
            expires_in=self._lifetimes["access"],
        )

    def decode(self, token: str, kind: str) -> Decoded:
        """Read a token of one kind that is signed by this app and has not expired."""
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
        if claims["type"] != kind or self._clock() >= claims["exp"]:
            raise TokenError
        principal = Principal(
            subject=claims["sub"],
            method=claims["amr"],
            display=claims["display"],
            admitted_as=claims.get("via", ""),
        )
        return Decoded(principal, claims["jti"], claims["exp"])

    def refresh(self, token: str, admitted: Callable[[Principal], bool]) -> TokenPair:
        """Trade a refresh token for a new pair, once, if its holder is still let in."""
        found = self.decode(token, "refresh")
        if not admitted(found.principal) or not self._spent.spend(found.token_id, found.expires):
            raise TokenError
        return self.issue_pair(found.principal)

    def revoke(self, token: str) -> None:
        """Use up a refresh token without giving anything for it."""
        found = self.decode(token, "refresh")
        self._spent.spend(found.token_id, found.expires)
