"""The config documents whose shape the app knows."""

from collections.abc import Callable
from typing import Any

from iamsupercb import config, paths
from iamsupercb.errors import ConfigInvalidError

#: The Pydantic model of each known document, by (whether it is core, name). Each value returns the
#: class, so a model's module is loaded only when its document is used.
MODELS: dict[tuple[bool, str], Callable[[], Any]] = {}


def check_document(name: str, value: dict[str, Any], scope: paths.Scope = None) -> Any:
    """The document as its model, or None if it has none; a value that doesn't fit is refused."""
    document = config.config_path(name, scope).stem
    load = MODELS.get((scope is paths.CORE, document))
    if load is None:
        return None
    try:
        return load().model_validate(value)
    except ValueError as error:  # Pydantic's ValidationError
        # Name the fields and never their values. A rule about the whole document has no
        # field, and its message is written by the model.
        problems = sorted(
            {".".join(map(str, item["loc"])) or item["msg"] for item in error.errors()}
        )
        raise ConfigInvalidError(
            f"config document {document} is invalid: {', '.join(problems)}"
        ) from None


def shown_document(name: str, scope: paths.Scope = None) -> dict[str, Any]:
    """A document fit to show, with its secrets replaced."""
    value = config.load_config(name, scope)
    model = check_document(name, value, scope)
    if model is not None:
        # The model's own view of what the file holds keeps the types that mark secrets.
        value = model.model_dump(exclude_unset=True)
    return config.redact_sensitive_values(value)
