"""The `dicom scp` commands. The listener's settings are the core document `dicom_scp`, so `-p`
chooses nothing here."""

import os
from pathlib import Path
from typing import TYPE_CHECKING, Annotated, Any

import typer

from iamsupercb import documents, paths
from iamsupercb.clikit import cli_errors, echo_json, fail
from iamsupercb.dicom.scp.ae_cli import ae_commands, warn_of_nobody
from iamsupercb.lifecycle import run_until_stopped

if TYPE_CHECKING:
    from iamsupercb.dicom.scp.settings import ScpSettings

_TLS_FILES = ("tls_certfile", "tls_keyfile", "tls_cafile")


def serve() -> None:
    """Run the listener here, following the document, until stopped."""
    from iamsupercb.dicom.scp.service import REFRESH_SECONDS, ScpService, ScpState
    from iamsupercb.dicom.scp.settings import ensure_document

    with cli_errors():
        app = paths.app_name()
        settings = ensure_document()
        if not settings.enabled:
            fail(f"the DICOM SCP is off: see `{app} dicom scp enable`")
        if not settings.ae_titles:
            fail(f"the DICOM SCP has no AE title: see `{app} dicom scp ae add`")
        service = ScpService()
        try:
            service.start()
            if service.status().state != ScpState.RUNNING:
                raise typer.Exit(1)  # the service has logged why
            warn_of_nobody(settings)
            run_until_stopped(f"the {app} DICOM SCP", service.tend, REFRESH_SECONDS)
        finally:
            service.stop()


def enable() -> None:
    """Turn the listener on."""
    from iamsupercb.dicom.scp import ae_titles

    with cli_errors():
        _, after = ae_titles.set_enabled(True)
        typer.echo("the DICOM SCP is on: a running server starts it within 3 seconds")
        warn_of_nobody(after)


def disable() -> None:
    """Turn the listener off, ending what it has open."""
    from iamsupercb.dicom.scp import ae_titles

    with cli_errors():
        ae_titles.set_enabled(False)
        typer.echo("the DICOM SCP is off")


def _show() -> None:
    """Print the document, creating it or filling it in first."""
    from iamsupercb.dicom.scp.settings import DOCUMENT, ensure_document

    ensure_document()
    echo_json(documents.shown_document(DOCUMENT, paths.CORE))


def _tls_file(name: str, value: str) -> str:
    """A TLS file as it is stored: in full, since a server may run from anywhere."""
    if not value:
        return ""
    # Not `Path.is_file()`, which raises for a path in a folder that can't be entered.
    if not os.path.isfile(value):
        fail(f"{name} not found: {value}")
    return str(Path(value).resolve())


def change(
    host: Annotated[str | None, typer.Option("--host", help="The address to listen on.")] = None,
    port: Annotated[int | None, typer.Option("--port", help="The port to listen on.")] = None,
    timeout: Annotated[int | None, typer.Option("--timeout", help="Seconds.")] = None,
    max_pdu_length: Annotated[int | None, typer.Option("--max-pdu-length")] = None,
    maximum_associations: Annotated[int | None, typer.Option("--maximum-associations")] = None,
    transfer_syntax: Annotated[
        list[str] | None,
        typer.Option(
            "--transfer-syntax",
            help='Accept only this one. May be repeated. "" accepts every one.',
        ),
    ] = None,
    repo_type: Annotated[
        str | None, typer.Option("--repo-type", help="The layout of new archives.")
    ] = None,
    tls_certfile: Annotated[
        str | None,
        typer.Option("--tls-certfile", help='"" turns TLS off, forgetting the key and CA.'),
    ] = None,
    tls_keyfile: Annotated[str | None, typer.Option("--tls-keyfile")] = None,
    tls_cafile: Annotated[
        str | None,
        typer.Option("--tls-cafile", help="Require a client certificate this issued."),
    ] = None,
    tls_require_client_cert: Annotated[
        bool | None,
        typer.Option("--tls-require-client-cert/--no-tls-require-client-cert"),
    ] = None,
    min_free_mb: Annotated[
        int | None, typer.Option("--min-free-mb", help="Disk space a store must leave.")
    ] = None,
) -> None:
    """Change the settings given."""
    from iamsupercb.dicom.scp import ae_titles
    from iamsupercb.dicom.scp.service import restarts_listener

    changes: dict[str, Any] = {
        name: value
        for name, value in (
            ("host", host),
            ("port", port),
            ("timeout", timeout),
            ("max_pdu_length", max_pdu_length),
            ("maximum_associations", maximum_associations),
            ("transfer_syntaxes", transfer_syntax),
            ("repo_type", repo_type),
            ("tls_certfile", tls_certfile),
            ("tls_keyfile", tls_keyfile),
            ("tls_cafile", tls_cafile),
            ("tls_require_client_cert", tls_require_client_cert),
            ("min_free_mb", min_free_mb),
        )
        if value is not None
    }
    with cli_errors():
        if not changes:
            fail("nothing to change: see --help")
        if changes.get("transfer_syntaxes") == [""]:
            changes["transfer_syntaxes"] = []
        if changes.get("tls_certfile") == "":
            # A key or an authority without a certificate is refused.
            changes.setdefault("tls_keyfile", "")
            changes.setdefault("tls_cafile", "")
        for name in _TLS_FILES:
            if name in changes:
                changes[name] = _tls_file(name, changes[name])
        before, after = ae_titles.change_settings(**changes)
        _report(before, after, restarts_listener(before, after))


def _report(before: "ScpSettings", after: "ScpSettings", restarts: bool) -> None:
    """Say what a change to the settings did."""
    if after == before:
        typer.echo("nothing changed: it was so already")
    elif restarts:
        typer.echo("changed: a running listener opens its port again")
    else:
        typer.echo("changed: it applies to the next association")


def scp_commands() -> typer.Typer:
    """The `dicom scp` group."""
    group = typer.Typer(no_args_is_help=True, help="The listener: what others call.")
    settings = typer.Typer(invoke_without_command=True, help="The listener's settings.")

    @settings.callback()
    def show(context: typer.Context) -> None:
        """Show the listener's settings, or change them with `set`."""
        if context.invoked_subcommand is None:
            with cli_errors():
                _show()

    settings.command("set")(change)
    for command in (serve, enable, disable):
        group.command()(command)
    group.add_typer(settings, name="settings")
    group.add_typer(ae_commands(), name="ae")
    return group
