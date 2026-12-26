"""The `dicom archive` commands."""

from typing import Annotated

import typer

from iamsupercb.clikit import cli_errors
from iamsupercb.dicom.filter_options import (
    InstanceUID,
    Modality,
    PatientID,
    PatientName,
    SeriesUID,
    StudyDate,
    StudyUID,
    query_from,
)

Source = Annotated[str, typer.Argument(help="The profile to take from.")]
Destination = Annotated[str, typer.Argument(help="The profile to put into.")]
DryRun = Annotated[bool, typer.Option("--dry-run", help="Say what would happen, and do nothing.")]
Overwrite = Annotated[
    bool, typer.Option("--overwrite", help="Replace instances the destination has already.")
]


def _run(
    source: str,
    destination: str,
    filters: dict[str, str | None],
    *,
    move: bool,
    overwrite: bool,
    dry_run: bool,
    yes: bool = True,
) -> None:
    """Copy or move, and print what was done."""
    from iamsupercb.dicom.repo.factory import transfer_between_profiles

    with cli_errors():
        query = query_from(filters)
        options = {"move": move, "overwrite": overwrite}
        if not yes and not dry_run:
            planned = transfer_between_profiles(source, destination, query, dry_run=True, **options)
            if planned.removed:
                typer.confirm(
                    f"Move {planned.removed} instance(s) from profile {source} to "
                    f"{destination}? They are deleted from {source}.",
                    abort=True,
                )
        done = transfer_between_profiles(source, destination, query, dry_run=dry_run, **options)
    typer.echo(f"{'dry run: ' if dry_run else ''}{done}")
    if done.failed:
        raise typer.Exit(1)


def copy(
    source: Source,
    destination: Destination,
    patient_id: PatientID = None,
    patient_name: PatientName = None,
    study_instance_uid: StudyUID = None,
    series_instance_uid: SeriesUID = None,
    sop_instance_uid: InstanceUID = None,
    modality: Modality = None,
    study_date: StudyDate = None,
    dry_run: DryRun = False,
    overwrite: Overwrite = False,
) -> None:
    """Copy instances from one profile's archive to another's."""
    filters = {
        "PatientID": patient_id,
        "PatientName": patient_name,
        "StudyInstanceUID": study_instance_uid,
        "SeriesInstanceUID": series_instance_uid,
        "SOPInstanceUID": sop_instance_uid,
        "Modality": modality,
        "StudyDate": study_date,
    }
    _run(source, destination, filters, move=False, overwrite=overwrite, dry_run=dry_run)


def move(
    source: Source,
    destination: Destination,
    patient_id: PatientID = None,
    patient_name: PatientName = None,
    study_instance_uid: StudyUID = None,
    series_instance_uid: SeriesUID = None,
    sop_instance_uid: InstanceUID = None,
    modality: Modality = None,
    study_date: StudyDate = None,
    dry_run: DryRun = False,
    overwrite: Overwrite = False,
    yes: Annotated[bool, typer.Option("--yes", help="Don't ask first.")] = False,
) -> None:
    """Move instances from one profile's archive to another's."""
    filters = {
        "PatientID": patient_id,
        "PatientName": patient_name,
        "StudyInstanceUID": study_instance_uid,
        "SeriesInstanceUID": series_instance_uid,
        "SOPInstanceUID": sop_instance_uid,
        "Modality": modality,
        "StudyDate": study_date,
    }
    _run(source, destination, filters, move=True, overwrite=overwrite, dry_run=dry_run, yes=yes)


def archive_commands() -> typer.Typer:
    """The `dicom archive` group."""
    group = typer.Typer(no_args_is_help=True, help="Copy or move instances between profiles.")
    group.command()(copy)
    group.command()(move)
    return group
