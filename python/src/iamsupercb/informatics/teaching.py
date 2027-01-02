"""Teaching files: named collections of cases, shared by everyone using the profile.

One file per teaching file, `<profile>/ephemeral/informatics/teaching/<id>.json`, private to the
server's account: a case holds patient identifiers. Everyone may read every teaching file; only
its owner (the `owner` the API passes, the signed-in subject) may change it. Whoever the caller
says may delete any, which the API says of the server's account, may remove another's whole.
Deleting or resetting the profile removes them; cloning it does not copy them.

A case is what a launch needs (a patient and/or an accession, not a PACS user: each reader launches
as themselves) and what makes it worth teaching from. The write-up is meant to be free of patient
details; nothing here can check that.
"""

import contextlib
import re
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

from pydantic import BaseModel, ValidationError

from iamsupercb.errors import CoreError
from iamsupercb.informatics import _store
from iamsupercb.informatics._store import MAX_NAME_LENGTH
from iamsupercb.log import get_logger

logger = get_logger(__name__)

MODALITIES = ("CT", "MR", "US", "XR", "MG", "NM", "PT", "RF", "XA", "Other")
BODY_REGIONS = (
    "Head",
    "Neck",
    "Spine",
    "Chest",
    "Heart",
    "Breast",
    "Abdomen",
    "Pelvis",
    "Upper limb",
    "Lower limb",
    "Whole body",
    "Other",
)
SUBSPECIALTIES = (
    "Neuro",
    "Head and neck",
    "Thoracic",
    "Cardiac",
    "Breast",
    "Abdominal",
    "Genitourinary",
    "Musculoskeletal",
    "Paediatric",
    "Nuclear medicine",
    "Interventional",
    "Emergency",
    "Other",
)
DIFFICULTIES = ("Basic", "Intermediate", "Advanced")
CONFIRMATIONS = ("Pathology", "Surgery", "Follow-up", "Imaging only", "Unconfirmed")
# The fields of a case that are picked from a list, and the lists.
CHOICES = {
    "modality": MODALITIES,
    "body_region": BODY_REGIONS,
    "subspecialty": SUBSPECIALTIES,
    "difficulty": DIFFICULTIES,
    "confirmed_by": CONFIRMATIONS,
}
TEXT_FIELDS = ("clinical_history", "findings", "differential", "teaching_points", "references")
IDENTIFIER_FIELDS = (
    "patient_id",
    "mrn_integration_id",
    "accession_number",
    "acc_no_integration_id",
)

MAX_FILES = 100  # in one profile
MAX_CASES = 500  # in one teaching file
MAX_TITLE_LENGTH = 200  # also the diagnosis
MAX_TEXT_LENGTH = 4000  # one part of the write-up
MAX_TAGS = 20
MAX_TAG_LENGTH = 50

_ID = re.compile(r"[0-9a-f]{32}")


class TeachingError(CoreError):
    """A teaching file request that cannot be done; the message says why."""


class TeachingNotFoundError(TeachingError):
    """There is no such teaching file, or it has no such case."""


class TeachingExistsError(TeachingError):
    """The profile already has a teaching file of that name."""


class TeachingForbiddenError(TeachingError):
    """Only the owner of a teaching file may change it."""


class TeachingStorageError(TeachingError):
    """A teaching file is damaged, or can't be moved, read or saved: nothing the caller can put
    right."""


class CaseFields(BaseModel):
    """What the author of a case says about it. A blank field is None."""

    title: str
    diagnosis: str | None = None
    modality: str | None = None
    body_region: str | None = None
    subspecialty: str | None = None
    difficulty: str | None = None
    tags: list[str] = []
    clinical_history: str | None = None
    findings: str | None = None
    differential: str | None = None
    teaching_points: str | None = None
    confirmed_by: str | None = None
    references: str | None = None
    patient_id: str | None = None
    mrn_integration_id: str | None = None
    accession_number: str | None = None
    acc_no_integration_id: str | None = None


class Case(CaseFields):
    """A case as it is kept."""

    id: str
    created: datetime
    updated: datetime


class TeachingFile(BaseModel):
    """A named collection of cases, in the order they were added."""

    id: str
    name: str
    owner: str  # who may change it: a sign-in identity, not for showing
    author: str  # the name they signed in with when they made it
    created: datetime
    cases: list[Case] = []


