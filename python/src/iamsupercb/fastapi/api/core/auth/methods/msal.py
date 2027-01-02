"""Microsoft sign-in: off to Microsoft and back."""

from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, Request
from fastapi.responses import RedirectResponse

from iamsupercb.fastapi.auth.dependencies import (
    CODE_COOKIE_PATH,
    Idp,
    client_address,
    code_cookie,
    require_method,
)
from iamsupercb.fastapi.auth.idp import CODE_SECONDS
from iamsupercb.fastapi.auth.methods.msal import FLOW_SECONDS, MsalError, MsalForbidden
from iamsupercb.fastapi.settings import is_loopback

PATH = "/api/core/auth/methods/msal"

router = APIRouter(dependencies=[Depends(require_method("msal"))])


def _cookie_name(request: Request) -> str:
    """Cookies are shared between ports, so each app has its own name."""
    return f"iamsupercb_msal_{request.app.title}"


def _redirect_uri(request: Request) -> str:
    """Where Microsoft sends the browser back to."""
    configured = request.app.state.idp.settings.msal_redirect_uri
    if configured:
        return configured
    server = request.app.state.settings
    # Microsoft allows plain HTTP for `localhost` only.
    host = server.host
    if is_loopback(host) or host in ("0.0.0.0", "::"):
        host = "localhost"
    elif ":" in host:
        host = f"[{host}]"
    scheme = "https" if server.tls_certfile else "http"
    return f"{scheme}://{host}:{server.port}{PATH}/callback"


def _redirect(address: str) -> RedirectResponse:
    """A 303 that no cache keeps."""
    return RedirectResponse(address, status_code=303, headers={"Cache-Control": "no-store"})


@router.get("/login")
def login(request: Request, idp: Idp) -> RedirectResponse:
    """Send the browser to Microsoft."""
    redirect_uri = _redirect_uri(request)
    target = urlsplit(redirect_uri)
    # The cookie set here must reach the callback, so both must be on the same host name.
    if target.hostname == "localhost" and request.url.hostname in ("127.0.0.1", "::1"):
        return _redirect(f"{target.scheme}://{target.netloc}{PATH}/login")
    try:
        address, browser = idp.microsoft.start(redirect_uri, client_address(request))
    except MsalError:
        return _redirect("/?auth_error=failed")
    response = _redirect(address)
    response.set_cookie(
        _cookie_name(request),
        browser,
        max_age=FLOW_SECONDS,
        path=PATH,
        secure=target.scheme == "https",
        httponly=True,
        samesite="lax",  # sent when Microsoft redirects back
    )
    return response


@router.get("/callback")
def callback(request: Request, idp: Idp) -> RedirectResponse:
    """Finish the sign-in and hand the UI a one-time code."""
    name = _cookie_name(request)
    try:
        who = idp.microsoft.complete(request.query_params, request.cookies.get(name))
    except MsalForbidden:
        response = _redirect("/?auth_error=forbidden")
    except MsalError:
        response = _redirect("/?auth_error=failed")
    else:
        code, browser = idp.one_time_code(who, client_address(request))
        response = _redirect(f"/?code={code}")
        response.set_cookie(
            code_cookie(request),
            browser,
            max_age=CODE_SECONDS,
            path=CODE_COOKIE_PATH,
            secure=urlsplit(_redirect_uri(request)).scheme == "https",
            httponly=True,
            samesite="strict",  # only the app's own page trades the code
        )
    response.delete_cookie(name, path=PATH)
    return response
