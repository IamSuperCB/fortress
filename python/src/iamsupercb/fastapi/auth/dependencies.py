"""What routes ask of a request."""

from collections.abc import Callable
from typing import Annotated

from fastapi import Depends, HTTPException, Request, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from iamsupercb import paths
from iamsupercb.fastapi.auth.idp import IdentityProvider
from iamsupercb.fastapi.auth.methods import os_user
from iamsupercb.fastapi.auth.principal import Principal
from iamsupercb.fastapi.auth.tokens import TokenError

#: Where the browser sends the cookie that goes with a one-time code.
CODE_COOKIE_PATH = "/api/core/auth/tokens"

_bearer = HTTPBearer(auto_error=False)


def code_cookie(request: Request) -> str:
    """That cookie's name. Cookies are shared between ports, so each app has its own."""
    return f"iamsupercb_code_{request.app.title}"


def identity(request: Request) -> IdentityProvider:
    """The app's identity provider."""
    return request.app.state.idp


Idp = Annotated[IdentityProvider, Depends(identity)]


def client_address(request: Request) -> str:
    """Where a request came from, by which sign-ins are counted. Through a proxy on this machine
    it is what `X-Forwarded-For` names, which uvicorn reads from the loopback only."""
    return request.client.host if request.client else ""


ClientAddress = Annotated[str, Depends(client_address)]


def require_auth(
    idp: Idp,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> Principal:
    """Who is asking, refusing anyone without a valid access token."""
    if credentials is not None:
        try:
            return idp.authenticate(credentials.credentials)
        except TokenError:
            pass
    raise HTTPException(401, "Sign in required.", headers={"WWW-Authenticate": "Bearer"})


#: Who is asking, as a route's parameter.
Who = Annotated[Principal, Depends(require_auth)]


async def signed_in(request: Request) -> Principal:
    """`require_auth`, for what must refuse a caller before the request's body is read."""
    return require_auth(identity(request), await _bearer(request))


def acts_as_owner(request: Request, who: Principal) -> bool:
    """Whether `who` may have what is the server account's: in a shared app, only it may."""
    if request.app.title not in paths.MULTI_USER_APPS:
        return True
    # A key or a Microsoft sign-in can belong to anyone the owner let in.
    account = os_user.server_account()
    return account is not None and who == os_user.principal(account)


def require_owner(request: Request, who: Who) -> None:
    """In an app for several users, go on only as the account the server runs as."""
    if not acts_as_owner(request, who):
        raise HTTPException(403, "Only the server's own account can see this.")


def require_method(name: str) -> Callable[[IdentityProvider], None]:
    """A dependency that hides the routes of a way of signing in that is switched off."""

    def check(idp: Idp) -> None:
        if not getattr(idp.settings, f"{name}_enabled"):
            raise HTTPException(404, "Not Found")

    return check


def no_store(response: Response) -> None:
    """Keep what a route answers out of every cache."""
    response.headers["Cache-Control"] = "no-store"
