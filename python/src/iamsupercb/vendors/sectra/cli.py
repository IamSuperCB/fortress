"""The `vendors sectra` commands. They use the settings of the profile given by `-p`."""

from datetime import UTC, datetime
from typing import TYPE_CHECKING, Annotated

import typer

from iamsupercb.clikit import cli_errors, fail
from iamsupercb.vendors.common_cli import vendor_commands

if TYPE_CHECKING:
    from iamsupercb.vendors.sectra.settings import SectraSettings


def _load() -> "SectraSettings":
    """The profile's Sectra settings."""
    from iamsupercb.vendors.sectra.settings import SectraSettings

    return SectraSettings.load()


def _shown_time(seconds: float) -> str:
    """A sealed time as UTC text; a nonsensical one (another implementation's bug) as seconds."""
    try:
        return datetime.fromtimestamp(seconds, UTC).strftime("%Y-%m-%d %H:%M:%S UTC")
    except (OverflowError, OSError, ValueError):
        return f"{seconds:.0f} seconds from the Unix epoch"


def _printable(value: str) -> str:
    """What was sealed elsewhere, safe to put on a terminal line."""
    return "".join(c if c.isprintable() else "?" for c in value)


def launch(
    user_id: Annotated[str, typer.Option("--user-id", help="The PACS user to sign in.")],
    patient_id: Annotated[str | None, typer.Option("--patient-id")] = None,
    accession: Annotated[str | None, typer.Option("--accession")] = None,
    mrn_integration_id: Annotated[
        str | None, typer.Option("--mrn-integration-id", help="Instead of the settings'.")
    ] = None,
    acc_no_integration_id: Annotated[
        str | None, typer.Option("--acc-no-integration-id", help="Instead of the settings'.")
    ] = None,
) -> None:
    """Print a sealed launch URL for a patient and/or accession.

    It needs launch_shared_secret and launch_url in the vendor_sectra settings. The URL holds
    the identifiers, encrypted, and is valid for a short time only.
    """
    from iamsupercb.vendors.sectra.launcher import build_launch_url, make_request

    with cli_errors():
        settings = _load()
        request = make_request(
            settings,
            user_id=user_id,
            patient_id=patient_id,
            accession_number=accession,
            mrn_integration_id=mrn_integration_id,
            acc_no_integration_id=acc_no_integration_id,
        )
        typer.echo(build_launch_url(settings, request))


def unseal(
    query: Annotated[
        str, typer.Argument(help="A launch URL or sealed query (quote it in the shell).")
    ],
    max_age: Annotated[
        float | None,
        typer.Option(
            "--max-age", min=0, help="Oldest accepted, in seconds. Default: max_age_seconds."
        ),
    ] = None,
    any_age: Annotated[
        bool, typer.Option("--any-age", help="Skip the time checks, to inspect an old URL.")
    ] = False,
) -> None:
    """Verify and decrypt a sealed query and print what is in it, patient identifiers included.

    It uses launch_shared_secret, max_age_seconds and max_skew_seconds from the vendor_sectra
    settings. A failure names the step that went wrong, to help correct another implementation
    of the format.
    """
    from iamsupercb.vendors.sectra.launcher import UnsealError, open_launch_query

    with cli_errors():
        settings = _load()
        oldest = settings.max_age_seconds if max_age is None else max_age
        try:
            opened = open_launch_query(settings, query, max_age=None if any_age else oldest)
        except UnsealError as error:
            fail(f"[{error.stage}] {error}")
    typer.echo(f"sealed at {_shown_time(opened.sealed_at)}")
    if not opened.utc_kind:
        typer.echo("note: the timestamp lacks the .NET DateTimeKind.Utc bit", err=True)
    for name, value in opened.parameters.items():
        typer.echo(f"{_printable(name)}={_printable(value)}")


def find(
    patient_id: Annotated[
        str | None, typer.Option("--patient-id", help="* and ? are wildcards.")
    ] = None,
    patient_name: Annotated[
        str | None,
        typer.Option("--patient-name", help="As Sectra keeps it, such as Doe^Jane or Doe*."),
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
    """Search Sectra for studies and print them, newest first, patient identifiers included.

    Give at least one thing to search by. Sectra answers with nothing at all when more studies
    match than its limit (750 unless a site changed it).
    """
    from iamsupercb.vendors.sectra.query import MOST_STUDIES, search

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
        typer.echo(" ".join(f"{name}={_printable(value)}" for name, value in values.items()))
    typer.echo(f"found={len(found.studies)}")
    if not found.studies:
        typer.echo(
            "note: Sectra also answers with nothing when more studies match than its limit",
            err=True,
        )
    if found.more:
        typer.echo(f"note: only the newest {MOST_STUDIES} are shown: narrow the search", err=True)
    if found.unreadable:
        fail("[FAIL] some of what Sectra sent can't be read, and is left out")


def retrieve(
    study_instance_uid: Annotated[
        str, typer.Option("--study-instance-uid", help="The study, as `find` prints it.")
    ],
) -> None:
    """Have Sectra send a study to this app's listener, into this profile's archive.

    The listener must be running (`serve`, or `dicom scp serve`) where Sectra can reach it,
    under an AE title that serves the profile and that Sectra knows as a move destination.
    """
    from iamsupercb.vendors.sectra.query import retrieve as retrieve_study

    with cli_errors():
        done = retrieve_study(_load(), study_instance_uid)
    typer.echo(
        f"destination={done.destination} completed={done.sent} failed={done.failed} "
        f"warning={done.warning}"
    )
    if done.problem:
        fail(f"[FAIL] {done.problem}")


def sectra_commands() -> typer.Typer:
    """The `vendors sectra` group."""
    group = vendor_commands("Sectra: its system, its studies and Uniview launch URLs.", _load)
    for command in (launch, unseal, find, retrieve):
        group.command()(command)
    return group
