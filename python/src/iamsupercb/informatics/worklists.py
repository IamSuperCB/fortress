"""A user's worklists: named lists of studies, kept in the profile's working data.

One file per user, `<profile>/ephemeral/informatics/worklists/<sha256 of the owner>.json`, private to
the server's account: it holds patient identifiers. The owner is whatever the caller passes (the
API passes the signed-in subject), and every operation reaches that owner's file only. Deleting or
resetting the profile removes the files; cloning it does not copy them.
"""

import contextlib
import hashlib
import uuid
from collections.abc import Iterator
from pathlib import Path

from pydantic import BaseModel, ValidationError

from iamsupercb.errors import CoreError
from iamsupercb.informatics import _store
from iamsupercb.informatics._store import MAX_NAME_LENGTH

MAX_WORKLISTS = 100
MAX_STUDIES = 1000  # in one worklist


class WorklistError(CoreError):
    """A worklist request that cannot be done; the message says why."""


class WorklistNotFoundError(WorklistError):
    """The owner has no such worklist, or it has no such study."""


class WorklistExistsError(WorklistError):
    """The owner already has a worklist of that name."""


class WorklistStorageError(WorklistError):
    """A user's file is damaged, or can't be moved, read or saved: nothing the caller can put
    right."""


class Study(BaseModel):
    """One study to open: what a launch asks for.

    A blank integration id or PACS user stays None and is filled when the study is launched,
    from the settings and with the name signed in with.
    """

    id: str
    patient_id: str | None = None
    mrn_integration_id: str | None = None
    accession_number: str | None = None
    acc_no_integration_id: str | None = None
    user_id: str | None = None


class Worklist(BaseModel):
    """A named list of studies, in the order they were added."""

    id: str
    name: str
    studies: list[Study] = []


class _Document(BaseModel):
    """What one user's file holds."""

    owner: str
    worklists: list[Worklist] = []


def _directory(profile: str | None) -> Path:
    try:
        return _store.directory("worklists", profile)
    except OSError as error:
        raise WorklistStorageError(
            f"Could not move your worklists here: {error.strerror}"
        ) from None


def _file(owner: str, profile: str | None) -> Path:
    # A subject holds characters no file name may (`os:ann`), so the name is its digest.
    return _directory(profile) / f"{hashlib.sha256(owner.encode()).hexdigest()}.json"


def _read(owner: str, profile: str | None) -> list[Worklist]:
    path = _file(owner, profile)
    try:
        data = path.read_bytes()
    except FileNotFoundError:
        return []
    except OSError as error:
        raise WorklistStorageError(f"Could not read your worklists: {error.strerror}") from None
    try:
        return _Document.model_validate_json(data).worklists
    except ValidationError:  # its text would quote identifiers, so it is not passed on
        raise WorklistStorageError(
            f"Could not read your worklists: the file {path.name} is damaged."
        ) from None


@contextlib.contextmanager
def _changing(owner: str, profile: str | None) -> Iterator[list[Worklist]]:
    """Give the owner's lists to change and save them, so that no other change is lost.

    Nothing is saved if the block raises; a damaged file raises before it could be replaced.
    """
    try:
        with _store.changing(_directory(profile)):
            worklists = _read(owner, profile)
            yield worklists
            document = _Document(owner=owner, worklists=worklists)
            _store.write_private(_file(owner, profile), document.model_dump_json(indent=2))
    except OSError as error:
        raise WorklistStorageError(f"Could not save your worklists: {error.strerror}") from None


def _find(worklists: list[Worklist], worklist_id: str) -> Worklist:
    for worklist in worklists:
        if worklist.id == worklist_id:
            return worklist
    raise WorklistNotFoundError("No such worklist.")


def _name(name: str) -> str:
    cleaned = name.strip()
    if not cleaned or len(cleaned) > MAX_NAME_LENGTH:
        raise WorklistError(f"name: give 1 to {MAX_NAME_LENGTH} characters.")
    if _store.has_control_characters(cleaned):
        raise WorklistError("name: must not contain control characters.")
    return cleaned


def list_worklists(owner: str, profile: str | None = None) -> list[Worklist]:
    """The owner's worklists, in the order they were created.

    Raises:
        WorklistError: If the owner's file cannot be read.
    """
    return _read(owner, profile)


def create_worklist(owner: str, name: str, profile: str | None = None) -> Worklist:
    """Create an empty worklist.

    Raises:
        WorklistExistsError: If the owner has one of that name (ignoring case).
        WorklistError: For a blank or unusable name, or too many worklists.
    """
    name = _name(name)
    with _changing(owner, profile) as worklists:
        if any(existing.name.casefold() == name.casefold() for existing in worklists):
            raise WorklistExistsError(f"You already have a worklist named {name!r}.")
        if len(worklists) >= MAX_WORKLISTS:
            raise WorklistError(f"You can have at most {MAX_WORKLISTS} worklists.")
        worklist = Worklist(id=uuid.uuid4().hex, name=name)
        worklists.append(worklist)
    return worklist


def delete_worklist(owner: str, worklist_id: str, profile: str | None = None) -> None:
    """Delete a worklist and its studies.

    Raises:
        WorklistNotFoundError: If the owner has no such worklist.
    """
    with _changing(owner, profile) as worklists:
        worklists.remove(_find(worklists, worklist_id))


def add_study(
    owner: str,
    worklist_id: str,
    profile: str | None = None,
    *,
    patient_id: str | None = None,
    mrn_integration_id: str | None = None,
    accession_number: str | None = None,
    acc_no_integration_id: str | None = None,
    user_id: str | None = None,
) -> Study:
    """Add a study at the end of a worklist. It needs a patient or an accession.

    Raises:
        WorklistNotFoundError: If the owner has no such worklist.
        WorklistError: For values a launch could not use, or a full worklist.
    """
    study = Study(
        id=uuid.uuid4().hex,
        patient_id=_store.identifier("patient_id", patient_id, WorklistError),
        mrn_integration_id=_store.identifier(
            "mrn_integration_id", mrn_integration_id, WorklistError
        ),
        accession_number=_store.identifier("accession_number", accession_number, WorklistError),
        acc_no_integration_id=_store.identifier(
            "acc_no_integration_id", acc_no_integration_id, WorklistError
        ),
        user_id=_store.identifier("user_id", user_id, WorklistError),
    )
    if not (study.patient_id or study.accession_number):
        raise WorklistError("Give a patient_id or an accession_number.")
    with _changing(owner, profile) as worklists:
        worklist = _find(worklists, worklist_id)
        if len(worklist.studies) >= MAX_STUDIES:
            raise WorklistError(f"A worklist holds at most {MAX_STUDIES} studies.")
        worklist.studies.append(study)
    return study


def remove_study(owner: str, worklist_id: str, study_id: str, profile: str | None = None) -> None:
    """Remove a study from a worklist.

    Raises:
        WorklistNotFoundError: If the owner has no such worklist, or it has no such study.
    """
    with _changing(owner, profile) as worklists:
        worklist = _find(worklists, worklist_id)
        kept = [study for study in worklist.studies if study.id != study_id]
        if len(kept) == len(worklist.studies):
            raise WorklistNotFoundError("No such study in this worklist.")
        worklist.studies = kept
