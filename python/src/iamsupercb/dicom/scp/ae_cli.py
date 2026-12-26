"""The `dicom scp ae` commands: AE titles, who may use them and where they may send."""

from typing import TYPE_CHECKING, Annotated

import typer

from iamsupercb import paths
from iamsupercb.clikit import cli_errors, fail

if TYPE_CHECKING:
    from iamsupercb.dicom.scp.settings import AeTitle, ScpSettings

Title = Annotated[str, typer.Argument(metavar="AE_TITLE", help="The AE title that is called.")]
Callers = Annotated[
    list[str] | None, typer.Argument(metavar="[CALLER]...", help="Calling AE titles.")
]
AnyCaller = Annotated[bool, typer.Option("--allow-any", help="Every caller, not those listed.")]
Syntaxes = Annotated[
    list[str] | None,
    typer.Option("--transfer-syntax", help="Use only this one. May be repeated."),
]


def _entry(ae_title: str) -> "AeTitle":
    """One AE title of the settings, or a one-line failure."""
    from iamsupercb.dicom.scp.settings import load_scp_settings

    found = load_scp_settings().ae_titles.get(ae_title)
    if found is None:
        fail(f"there is no AE title {ae_title!r}")
    return found


def _callers_of(entry: "AeTitle") -> str:
    """Who may use an AE title, in a few words."""
    if entry.allow_any_caller:
        return "any caller"
    if not entry.allowed_callers:
        return "no caller, so it refuses everyone"
    return f"callers={len(entry.allowed_callers)}"


def warn_of_nobody(settings: "ScpSettings") -> None:
    """Say which AE titles refuse everyone, as that is easy to miss."""
    nobody = [
        title
        for title, entry in settings.ae_titles.items()
        if not entry.allow_any_caller and not entry.allowed_callers
    ]
    if nobody:
        typer.echo(
            f"no caller is allowed to use {', '.join(nobody)} yet: "
            f"see `{paths.app_name()} dicom scp ae callers add`",
            err=True,
        )


def list_titles() -> None:
    """The AE titles."""
    from iamsupercb.dicom.scp.settings import load_scp_settings

    with cli_errors():
        for title, entry in load_scp_settings().ae_titles.items():
            typer.echo(
                f"{title}  profile={entry.profile}  {_callers_of(entry)}  "
                f"destinations={len(entry.move_destinations)}"
            )


def add(
    ae_title: Title,
    profile: Annotated[str, typer.Argument(help="Whose archive it serves.")] = "default",
    transfer_syntax: Syntaxes = None,
    repo_type: Annotated[
        str | None, typer.Option("--repo-type", help="The layout of a new archive.")
    ] = None,
) -> None:
    """Serve a new AE title. Nobody may use it until a caller is allowed."""
    from iamsupercb.dicom.scp import ae_titles

    entry = {
        "profile": profile,
        "transfer_syntaxes": transfer_syntax or [],
        "repo_type": repo_type,
    }
    with cli_errors():
        _, after = ae_titles.put_ae_title(ae_title, entry, new=True)
        typer.echo(f"added {ae_title} for profile {after.ae_titles[ae_title].profile}")
        warn_of_nobody(after)


def remove(ae_title: Title) -> None:
    """Stop serving an AE title."""
    from iamsupercb.dicom.scp import ae_titles

    with cli_errors():
        before, _ = ae_titles.remove_ae_title(ae_title)
        profile = before.ae_titles[ae_title].profile
        typer.echo(f"removed {ae_title}: what it received stays in profile {profile}")


def list_callers(ae_title: Title) -> None:
    """Who may use an AE title."""
    with cli_errors():
        entry = _entry(ae_title)
    if entry.allow_any_caller or not entry.allowed_callers:
        typer.echo(_callers_of(entry))
    for caller in entry.allowed_callers:
        typer.echo(f"{caller.ae_title}  {caller.host or 'any host'}")


