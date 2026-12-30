"""The `vendors sectra` commands. They use the settings of the profile given by `-p`."""

from datetime import UTC, datetime
from typing import TYPE_CHECKING, Annotated

import typer

from iamsupercb.clikit import cli_errors, fail, printable
from iamsupercb.dicom.connection_cli import connection_commands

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
        typer.echo(f"{printable(name)}={printable(value)}")


def sectra_commands() -> typer.Typer:
    """The `vendors sectra` group."""
    group = connection_commands("Sectra: its system and Uniview launch URLs.", _load)
    for command in (launch, unseal):
        group.command()(command)
    return group
