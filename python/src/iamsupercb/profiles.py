"""Named profiles, each with its own settings and working data."""

import shutil
from pathlib import Path

from iamsupercb import config, paths
from iamsupercb.errors import ProfileError, StorageError
from iamsupercb.permissions import restrict_to_owner


def profile_names() -> list[str]:
    """Every profile, spelled as its folder is."""
    return sorted(
        (
            entry.name
            for entry in paths.profiles_root().iterdir()
            if entry.is_dir() and paths.is_name(entry.name)
        ),
        key=str.lower,
    )


def current_profile() -> str:
    """The active profile."""
    return paths.active_profile()


def resolve(name: str) -> str:
    """The folder spelling of an existing profile."""
    paths.check_name(name)
    found = paths.find_folder(paths.profiles_root(), name)
    if found is not None:
        return found
    if name.lower() == paths.DEFAULT_PROFILE:
        return paths.DEFAULT_PROFILE
    raise ProfileError(f"there is no profile named {name}: see `{paths.app_name()} profile list`")


def set_profile(name: str) -> None:
    """Make an existing profile the active one."""
    paths.use_profile(resolve(name))


def create_profile(name: str) -> str:
    """Make an empty profile and return its name."""
    paths.check_name(name)
    if name.lower() == paths.DEFAULT_PROFILE:
        raise ProfileError("the default profile exists already")
    root = paths.profiles_root()
    exists = ProfileError(f"a profile named {name} exists already")
    if paths.find_folder(root, name) is not None:
        raise exists
    folder = root / name
    try:
        folder.mkdir(mode=0o700)
    except FileExistsError:
        raise exists from None
    except OSError as error:
        raise StorageError(f"profile {name} could not be created: {error.strerror}") from error
    restrict_to_owner(folder, is_dir=True)
    return name


def clone_profile(source: str, new_name: str) -> str:
    """Make a profile with another's config documents, without its working data."""
    origin = resolve(source)
    created = create_profile(new_name)
    try:
        for document in config.config_names(origin):
            config.save_config(document, config.load_config(document, origin), scope=created)
    except BaseException:
        shutil.rmtree(paths.profiles_root() / created, ignore_errors=True)
        raise
    return created


def _removable(name: str, action: str) -> Path:
    """The folder of a profile whose contents may be removed."""
    if name.lower() == paths.active_profile().lower():
        raise ProfileError(f"profile {name} is in use, so it can't be {action}")
    folder = paths.profiles_root() / name
    if folder.is_symlink():
        raise ProfileError(f"profile {name} is a link, so it can't be {action}: do it by hand")
    return folder


def delete_profile(name: str) -> None:
    """Remove a profile and everything in it."""
    found = resolve(name)
    if found.lower() == paths.DEFAULT_PROFILE:
        raise ProfileError("the default profile can't be deleted")
    folder = _removable(found, "deleted")
    try:
        shutil.rmtree(folder)
    except OSError as error:
        raise StorageError(f"profile {found} could not be deleted: {error.strerror}") from error


def reset_profile(name: str) -> None:
    """Remove everything in a profile and keep the profile."""
    found = resolve(name)
    folder = _removable(found, "reset")
    if not folder.is_dir():
        return
    try:
        for entry in folder.iterdir():
            if entry.is_dir() and not entry.is_symlink():
                shutil.rmtree(entry)
            else:
                entry.unlink()
    except OSError as error:
        raise StorageError(f"profile {found} could not be reset: {error.strerror}") from error
