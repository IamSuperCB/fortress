"""JSON config documents, one file each, in a scope's config folder."""

import fcntl
import json
import logging
import os
import re
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any
from urllib.parse import unquote

from iamsupercb import paths
from iamsupercb.errors import ConfigInvalidError, ConfigNotFoundError, ProfileError, StorageError
from iamsupercb.permissions import make_private_dirs, staged

#: Core documents that only their own code writes.
RESERVED_NAMES = frozenset({"fastapi_auth", "fastapi_keys"})
REDACTED = "<redacted>"

_SENSITIVE_WORDS = (
    "apikey",
    "authorization",
    "credential",
    "passfile",
    "passphrase",
    "passwd",
    "password",
    "private",
    "secret",
    "token",
)
# Query parameters that carry a secret under a name too short to match by part of a word.
_SENSITIVE_PARAMETERS = frozenset({"auth", "code", "key", "pwd", "sig", "signature"})
_URL_PASSWORD = re.compile(r"(://[^\s/?#:@]*:)[^\s/]*(?=@)")
_PARAMETER_NAME = re.compile(r"[?&;#]([^=&?#;\s]+)=")
_PARAMETER_END = re.compile(r"[&#\s]")


def _normalize(name: str) -> str:
    """The one spelling of a document's name."""
    if not paths.is_name(name):
        raise ConfigInvalidError(
            f"{name!r} is not a valid config name: use letters, digits, _ and -"
        )
    return name.lower()


def is_reserved(name: str) -> bool:
    """Whether a core document is off limits to config commands."""
    return name.lower() in RESERVED_NAMES


def config_path(name: str, scope: paths.Scope = None) -> Path:
    """The file of a document."""
    return paths.config_dir(scope) / f"{_normalize(name)}.json"


def config_names(scope: paths.Scope = None) -> list[str]:
    """The names of a scope's documents."""
    return sorted(
        file.stem
        for file in paths.config_dir(scope).glob("*.json")
        if file.is_file() and paths.is_name(file.stem) and file.stem == file.stem.lower()
    )


def load_config(name: str, scope: paths.Scope = None) -> dict[str, Any]:
    """Read a document."""
    path = config_path(name, scope)
    document = f"config document {path.stem}"
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
        # Python reads half a character, such as `\ud800`, that it then can't write anywhere.
        json.dumps(value, ensure_ascii=False).encode()
    except FileNotFoundError:
        raise ConfigNotFoundError(f"there is no {document}") from None
    except OSError as error:
        raise ConfigInvalidError(f"{document} can't be read: {error.strerror}") from None
    # `from None`: these errors carry the document's text, which may hold secrets.
    except json.JSONDecodeError as error:
        raise ConfigInvalidError(f"{document} is not JSON (line {error.lineno})") from None
    # Not UTF-8, a number too long to read, half a character or nesting too deep.
    except (ValueError, RecursionError):
        raise ConfigInvalidError(f"{document} is not JSON") from None
    if not isinstance(value, dict):
        raise ConfigInvalidError(f"{document} is not a JSON object")
    return value


def _encode(document: str, value: object) -> bytes:
    """A document as the bytes of its file."""
    if not isinstance(value, dict):
        raise ConfigInvalidError(f"config document {document} must be a JSON object")
    try:
        text = json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False)
        return f"{text}\n".encode()
    except (TypeError, ValueError, RecursionError):
        raise ConfigInvalidError(
            f"config document {document} holds a value JSON can't store"
        ) from None


def _prepare_folder(path: Path, scope: paths.Scope) -> None:
    """Make the folder a document goes in, without bringing a profile into being."""
    folder = path.parent
    if scope is not paths.CORE and not folder.parent.is_dir():
        raise ProfileError(f"there is no profile named {folder.parent.name}")
    try:
        make_private_dirs(folder)
    except OSError as error:
        raise StorageError(
            f"the folder of {path.name} could not be made: {error.strerror}"
        ) from error


def save_config(name: str, value: dict[str, Any], scope: paths.Scope = None) -> None:
    """Write a document, replacing it whole."""
    path = config_path(name, scope)
    data = _encode(path.stem, value)
    _prepare_folder(path, scope)
    with staged(path, data) as temp:
        try:
            temp.replace(path)
        except OSError as error:
            raise StorageError(f"{path.name} could not be written: {error.strerror}") from error


def _create(temp: Path, path: Path) -> bool:
    """Put `temp` at `path` unless a document is there already."""
    try:
        os.link(temp, path)
    except FileExistsError:
        return False
    except OSError:
        return _create_without_links(temp, path)
    return True


def _create_without_links(temp: Path, path: Path) -> bool:
    """`_create` for a filesystem without hard links, taking turns by locking the folder."""
    folder = os.open(path.parent, os.O_RDONLY)
    try:
        fcntl.flock(folder, fcntl.LOCK_EX)
        if os.path.lexists(path):
            return False
        os.replace(temp, path)
        return True
    finally:
        os.close(folder)


def load_or_seed_config(
    name: str,
    default_factory: Callable[[], dict[str, Any]],
    logger: logging.Logger,
    scope: paths.Scope = None,
) -> dict[str, Any]:
    """Read a document, first creating it from `default_factory` if it is missing."""
    try:
        return load_config(name, scope)
    except ConfigNotFoundError:
        pass
    path = config_path(name, scope)
    data = _encode(path.stem, default_factory())
    _prepare_folder(path, scope)
    with staged(path, data) as temp:
        try:
            created = _create(temp, path)
        except OSError as error:
            raise StorageError(f"{path.name} could not be written: {error.strerror}") from error
    if created:
        logger.info("created config document %s", path.stem)
    # Read it back: if another process created it first, theirs is the document.
    return load_config(name, scope)


def _is_sensitive(key: str) -> bool:
    """Whether a name says its value is a secret."""
    flat = key.lower().replace("_", "").replace("-", "")
    return any(word in flat for word in _SENSITIVE_WORDS)


def _scrub_parameters(text: str) -> str:
    """Text with the values of sensitive query parameters replaced."""
    # A loop over the names, so that any number of parameters costs no recursion.
    pieces = []
    done = 0
    for found in _PARAMETER_NAME.finditer(text):
        if found.start() < done:  # inside a value that was just replaced
            continue
        name = unquote(found[1])
        if _is_sensitive(name) or name.lower() in _SENSITIVE_PARAMETERS:
            end = _PARAMETER_END.search(text, found.end())
            pieces.append(text[done : found.end()] + REDACTED)
            done = end.start() if end else len(text)
    pieces.append(text[done:])
    return "".join(pieces)


def _scrub(text: str) -> str:
    """Text fit to show: secrets written into a URL are replaced."""
    return _scrub_parameters(_URL_PASSWORD.sub(rf"\1{REDACTED}", text))


def redact_sensitive_values(value: Any) -> Any:
    """A copy of `value` fit to show, with secrets known by name or by type replaced."""
    if hasattr(value, "get_secret_value"):  # Pydantic's SecretStr, SecretBytes and Secret
        return REDACTED
    if hasattr(value, "model_dump"):  # a Pydantic model
        return redact_sensitive_values(value.model_dump())
    if isinstance(value, Mapping):
        return {
            key: REDACTED if _is_sensitive(str(key)) else redact_sensitive_values(item)
            for key, item in value.items()
        }
    if isinstance(value, list | tuple | set | frozenset):
        return [redact_sensitive_values(item) for item in value]
    if isinstance(value, str):
        return _scrub(value)
    return value