def _directory(profile: str | None) -> Path:
    try:
        return _store.directory("teaching", profile)
    except OSError as error:
        raise TeachingStorageError(
            f"Could not move the teaching files here: {error.strerror}"
        ) from None


def _path(file_id: str, profile: str | None) -> Path:
    # The id comes from a request: only what `create_file` makes may become a file name.
    if not _ID.fullmatch(file_id):
        raise TeachingNotFoundError("No such teaching file.")
    return _directory(profile) / f"{file_id}.json"


def _read(file_id: str, profile: str | None) -> TeachingFile:
    path = _path(file_id, profile)
    try:
        data = path.read_bytes()
    except FileNotFoundError:
        raise TeachingNotFoundError("No such teaching file.") from None
    except OSError as error:
        raise TeachingStorageError(f"Could not read the teaching file: {error.strerror}") from None
    try:
        document = TeachingFile.model_validate_json(data)
    except ValidationError:  # its text would quote identifiers, so it is not passed on
        document = None
    if document is None or document.id != file_id:
        raise TeachingStorageError(f"Could not read the teaching file: {path.name} is damaged.")
    return document


def _owned(owner: str, file_id: str, profile: str | None) -> TeachingFile:
    """The teaching file, for its owner to change. Call inside `_changing`."""
    document = _read(file_id, profile)
    if document.owner != owner:
        raise TeachingForbiddenError("Only its author can change this teaching file.")
    return document


def _save(document: TeachingFile, profile: str | None) -> None:
    """Replace the teaching file whole. Call inside `_changing`."""
    _store.write_private(_path(document.id, profile), document.model_dump_json(indent=2))


@contextlib.contextmanager
def _changing(profile: str | None) -> Iterator[None]:
    """Hold the lock under which every change is made."""
    try:
        with _store.changing(_directory(profile)):
            yield
    except OSError as error:
        raise TeachingStorageError(f"Could not save the teaching file: {error.strerror}") from None


def _line(field: str, value: str | None, limit: int) -> str | None:
    cleaned = (value or "").strip()
    if len(cleaned) > limit:
        raise TeachingError(f"{field}: at most {limit} characters.")
    if _store.has_control_characters(cleaned):
        raise TeachingError(f"{field}: must not contain control characters.")
    return cleaned or None


def _text(field: str, value: str | None) -> str | None:
    cleaned = (value or "").replace("\r\n", "\n").strip()
    if len(cleaned) > MAX_TEXT_LENGTH:
        raise TeachingError(f"{field}: at most {MAX_TEXT_LENGTH} characters.")
    if _store.has_control_characters(cleaned, allowed="\n\t"):
        raise TeachingError(f"{field}: must not contain control characters.")
    return cleaned or None


def _choice(field: str, value: str | None) -> str | None:
    if not value:
        return None
    if value not in CHOICES[field]:
        raise TeachingError(f"{field}: choose one of {', '.join(CHOICES[field])}.")
    return value


def _tags(values: list[str]) -> list[str]:
    tags: dict[str, str] = {}  # by lower case, so a tag is kept once, as first written
    for value in values:
        tag = _line("tags", value, MAX_TAG_LENGTH)
        if tag is None:
            continue
        if "," in tag:  # the page writes tags with commas between them
            raise TeachingError("tags: a tag must not contain a comma.")
        tags.setdefault(tag.casefold(), tag)
    if len(tags) > MAX_TAGS:
        raise TeachingError(f"tags: at most {MAX_TAGS}.")
    return list(tags.values())


def _cleaned(fields: CaseFields) -> CaseFields:
    """The fields as they are kept, or TeachingError saying which is unusable."""
    given = fields.model_dump()
    title = _line("title", given["title"], MAX_TITLE_LENGTH)
    if title is None:
        raise TeachingError("title: give the case a title.")
    cleaned = CaseFields(
        title=title,
        diagnosis=_line("diagnosis", given["diagnosis"], MAX_TITLE_LENGTH),
        tags=_tags(given["tags"]),
        **{field: _choice(field, given[field]) for field in CHOICES},
        **{field: _text(field, given[field]) for field in TEXT_FIELDS},
        **{
            field: _store.identifier(field, given[field], TeachingError)
            for field in IDENTIFIER_FIELDS
        },
    )
    if not (cleaned.patient_id or cleaned.accession_number):
        raise TeachingError("Give a patient_id or an accession_number.")
    return cleaned


