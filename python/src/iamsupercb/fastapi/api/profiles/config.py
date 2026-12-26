"""`/api/profiles/{profile}/config`: one profile's documents."""

from typing import Any

from fastapi import APIRouter

from iamsupercb.fastapi.api.documents import list_documents, read_document
from iamsupercb.fastapi.api.profiles.scope import Profile

router = APIRouter()


@router.get("")
def names(profile: Profile) -> dict[str, list[str]]:
    """The profile's documents."""
    return list_documents(profile)


@router.get("/{name}")
def document(profile: Profile, name: str) -> dict[str, Any]:
    """One of the profile's documents."""
    return read_document(name, profile)
