"""Finding studies in an archive, and having it send one here: DICOM's C-FIND and C-MOVE in the
Study Root model, the only way some, Sectra among them (conformance statement 27.1), answer.

The archive *sends* what is retrieved to this app's DICOM listener, under an AE title it must know
as a move destination. Nothing here listens: the listener is `dicom scp`'s.
"""

from dataclasses import dataclass, field
from datetime import date
from typing import TYPE_CHECKING

from iamsupercb import paths
from iamsupercb.dicom import status
from iamsupercb.dicom.errors import DicomConflictError, DicomError, InvalidQueryError
from iamsupercb.dicom.repo import files, matching
from iamsupercb.dicom.scp.settings import peek_scp_settings

if TYPE_CHECKING:
    from pydicom.dataset import Dataset

    from iamsupercb.dicom.scu.association import Remote
    from iamsupercb.dicom.scu.settings import ScuSettings
    from iamsupercb.informatics.settings import InformaticsSettings

#: The most studies one search answers with. An archive may have its own limit (Sectra's is 750
#: unless a site changed it), past which it may answer with none at all.
MOST_STUDIES = 1000

#: The longest each thing searched for may be.
_LENGTHS = {"patient ID": 64, "patient name": 64, "accession number": 16, "modality": 16}

_FAILURES = {
    0xA700: "it is out of resources",
    0xA702: "it could not send anything",
    0xA801: "it does not know the move destination, or could not connect to it: add this AE "
    "title, with this host and the listener's port, to the archive, and allow the archive's "
    "sending AE title as a caller here",
    0xA900: "it can't use what was asked",
    0xB000: "it reports warnings for some of what it sent",
    0xFE00: "it was cancelled",
}


@dataclass(frozen=True)
class Study:
    """A study as the archive told of it. All of it is patient data."""

    study_uid: str
    patient_id: str
    issuer_of_patient_id: str
    patient_name: str
    accession_number: str
    study_date: str
    study_time: str
    description: str
    modalities: list[str] = field(default_factory=list)
    #: How many instances it has, where the archive says.
    instances: int | None = None


@dataclass(frozen=True)
class Found:
    """What a search found, newest first."""

    studies: list[Study]
    #: There were more than `MOST_STUDIES`, and the rest are left out.
    more: bool = False
    #: Some of what the archive sent can't be read, and is left out.
    unreadable: bool = False


@dataclass(frozen=True)
class Retrieved:
    """How a retrieval ended."""

    #: The AE title of this server that the archive was told to send to.
    destination: str
    sent: int
    failed: int
    warning: int
    #: Why it was not all sent, or empty if it was.
    problem: str = ""


def _typed(value: str, what: str) -> str:
    """Something to search for, as an archive can be asked it, or empty if it asks for nothing."""
    value = value.strip()
    if not value.strip("*"):
        return ""
    # The messages name what is wrong and never the value, which can name a patient.
    if not (value.isascii() and value.isprintable()):
        raise InvalidQueryError(
            f"the {what} has a letter that can't be searched by (plain ASCII only): "
            "put * in its place"
        )
    if "\\" in value:
        raise InvalidQueryError(f"the {what} can't hold a backslash")
    if len(value) > _LENGTHS[what]:
        raise InvalidQueryError(f"the {what} has at most {_LENGTHS[what]} characters")
    return value


def _day(value: str) -> str:
    """A day as DICOM writes it, `20260131`, that there is."""
    try:
        if len(value) != 8 or not value.isascii() or not value.isdigit():
            raise ValueError
        date(int(value[:4]), int(value[4:6]), int(value[6:]))
    except ValueError:
        raise InvalidQueryError("a study date is YYYYMMDD, or a range such as 20260101-") from None
    return value


