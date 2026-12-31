"""Builds the web app."""

import contextlib
from collections.abc import AsyncIterator

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware

from iamsupercb import __version__, paths
from iamsupercb.dicom.scp.service import ScpService
from iamsupercb.errors import CoreError, NoteError
from iamsupercb.fastapi import api
from iamsupercb.fastapi.api.notes import note_error
from iamsupercb.fastapi.auth.idp import IdentityProvider
from iamsupercb.fastapi.auth.settings import AuthSettings, load_auth_settings
from iamsupercb.fastapi.limits import MAX_BODY_BYTES, MAX_ERRORS
from iamsupercb.fastapi.scp_host import host_scp
from iamsupercb.fastapi.settings import FastapiSettings, is_loopback, load_fastapi_settings
from iamsupercb.fastapi.spa import mount_spa
from iamsupercb.log import get_logger

#: Everything off: request addresses can carry sign-in codes and patient details, so none are
#: sent anywhere, whatever the environment says.
_NO_TELEMETRY = {
    "tracing": False,
    "metrics": False,
    "logs": False,
    "operation_spans": False,
    "auto_configure": False,
}

logger = get_logger(__name__)


def _invalid_request(request: Request, error: RequestValidationError) -> JSONResponse:
    """A `422` that never repeats what was sent, which may be a password or a token."""
    detail = [
        {"loc": list(item["loc"]), "msg": item["msg"], "type": item["type"]}
        for item in error.errors()[:MAX_ERRORS]
    ]
    return JSONResponse({"detail": detail}, status_code=422)


def _server_fault(request: Request, error: CoreError) -> JSONResponse:
    """A failure of the server's own data: logged in full, answered without detail."""
    logger.error("%s", error)
    return JSONResponse({"detail": "The server can't use its data."}, status_code=500)


@contextlib.asynccontextmanager
async def _lifespan(app: FastAPI) -> AsyncIterator[None]:
    """What runs beside the web app."""
    async with host_scp(app.state.scp):
        yield


def create_app(
    settings: FastapiSettings | None = None, auth: AuthSettings | None = None
) -> FastAPI:
    """The web app of the chosen app."""
    name = paths.app_name()
    settings = settings or load_fastapi_settings()
    loopback = is_loopback(settings.host)
    app = FastAPI(
        title=name,
        version=__version__,
        # These pages need no sign-in and load scripts from a CDN.
        docs_url="/docs" if loopback else None,
        redoc_url="/redoc" if loopback else None,
        max_body_size=MAX_BODY_BYTES,
        telemetry=_NO_TELEMETRY,
        lifespan=_lifespan,
    )
    if loopback:
        # Refuses another site's page that reaches this machine by rebinding its name in DNS.
        host = f"[{settings.host}]" if ":" in settings.host else settings.host
        app.add_middleware(
            TrustedHostMiddleware,
            allowed_hosts=["localhost", "127.0.0.1", "[::1]", host],
            www_redirect=False,
        )
    app.state.settings = settings
    app.state.scp = ScpService()
    app.state.idp = IdentityProvider(name, auth or load_auth_settings())
    app.add_exception_handler(RequestValidationError, _invalid_request)
    app.add_exception_handler(CoreError, _server_fault)
    app.add_exception_handler(NoteError, note_error)
    app.include_router(api.router, prefix="/api")
    mount_spa(app, settings.spa_dist_dir)  # last, as it takes every address left
    return app