def add_callers(
    ae_title: Title,
    callers: Callers = None,
    host: Annotated[str, typer.Option("--host", help="Only from this address or subnet.")] = "",
    allow_any: AnyCaller = False,
) -> None:
    """Let callers use an AE title."""
    from iamsupercb.dicom.scp import ae_titles

    if allow_any == bool(callers) or (allow_any and host):
        fail("name the callers, or give --allow-any alone")
    with cli_errors():
        if allow_any:
            ae_titles.open_to_any_caller(ae_title)
            typer.echo(f"anyone who can reach the port may now use {ae_title}")
        else:
            wanted = [{"ae_title": caller, "host": host} for caller in callers or []]
            ae_titles.add_callers(ae_title, wanted)
            typer.echo(f"{ae_title} now takes {', '.join(callers or [])}")


def remove_callers(
    ae_title: Title,
    callers: Callers = None,
    host: Annotated[
        str, typer.Option("--host", help="Only the entry for this address or subnet.")
    ] = "",
    allow_any: AnyCaller = False,
) -> None:
    """Stop accepting callers."""
    from iamsupercb.dicom.scp import ae_titles

    if allow_any == bool(callers) or (allow_any and host):
        fail("name the callers, or give --allow-any alone")
    with cli_errors():
        if allow_any:
            _, after = ae_titles.open_to_any_caller(ae_title, False)
        else:
            wanted = [{"ae_title": caller, "host": host} for caller in callers or []]
            _, after = ae_titles.remove_callers(ae_title, wanted)
        typer.echo(f"{ae_title}: {_callers_of(after.ae_titles[ae_title])}")


def list_destinations(ae_title: Title) -> None:
    """Where C-MOVE on an AE title may send."""
    with cli_errors():
        entry = _entry(ae_title)
    for found in entry.move_destinations:
        tls = "  tls" if found.tls else ""
        typer.echo(f"{found.ae_title}  {found.host}:{found.port}{tls}")


def add_destination(
    ae_title: Title,
    destination: Annotated[str, typer.Argument(help="Its AE title.")],
    host: Annotated[str, typer.Argument(help="Its host.")],
    port: Annotated[int, typer.Argument(help="Its port.")],
    tls: Annotated[bool, typer.Option("--tls", help="Always call it with TLS.")] = False,
    transfer_syntax: Syntaxes = None,
) -> None:
    """Let C-MOVE send somewhere."""
    from iamsupercb.dicom.scp import ae_titles

    found = {
        "ae_title": destination,
        "host": host,
        "port": port,
        "tls": tls,
        "transfer_syntaxes": transfer_syntax or [],
    }
    with cli_errors():
        ae_titles.add_destination(ae_title, found)
        typer.echo(f"{ae_title} may now send to {destination} at {host}:{port}")


def remove_destinations(
    ae_title: Title,
    destinations: Annotated[list[str], typer.Argument(help="Their AE titles.")],
) -> None:
    """Stop C-MOVE sending somewhere."""
    from iamsupercb.dicom.scp import ae_titles

    with cli_errors():
        ae_titles.remove_destinations(ae_title, destinations)
        typer.echo(f"{ae_title} no longer sends to {', '.join(destinations)}")


def ae_commands() -> typer.Typer:
    """The `dicom scp ae` group."""
    group = typer.Typer(no_args_is_help=True, help="The AE titles the listener serves.")
    callers = typer.Typer(no_args_is_help=True, help="Who may use an AE title.")
    destinations = typer.Typer(no_args_is_help=True, help="Where an AE title may send.")
    for name, command in (("list", list_titles), ("add", add), ("remove", remove)):
        group.command(name)(command)
    for name, command in (("list", list_callers), ("add", add_callers), ("remove", remove_callers)):
        callers.command(name)(command)
    for name, command in (
        ("list", list_destinations),
        ("add", add_destination),
        ("remove", remove_destinations),
    ):
        destinations.command(name)(command)
    group.add_typer(callers, name="callers")
    group.add_typer(destinations, name="destinations")
    return group