def _dates(value: str) -> str:
    """A study date or a range of them, open at one end or neither."""
    value = value.strip()
    if not value:
        return ""
    first, dash, last = value.partition("-")
    if not dash:
        return _day(first)
    if not first and not last:
        raise InvalidQueryError("a range of study dates needs a first or a last day")
    first, last = first and _day(first), last and _day(last)
    if first and last and first > last:
        raise InvalidQueryError("the first study date is after the last one")
    return f"{first}-{last}"


def search_query(
    settings: "InformaticsSettings",
    *,
    patient_id: str = "",
    patient_name: str = "",
    accession_number: str = "",
    study_date: str = "",
    modality: str = "",
) -> "Dataset":
    """The identifier of a search for studies. At least one thing must be searched for.

    Raises:
        InvalidQueryError: nothing to search for, or a value an archive can't be asked.
    """
    from pydicom.dataset import Dataset

    from iamsupercb.dicom.netlog import quiet

    wanted = {
        "PatientID": _typed(patient_id, "patient ID"),
        "PatientName": _typed(patient_name, "patient name"),
        "AccessionNumber": _typed(accession_number, "accession number"),
        "StudyDate": _dates(study_date),
        "ModalitiesInStudy": _typed(modality, "modality").upper(),
    }
    if not any(wanted.values()):
        raise InvalidQueryError(
            "search by at least one of patient ID, patient name, accession number, study date "
            "and modality"
        )
    quiet()
    query = Dataset()
    for keyword, value in wanted.items():
        setattr(query, keyword, value)
    # Asked for, to be told: the rest of what a study's answer holds. The issuer is also what an
    # archive with several of them must be given.
    query.IssuerOfPatientID = settings.issuer_of_patient_id
    for keyword in ("StudyTime", "StudyDescription", "NumberOfStudyRelatedInstances"):
        setattr(query, keyword, "")
    return query


def _scu(settings: "InformaticsSettings") -> tuple["ScuSettings", "Remote"]:
    """How the archive is called: as `check_connection` calls it, whatever `dicom_scu` says."""
    from iamsupercb.dicom.scu.association import Remote
    from iamsupercb.dicom.scu.settings import ScuSettings

    scu = ScuSettings(ae_title=settings.ae_title, timeout=settings.timeout)
    return scu, Remote(settings.host, settings.port, settings.remote_ae)


def _failure(code: int | None, settings: "InformaticsSettings") -> str:
    """Why a final status is not success."""
    if code is None:
        return (
            f"gave no final answer: it stopped answering, or took more than the {settings.timeout}"
            " seconds of `timeout` in informatics"
        )
    return f"answered with status 0x{code:04X}: {_FAILURES.get(code, 'it could not do it')}"


def _text(match: "Dataset", keyword: str) -> str:
    """A value of an answer as one line of text."""
    return "\\".join(matching.values(match.get(keyword))).strip()


def _study(match: "Dataset") -> Study:
    """One answer of a search."""
    count = _text(match, "NumberOfStudyRelatedInstances")
    return Study(
        study_uid=_text(match, "StudyInstanceUID"),
        patient_id=_text(match, "PatientID"),
        issuer_of_patient_id=_text(match, "IssuerOfPatientID"),
        patient_name=_text(match, "PatientName"),
        accession_number=_text(match, "AccessionNumber"),
        study_date=_text(match, "StudyDate"),
        study_time=_text(match, "StudyTime"),
        description=_text(match, "StudyDescription"),
        modalities=[each for each in matching.values(match.get("ModalitiesInStudy")) if each],
        instances=int(count) if count.isascii() and count.isdigit() else None,
    )


