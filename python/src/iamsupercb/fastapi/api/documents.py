"""Reading a scope's config documents over the web."""

from typing import Any

from fastapi import HTTPException

from iamsupercb import config, documents, paths
from iamsupercb.errors import ConfigInvalidError, ConfigNotFoundError


def list_documents(scope: paths.Scope) -> dict[str, list[str]]:
    """The names of a scope's documents."""
    return {"names": config.config_names(scope)}


def read_document(name: str, scope: paths.Scope) -> dict[str, Any]:
    """One document, with its secrets replaced."""
    if not paths.is_name(name):
        raise HTTPException(422, "Invalid document name.")
    try:
        return documents.shown_document(name, scope)
    except ConfigNotFoundError:
        raise HTTPException(404, "No such document.") from None
    except ConfigInvalidError:
        raise HTTPException(422, "That document can't be read.") from None
