"""Serving the build of the web UI."""

import os
from pathlib import Path

from fastapi import FastAPI
from starlette.exceptions import HTTPException
from starlette.responses import Response
from starlette.staticfiles import StaticFiles
from starlette.types import Scope

from iamsupercb.log import get_logger

#: Only the app's own scripts run, since the tokens sit in the browser's storage, and nothing is
#: fetched from elsewhere, so a picture in a note can't report who opened it. Styles may be inline,
#: which editors and diagrams need.
CONTENT_SECURITY_POLICY = (
    "default-src 'self'; "
    "script-src 'self'; "
    "style-src 'self' 'unsafe-inline'; "
    "img-src 'self' blob: data:; "
    "font-src 'self' data:; "
    "object-src 'none'; "
    "base-uri 'none'; "
    "form-action 'self'; "
    "frame-ancestors 'none'"
)
#: Addresses that are never the UI's, so an unknown one stays a `404`.
_NOT_THE_UI = frozenset({"api", "docs", "redoc"})
_A_YEAR = 365 * 24 * 60 * 60

logger = get_logger(__name__)


def default_dist_dir() -> Path | None:
    """The `react/dist` of this repository, if the package runs from its source there."""
    # `<repository>/python/src/iamsupercb/fastapi/spa/__init__.py`. An installed package is
    # elsewhere, and a `react` folder above it is another project's.
    above = Path(__file__).resolve().parents
    if len(above) > 5 and (above[3].name, above[4].name) == ("src", "python"):
        repository = above[5]
        if (repository / "react" / "package.json").is_file():
            return repository / "react" / "dist"
    return None


def resolve_dist_dir(setting: str) -> Path | None:
    """Where the build should be: the folder that is set, or the repository's."""
    return Path(setting).expanduser().resolve() if setting else default_dist_dir()


class SPAStaticFiles(StaticFiles):
    """The files of a single-page app, whose own addresses all lead to its page."""

    def __init__(self, directory: Path) -> None:
        super().__init__(directory=directory, html=True)
        self._assets = directory.resolve() / "assets"

    async def get_response(self, path: str, scope: Scope) -> Response:
        """A file, or the page for an address the app handles itself."""
        try:
            return await super().get_response(path, scope)
        except HTTPException as error:
            ui_address = path.split("/")[0] not in _NOT_THE_UI and not Path(path).suffix
            if error.status_code != 404 or not ui_address:
                raise
            return await super().get_response("index.html", scope)

    def file_response(
        self,
        full_path: str | os.PathLike[str],
        stat_result: os.stat_result,
        scope: Scope,
        status_code: int = 200,
    ) -> Response:
        """A file with the headers that suit it."""
        response = super().file_response(full_path, stat_result, scope, status_code)
        file = Path(full_path)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        if file.suffix == ".html":
            # Ask every time: a new build has a new page.
            response.headers["Cache-Control"] = "no-cache"
            response.headers["Content-Security-Policy"] = CONTENT_SECURITY_POLICY
        elif file.is_relative_to(self._assets):
            # Named after their content, so a changed file has a new name.
            response.headers["Cache-Control"] = f"public, max-age={_A_YEAR}, immutable"
        return response


def mount_spa(app: FastAPI, setting: str) -> None:
    """Serve the web UI at `/`, if there is a build of it."""
    directory = resolve_dist_dir(setting)
    if directory is None or not (directory / "index.html").is_file():
        logger.info("No web UI at %s: serving the API only", directory or "react/dist")
        return
    app.mount("/", SPAStaticFiles(directory), name="ui")