def list_files(profile: str | None = None) -> tuple[list[TeachingFile], int]:
    """Every teaching file of the profile, oldest first, and how many could not be read.

    A damaged file is left where it is and counted, so that it does not hide the others.
    """
    found, unreadable = [], 0
    for path in _directory(profile).glob("*.json"):
        if not _ID.fullmatch(path.stem):
            continue
        try:
            found.append(_read(path.stem, profile))
        except TeachingNotFoundError:  # deleted since it was listed
            continue
        except TeachingError as error:
            logger.warning("%s", error)
            unreadable += 1
    return sorted(found, key=lambda document: (document.created, document.id)), unreadable


def create_file(owner: str, author: str, name: str, profile: str | None = None) -> TeachingFile:
    """Create an empty teaching file that `owner` may change.

    Raises:
        TeachingExistsError: If the profile has one of that name (ignoring case).
        TeachingError: For a blank or unusable name, or too many teaching files.
    """
    cleaned = _line("name", name, MAX_NAME_LENGTH)
    if cleaned is None:
        raise TeachingError(f"name: give 1 to {MAX_NAME_LENGTH} characters.")
    with _changing(profile):
        existing, unreadable = list_files(profile)
        if any(other.name.casefold() == cleaned.casefold() for other in existing):
            raise TeachingExistsError(f"There is already a teaching file named {cleaned!r}.")
        if len(existing) + unreadable >= MAX_FILES:
            raise TeachingError(f"A profile holds at most {MAX_FILES} teaching files.")
        document = TeachingFile(
            id=uuid.uuid4().hex,
            name=cleaned,
            owner=owner,
            author=author,
            created=datetime.now(UTC),
        )
        _save(document, profile)
    return document


def delete_file(
    owner: str, file_id: str, profile: str | None = None, *, any_owner: bool = False
) -> None:
    """Delete a teaching file and its cases. With `any_owner` it may be another's.

    Raises:
        TeachingNotFoundError: If there is no such teaching file.
        TeachingForbiddenError: If `owner` is not its owner, and `any_owner` is not given.
    """
    with _changing(profile):
        if any_owner:
            _read(file_id, profile)  # it has to be one
        else:
            _owned(owner, file_id, profile)
        _path(file_id, profile).unlink()


def add_case(owner: str, file_id: str, fields: CaseFields, profile: str | None = None) -> Case:
    """Add a case at the end of a teaching file. It needs a title, and a patient or accession.

    Raises:
        TeachingNotFoundError: If there is no such teaching file.
        TeachingForbiddenError: If `owner` is not its owner.
        TeachingError: For unusable values, or a full teaching file.
    """
    now = datetime.now(UTC)
    case = Case(**_cleaned(fields).model_dump(), id=uuid.uuid4().hex, created=now, updated=now)
    with _changing(profile):
        document = _owned(owner, file_id, profile)
        if len(document.cases) >= MAX_CASES:
            raise TeachingError(f"A teaching file holds at most {MAX_CASES} cases.")
        document.cases.append(case)
        _save(document, profile)
    return case


def _index(document: TeachingFile, case_id: str) -> int:
    for index, case in enumerate(document.cases):
        if case.id == case_id:
            return index
    raise TeachingNotFoundError("No such case in this teaching file.")


def update_case(
    owner: str, file_id: str, case_id: str, fields: CaseFields, profile: str | None = None
) -> Case:
    """Replace everything said about a case; its id, place and creation time stay.

    Raises:
        TeachingNotFoundError: If there is no such teaching file, or it has no such case.
        TeachingForbiddenError: If `owner` is not its owner.
        TeachingError: For unusable values.
    """
    cleaned = _cleaned(fields)
    with _changing(profile):
        document = _owned(owner, file_id, profile)
        index = _index(document, case_id)
        case = Case(
            **cleaned.model_dump(),
            id=case_id,
            created=document.cases[index].created,
            updated=datetime.now(UTC),
        )
        document.cases[index] = case
        _save(document, profile)
    return case


def remove_case(owner: str, file_id: str, case_id: str, profile: str | None = None) -> None:
    """Remove a case from a teaching file.

    Raises:
        TeachingNotFoundError: If there is no such teaching file, or it has no such case.
        TeachingForbiddenError: If `owner` is not its owner.
    """
    with _changing(profile):
        document = _owned(owner, file_id, profile)
        del document.cases[_index(document, case_id)]
        _save(document, profile)
