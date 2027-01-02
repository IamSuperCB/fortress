"""Where the apps keep their data."""

import contextlib
import os
import re
from collections.abc import Iterator
from contextvars import ContextVar
from pathlib import Path
from typing import NamedTuple

from iamsupercb.errors import ProfileError, StorageError
from iamsupercb.permissions import make_private_dirs

VENDOR = "iamsupercb"
DEFAULT_PROFILE = "default"
#: Apps that several people use, where one user is not the owner of everything.
MULTI_USER_APPS = frozenset({"multitude"})


class _Core:
    """The scope of what an app has once, whatever the profile."""


CORE = _Core()

#: `CORE`, a profile's name, or None for the active profile.
type Scope = str | _Core | None

_NAME = re.compile(r"[A-Za-z0-9_-]+")

_app: str | None = None
_profile = DEFAULT_PROFILE
#: The app folder whose layout has been made, so that it is made once.
_made: Path | None = None
#: Set while someone only asks where things are (see `looking`).
_looking: ContextVar[bool] = ContextVar("looking", default=False)


class Dirs(NamedTuple):
    """The two folders of a scope."""

    config: Path
    ephemeral: Path


def is_name(name: str) -> bool:
    """Whether `name` may name an app, a profile or a document."""
    return _NAME.fullmatch(name) is not None


def check_name(name: str) -> str:
    """Return `name` if it may be used as a name."""
    if not is_name(name):
        raise ProfileError(f"{name!r} is not a valid name: use letters, digits, _ and -")
    return name


def find_folder(parent: Path, name: str) -> str | None:
    """The spelling of the folder in `parent` that is called `name` in any case."""
    try:
        folders = sorted(entry.name for entry in parent.iterdir() if entry.is_dir())
    except FileNotFoundError:
        return None
    if name in folders:
        return name
    return next((folder for folder in folders if folder.lower() == name.lower()), None)


def base_dir() -> Path:
    """The folder that holds every app's data."""
    chosen = Path(os.environ.get("XDG_DATA_HOME", ""))
    return chosen if chosen.is_absolute() else Path.home() / ".local" / "share"


def _folder_of(name: str) -> Path:
    """The folder of an app, whether or not it is there."""
    return base_dir() / VENDOR / name


def _uncreatable(name: str, error: OSError) -> StorageError:
    """What to say when an app's folders can't be made."""
    return StorageError(f"the data folder of {name} could not be created: {error.strerror}")


def use_app(name: str) -> None:
    """Choose whose data this process uses. Its folders are made when first asked for, so that a
    command that does nothing, as one asking for help, makes none."""
    global _app, _profile, _made
    check_name(name)
    try:
        default = find_folder(_folder_of(name) / "profiles", DEFAULT_PROFILE) or DEFAULT_PROFILE
    except OSError as error:
        raise _uncreatable(name, error) from error
    _app, _profile, _made = name, default, None


def app_name() -> str:
    """The app chosen with `use_app`."""
    if _app is None:
        raise RuntimeError("no app is chosen: call paths.use_app(name) first")
    return _app


@contextlib.contextmanager
def looking() -> Iterator[None]:
    """Within this, asking where things are makes no folder, so some of them may not be there."""
    before = _looking.set(True)
    try:
        yield
    finally:
        _looking.reset(before)


def app_root() -> Path:
    """The folder of the chosen app, with the core's and the default profile's folders in it."""
    global _made
    root = _folder_of(app_name())
    if _made != root and not _looking.get():
        profiles = root / "profiles"
        try:
            default = find_folder(profiles, DEFAULT_PROFILE) or DEFAULT_PROFILE
            for folder in (root / "core", profiles / default):
                make_private_dirs(folder / "config")
                make_private_dirs(folder / "ephemeral")
        except OSError as error:
            raise _uncreatable(app_name(), error) from error
        _made = root
    return root


def find_profile(name: str) -> str | None:
    """The spelling of an existing profile's folder. Nothing is made in order to look."""
    return find_folder(_folder_of(app_name()) / "profiles", name)


def profiles_root() -> Path:
    """The folder that holds the profiles."""
    return app_root() / "profiles"


def core_dirs() -> Dirs:
    """The folders of the core scope."""
    core = app_root() / "core"
    return Dirs(core / "config", core / "ephemeral")


def profile_dirs(name: str) -> Dirs:
    """The folders of a profile."""
    check_name(name)
    root = profiles_root()
    folder = root / (find_folder(root, name) or name)
    return Dirs(folder / "config", folder / "ephemeral")


def scope_dirs(scope: Scope = None) -> Dirs:
    """The folders of a scope."""
    if isinstance(scope, _Core):
        return core_dirs()
    return profile_dirs(_profile if scope is None else scope)


def config_dir(scope: Scope = None) -> Path:
    """The folder of a scope's config documents."""
    return scope_dirs(scope).config


def ephemeral_dir(scope: Scope = None) -> Path:
    """The folder of a scope's working data."""
    return scope_dirs(scope).ephemeral


def active_profile() -> str:
    """The profile used when none is named."""
    return _profile


def use_profile(name: str) -> None:
    """Make a profile the active one."""
    global _profile
    _profile = check_name(name)
