"""The `informatics` commands. They use the settings of the profile given by `-p`."""

from typing import TYPE_CHECKING, Annotated

import typer

from iamsupercb.clikit import cli_errors, fail, printable
from iamsupercb.dicom.connection_cli import connection_commands

if TYPE_CHECKING:
    from iamsupercb.informatics.settings import InformaticsSettings


def _load() -> "InformaticsSettings":
    """The profile's informatics settings."""
    from iamsupercb.informatics.settings import InformaticsSettings

    return InformaticsSettings.load()


def find(
    patient_id: Annotated[
        str | None, typer.Option("--patient-id", help="* and ? are wildcards.")
    ] = None,
    patient_name: Annotated[
        str | None,
        typer.Option("--patient-name", help="As the archive keeps it, such as Doe^Jane or Doe*."),
    ] = None,
    accession: Annotated[str | None, typer.Option("--accession")] = None,
    study_date: Annotated[
        str | None,
        typer.Option("--study-date", help="YYYYMMDD, or a range: 20260101-20260131, 20260101-."),
    ] = None,
    modality: Annotated[
        str | None, typer.Option("--modality", help="Studies that have this one, such as CT.")
    ] = None,
) -> None:
    """Search the archive for studies and print them, newest first, patient identifiers included.

    Give at least one thing to search by. Some archives answer with nothing at all when more
    studies match than their limit (Sectra's is 750 unless a site changed it).
    """
    from iamsupercb.informatics.query import MOST_STUDIES, search

    with cli_errors():
        found = search(
            _load(),
            patient_id=patient_id or "",
            patient_name=patient_name or "",
            accession_number=accession or "",
            study_date=study_date or "",
            modality=modality or "",
        )
    for study in found.studies:
        values = {
            "StudyDate": study.study_date,
            "StudyTime": study.study_time,
            "ModalitiesInStudy": "\\".join(study.modalities),
            "AccessionNumber": study.accession_number,
            "PatientID": study.patient_id,
            "IssuerOfPatientID": study.issuer_of_patient_id,
            "PatientName": study.patient_name,
            "StudyDescription": study.description,
            "Instances": "" if study.instances is None else str(study.instances),
            "StudyInstanceUID": study.study_uid,
        }
        typer.echo(" ".join(f"{name}={printable(value)}" for name, value in values.items()))
    typer.echo(f"found={len(found.studies)}")
    if not found.studies:
        typer.echo(
            "note: some archives also answer with nothing when more studies match than their limit",
            err=True,
        )
    if found.more:
        typer.echo(f"note: only the newest {MOST_STUDIES} are shown: narrow the search", err=True)
    if found.unreadable:
        fail("[FAIL] some of what the archive sent can't be read, and is left out")


def retrieve(
    study_instance_uid: Annotated[
        str, typer.Option("--study-instance-uid", help="The study, as `find` prints it.")
    ],
) -> None:
    """Have the archive send a study to this app's listener, into this profile's archive.

    The listener must be running (`serve`, or `dicom scp serve`) where the archive can reach it,
    under an AE title that serves the profile and that the archive knows as a move destination.
    """
    from iamsupercb.informatics.query import retrieve as retrieve_study

    with cli_errors():
        done = retrieve_study(_load(), study_instance_uid)
    typer.echo(
        f"destination={done.destination} completed={done.sent} failed={done.failed} "
        f"warning={done.warning}"
    )
    if done.problem:
        fail(f"[FAIL] {done.problem}")


def informatics_commands() -> typer.Typer:
    """The `informatics` group."""
    group = connection_commands(
        "Informatics: search an archive for studies, and retrieve them.", _load
    )
    for command in (find, retrieve):
        group.command()(command)
    return group