def search(
    settings: "InformaticsSettings",
    *,
    patient_id: str = "",
    patient_name: str = "",
    accession_number: str = "",
    study_date: str = "",
    modality: str = "",
) -> Found:
    """The studies the archive has that match. It blocks until the archive has answered.

    Raises:
        InvalidQueryError: nothing to search for, or a value an archive can't be asked.
        DicomError: The archive could not be asked, or did not finish answering.
    """
    from iamsupercb.dicom.scu.find import c_find

    query = search_query(
        settings,
        patient_id=patient_id,
        patient_name=patient_name,
        accession_number=accession_number,
        study_date=study_date,
        modality=modality,
    )
    scu, remote = _scu(settings)
    code, matches, unreadable = c_find(scu, remote, query, "study", "STUDY")
    if code != status.SUCCESS:
        raise DicomError(f"{remote} {_failure(code, settings)}")
    studies = [_study(match) for match in matches]
    # One that can't be named can't be retrieved.
    named = [each for each in studies if files.is_uid(each.study_uid)]
    named.sort(key=lambda each: (each.study_date, each.study_time, each.study_uid), reverse=True)
    return Found(
        named[:MOST_STUDIES],
        more=len(named) > MOST_STUDIES,
        unreadable=unreadable or len(named) != len(studies),
    )


def move_destination(settings: "InformaticsSettings", scope: paths.Scope = None) -> str:
    """The AE title of this server that the archive is to send a profile's studies to: the one the
    settings name, or else the only one that serves the profile.

    Raises:
        DicomConflictError: no AE title serves the profile, several do and none is named, the one
            named does not, or it lets nobody call it.
    """
    profile = paths.ephemeral_dir(scope).parent.name
    entries = peek_scp_settings().ae_titles
    serving = sorted(
        title for title, entry in entries.items() if entry.profile.lower() == profile.lower()
    )
    named = settings.move_destination
    if named:
        if named not in serving:
            raise DicomConflictError(
                f"move_destination {named!r} is not an AE title of this server that serves the "
                f"profile {profile}"
            )
    elif len(serving) == 1:
        named = serving[0]
    elif not serving:
        raise DicomConflictError(
            f"no AE title of this server serves the profile {profile}: add one with "
            "`dicom scp ae add`"
        )
    else:
        raise DicomConflictError(
            f"several AE titles serve the profile {profile} ({', '.join(serving)}): name one as "
            "move_destination in informatics"
        )
    entry = entries[named]
    if not entry.allow_any_caller and not entry.allowed_callers:
        raise DicomConflictError(
            f"the AE title {named} lets nobody call it, so the archive could not send to it: "
            "allow the archive's sending AE title as a caller"
        )
    return named


def _naming(study_uid: str) -> "Dataset":
    """The identifier that names one study."""
    from pydicom.dataset import Dataset

    from iamsupercb.dicom.netlog import quiet

    # Anything else could be a list or a wildcard, which would retrieve more than one study.
    if not files.is_uid(study_uid):
        raise InvalidQueryError("a study is named by its Study Instance UID")
    quiet()
    query = Dataset()
    query.StudyInstanceUID = study_uid
    return query


def retrieve(
    settings: "InformaticsSettings", study_uid: str, scope: paths.Scope = None
) -> Retrieved:
    """Have the archive send one study to this server, into the profile's archive. It blocks until
    the archive says it has finished. The listener must be running, where the archive can reach it.

    Raises:
        InvalidQueryError: what was given is not a Study Instance UID.
        DicomConflictError: there is no AE title to send it to (see `move_destination`).
        DicomError: The archive could not be asked, or sent none of it and said why.
    """
    from iamsupercb.dicom.scu.move import c_move

    query = _naming(study_uid)
    destination = move_destination(settings, scope)
    scu, remote = _scu(settings)
    outcome = c_move(scu, remote, query, "study", "STUDY", destination)
    counts = (outcome.completed, outcome.failed, outcome.warning)
    if outcome.status == status.SUCCESS:
        problem = "" if any(counts) else "The archive sent nothing: it may not have this study."
    elif outcome.failed:
        problem = (
            f"{remote} could not send all of it: check that the AE title {destination} allows "
            "the archive's sending AE title as a caller, and see the server's log."
        )
    elif any(counts):
        problem = f"{remote} {_failure(outcome.status, settings)}"
    else:
        raise DicomError(f"{remote} {_failure(outcome.status, settings)}")
    return Retrieved(destination, *counts, problem=problem)
