"""Named profiles, each with its own settings and working data."""

import contextlib
import shutil
from collections.abc import Iterator

from iamsupercb import config, paths
from iamsupercb.errors import ProfileError, StorageError
from iamsupercb.locks import locked
from iamsupercb.permissions import make_private_dirs, restrict_to_owner

#: Held while a profile is made, so that no two can differ only in case.
LOCK_NAME = "profiles.lock"


def profile_names() -> list[str]:
    """Every profile, spelled as its folder is, and the default one, which always is."""
    try:
        names = [
            entry.name
            for entry in paths.profiles_root().iterdir()
            if entry.is_dir() and paths.is_name(entry.name)
        ]
    except FileNotFoundError:  # only while `paths.looking`, before any folder was made
        names = []
    except OSError as error:
        raise StorageError(f"the profiles can't be listed: {error.strerror}") from error
    if not any(name.lower() == paths.DEFAULT_PROFILE for name in names):
        names.append(paths.DEFAULT_PROFILE)
    return sorted(names, key=str.lower)


def current_profile() -> str:
    """The active profile."""
    return paths.active_profile()


def resolve(name: str) -> str:
    """The folder spelling of an existing profile."""
    paths.check_name(name)
    found = paths.find_profile(name)
    if found is not None:
        return found
    if name.lower() == paths.DEFAULT_PROFILE:
        return paths.DEFAULT_PROFILE
    raise ProfileError(f"there is no profile named {name}: see `{paths.app_name()} profile list`")


def set_profile(name: str) -> None:
    """Make an existing profile the active one."""
    paths.use_profile(resolve(name))


@contextlib.contextmanager
def _adding() -> Iterator[None]:
    """Alone among the processes that make a profile."""
    folder = paths.core_dirs().ephemeral
    with contextlib.ExitStack() as held:
        # Only the taking: a failure inside the block is not the lock's.
        try:
            make_private_dirs(folder)
            held.enter_context(locked(folder / LOCK_NAME))
        except OSError as error:
            raise StorageError(f"the profiles can't be locked: {error.strerror}") from None
        yield


def create_profile(name: str) -> str:
    """Make an empty profile and return its name."""
    paths.check_name(name)
    if name.lower() == paths.DEFAULT_PROFILE:
        raise ProfileError("the default profile exists already")
    root = paths.profiles_root()
    exists = ProfileError(f"a profile named {name} exists already")
    folder = root / name
    with _adding():
        if paths.find_folder(root, name) is not None:
            raise exists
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


def check_removable(name: str, *, delete: bool) -> str:
    """The folder name of a profile that may be deleted, or reset if `delete` is false."""
    found = resolve(name)
    if delete and found.lower() == paths.DEFAULT_PROFILE:
        raise ProfileError("the default profile can't be deleted")
    action = "deleted" if delete else "reset"
    if found.lower() == paths.active_profile().lower():
        raise ProfileError(
            f"profile {found} is in use, so it can't be {action}: name another with --profile"
        )
    if (paths.profiles_root() / found).is_symlink():
        raise ProfileError(f"profile {found} is a link, so it can't be {action}: do it by hand")
    if delete:
        _check_unserved(found)
    return found


def _check_unserved(name: str) -> None:
    """Refuse a profile whose archive the DICOM listener serves."""
    from iamsupercb.dicom.scp.settings import titles_serving

    titles = titles_serving(name)
    if titles:
        raise ProfileError(
            f"profile {name} is served by the DICOM SCP as {', '.join(titles)}: remove that "
            "from the core document dicom_scp first"
        )


def delete_profile(name: str) -> None:
    """Remove a profile and everything in it."""
    from iamsupercb.dicom.scp.settings import scp_lock

    found = check_removable(name, delete=True)
    # Held, so that no AE title can be given to the profile as it goes.
    with scp_lock():
        _check_unserved(found)
        try:
            shutil.rmtree(paths.profiles_root() / found)
        except OSError as error:
            raise StorageError(f"profile {found} could not be deleted: {error.strerror}") from error


def reset_profile(name: str) -> None:
    """Remove everything in a profile and keep the profile."""
    found = check_removable(name, delete=False)
    folder = paths.profiles_root() / found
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
