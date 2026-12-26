"""What an app holds and where, for the Workbench."""

from typing import Any

from iamsupercb import config, paths, profiles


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


def overview() -> dict[str, Any]:
    """The chosen app's folders and document names, creating nothing and opening no document."""
    return {
        "app": paths.app_name(),
        "core": _scope(paths.CORE),
        "profiles": [{"name": name, **_scope(name)} for name in profiles.profile_names()],
    }
