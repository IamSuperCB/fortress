"""`/api/core/config`: the core documents."""

from typing import Any

from fastapi import APIRouter

from iamsupercb import paths
from iamsupercb.fastapi.api.documents import list_documents, read_document

router = APIRouter()


@router.get("")
def names() -> dict[str, list[str]]:
    """The core documents."""
    return list_documents(paths.CORE)


@router.get("/{name}")
def document(name: str) -> dict[str, Any]:
    """One core document."""
    return read_document(name, paths.CORE)
