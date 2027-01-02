"""What an app holds and where, for the Workbench."""

import os
from typing import Any

from iamsupercb import config, paths, profiles
from iamsupercb.errors import CoreError


def _scope(scope: paths.Scope) -> dict[str, Any]:
    """One scope's folders and the names of its documents."""
    dirs = paths.scope_dirs(scope)
    return {
        "config_dir": str(dirs.config),
        "ephemeral_dir": str(dirs.ephemeral),
        "documents": [
            {"name": name, "file": str(config.config_path(name, scope))}
            for name in config.config_names(scope)
            if not (scope is paths.CORE and config.is_reserved(name))
        ],
    }


def _server() -> dict[str, Any]:
    """Where the web server would listen, or why that can't be said."""
    from iamsupercb.fastapi.settings import peek_fastapi_settings

    try:
        settings = peek_fastapi_settings()
    except CoreError as error:
        return {"error": str(error)}
    certificate = settings.tls_certfile
    return {
        "host": settings.host,
        "port": settings.port,
        "tls_certfile": os.path.abspath(certificate) if certificate else "",
        "error": None,
    }


def _dicom_scp() -> dict[str, Any]:
    """Where the DICOM listener would listen and for whom, or why that can't be said."""
    from iamsupercb.dicom.scp.settings import peek_scp_settings

    try:
        settings = peek_scp_settings()
    except CoreError as error:
        return {"error": str(error)}
    return {
        "enabled": settings.enabled,
        "host": settings.host,
        "port": settings.port,
        "tls": bool(settings.tls_certfile),
        "ae_titles": [
            {"ae_title": title, "profile": entry.profile}
            for title, entry in settings.ae_titles.items()
        ],
        "error": None,
    }


def overview() -> dict[str, Any]:
    """The chosen app's folders and document names. Nothing is made or written, and the only
    documents read are the web server's and the DICOM listener's settings."""
    with paths.looking():
        return {
            "app": paths.app_name(),
            "server": _server(),
            "dicom_scp": _dicom_scp(),
            "core": _scope(paths.CORE),
            "profiles": [{"name": name, **_scope(name)} for name in profiles.profile_names()],
        }
