"""Files and folders that only their owner can read."""

import contextlib
import os
import stat
import tempfile
from collections.abc import Iterator
from pathlib import Path

from iamsupercb.errors import StorageError
from iamsupercb.log import get_logger

logger = get_logger(__name__)


def restrict_to_owner(path: Path, is_dir: bool = False) -> bool:
    """Make a path private to its owner, and say whether that took effect."""
    try:
        os.chmod(path, 0o700 if is_dir else 0o600)
        mode = stat.S_IMODE(os.stat(path).st_mode)
    except OSError as error:
        logger.warning("could not restrict %s to its owner: %s", path.name, error.strerror)
        return False
    # Some filesystems, such as a Windows drive under WSL, accept chmod and ignore it.
    if mode & 0o077:
        logger.warning("could not restrict %s to its owner: the filesystem ignores it", path.name)
        return False
    return True


def make_private_dirs(path: Path, within: Path | None = None) -> None:
    """Create a folder and its missing parents, private to their owner. Neither `within` nor what
    is above it is made: with it gone, this fails."""
    chain = [path, *path.parents]
    if within is not None:
        chain = chain[: chain.index(within)]
    missing = [folder for folder in chain if not folder.exists()]
    for folder in reversed(missing):
        folder.mkdir(mode=0o700, exist_ok=True)
        restrict_to_owner(folder, is_dir=True)
    path.mkdir(exist_ok=True)  # raises if a file is in the way
    restrict_to_owner(path, is_dir=True)


def create_private_file(path: Path, data: bytes) -> None:
    """Write a new file private to its owner, never replacing one."""
    try:
        handle = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        raise StorageError(f"{path.name} exists already, so it was not replaced") from None
    except OSError as error:
        raise StorageError(f"{path.name} could not be written: {error.strerror}") from error
    written = False
    try:
        with os.fdopen(handle, "wb") as file:
            if not restrict_to_owner(path):
                raise StorageError(
                    f"{path.name} was not written: it can't be made private to its owner here"
                )
            file.write(data)
            file.flush()
            os.fsync(file.fileno())
        written = True
    except OSError as error:
        raise StorageError(f"{path.name} could not be written: {error.strerror}") from error
    finally:
        if not written:  # half a file is of no use, and would stand in the way of another try
            with contextlib.suppress(OSError):
                path.unlink()


@contextlib.contextmanager
def staged(path: Path, content: str | bytes, *, must_be_private: bool = True) -> Iterator[Path]:
    """A temporary file holding `content` beside `path`, for the caller to move into place."""
    data = content.encode() if isinstance(content, str) else content
    temp: Path | None = None
    try:
        try:
            handle, name = tempfile.mkstemp(prefix=".", suffix=".tmp", dir=path.parent)
            temp = Path(name)
            with os.fdopen(handle, "wb") as file:
                # Restrict first, so the content is never readable by anyone else.
                if not restrict_to_owner(temp) and must_be_private:
                    raise StorageError(
                        f"{path.name} was not written: it can't be made private to its owner here"
                    )
                file.write(data)
                file.flush()
                os.fsync(file.fileno())
        except OSError as error:
            raise StorageError(f"{path.name} could not be written: {error.strerror}") from error
        yield temp
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)
