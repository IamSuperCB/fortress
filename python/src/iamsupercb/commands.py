"""The command line the two apps share."""

import json
from pathlib import Path
from typing import Annotated, Any

import typer

from iamsupercb import config, documents, osinfo, paths, profiles
from iamsupercb.clikit import cli_errors, echo_json, fail
from iamsupercb.dicom.cli import dicom_commands
from iamsupercb.errors import ProfileError
from iamsupercb.fastapi import cli as server_commands
from iamsupercb.home.cli import home_commands
from iamsupercb.informatics.cli import informatics_commands
from iamsupercb.log import configure_logging
from iamsupercb.notes.cli import notes_commands
from iamsupercb.vendors.cli import vendors_commands

PROFILE_ENV = "IAMSUPERCB_PROFILE"
#: Commands that don't act on the active profile, so they don't need it to exist.
CORE_COMMANDS = frozenset({"status", "serve", "fastapi", "core", "notes", "dicom", "overview"})


def _read_object(text: str | None, file: Path | None) -> dict[str, Any]:
    """The JSON object given on the command line."""
    if (text is None) == (file is None):
        fail("give exactly one of --json and --json-file")
    if file is not None:
        try:
            text = file.read_text(encoding="utf-8-sig")
        except OSError as error:
            fail(f"{file} can't be read: {error.strerror}")
        except UnicodeDecodeError:
            fail(f"{file} can't be read: it is not UTF-8 text")
    try:
        value = json.loads(text)
    except json.JSONDecodeError as error:
        fail(f"that is not JSON (line {error.lineno}, column {error.colno})")
    except (ValueError, RecursionError):  # a number too long to read, or nesting too deep
        fail("that is not JSON")
    if not isinstance(value, dict):
        fail("a document must be a JSON object")
    return value


def _config_commands(scope: paths.Scope, description: str) -> typer.Typer:
    """`list`, `show` and `set` for the documents of one scope."""
    group = typer.Typer(no_args_is_help=True, help=description)

    @group.command("list")
    def list_documents() -> None:
        """List the documents."""
        with cli_errors():
            for name in config.config_names(scope):
                typer.echo(name)

    @group.command()
    def show(name: str) -> None:
        """Show a document, with its secrets hidden."""
        with cli_errors():
            echo_json(documents.shown_document(name, scope))

    @group.command("set")
    def set_document(
        name: str,
        text: Annotated[
            str | None,
            typer.Option("--json", help="The document as text. Use --json-file for secrets."),
        ] = None,
        file: Annotated[
            Path | None, typer.Option("--json-file", help="A file holding the document.")
        ] = None,
    ) -> None:
        """Replace a document with a JSON object."""
        with cli_errors():
            if scope is paths.CORE and config.is_reserved(name):
                fail(f"{name} is written by its own commands and can't be set here")
            value = _read_object(text, file)
            documents.check_document(name, value, scope)
            with documents.changing(name, scope):
                config.save_config(name, value, scope)

    return group


def _profile_commands() -> typer.Typer:
    """The `profile` group."""
    group = typer.Typer(no_args_is_help=True, help="Create, copy and remove profiles.")
    Yes = Annotated[bool, typer.Option("--yes", help="Don't ask first.")]

    @group.command("list")
    def list_profiles() -> None:
        """List the profiles."""
        with cli_errors():
            for name in profiles.profile_names():
                typer.echo(name)

    @group.command()
    def current() -> None:
        """Show the profile in use."""
        typer.echo(profiles.current_profile())

    @group.command()
    def create(name: str) -> None:
        """Make an empty profile."""
        with cli_errors():
            typer.echo(f"created profile {profiles.create_profile(name)}")

    @group.command()
    def clone(source: str, new_name: str) -> None:
        """Make a profile with another's settings, without its notes or DICOM archive."""
        with cli_errors():
            typer.echo(f"created profile {profiles.clone_profile(source, new_name)}")

    @group.command()
    def delete(name: str, yes: Yes = False) -> None:
        """Remove a profile and everything in it."""
        with cli_errors():
            found = profiles.check_removable(name, delete=True)
            if not yes:
                typer.confirm(
                    f"Delete profile {found}? Its settings, notes and DICOM archive go with it.",
                    abort=True,
                )
            profiles.delete_profile(found)
            typer.echo(f"deleted profile {found}")

    @group.command()
    def reset(name: str, yes: Yes = False) -> None:
        """Empty a profile and keep it."""
        with cli_errors():
            found = profiles.check_removable(name, delete=False)
            if not yes:
                typer.confirm(
                    f"Reset profile {found}? Its settings, notes and DICOM archive are deleted.",
                    abort=True,
                )
            profiles.reset_profile(found)
            typer.echo(f"reset profile {found}")

    return group


def register(app: typer.Typer, name: str) -> None:
    """Add the shared commands to an app's command line."""

    @app.callback()
    def choose(
        context: typer.Context,
        profile: Annotated[
            str, typer.Option("--profile", "-p", envvar=PROFILE_ENV, help="The profile to use.")
        ] = paths.DEFAULT_PROFILE,
    ) -> None:
        """Settings, profiles and data of this app."""
        # For the groups below `dicom` that act on the profile, to set it themselves.
        context.obj = profile
        with cli_errors():
            configure_logging("info")
            paths.use_app(name)
            if context.invoked_subcommand not in CORE_COMMANDS:
                try:
                    profiles.set_profile(profile)
                except ProfileError:
                    # `profile` carries on as `default`, so a missing profile can be created.
                    if context.invoked_subcommand != "profile":
                        raise

    @app.command()
    def status() -> None:
        """Show the operating system."""
        system = osinfo.current()
        typer.echo(f"system  {system.family} {system.version}")
        if system.distro:
            typer.echo(f"distro  {system.distro}")
        typer.echo(f"wsl2    {'yes' if system.is_wsl2 else 'no'}")
        typer.echo(f"user    {system.username}")

    @app.command("paths")
    def show_paths() -> None:
        """Show where this app keeps its data."""
        with cli_errors():
            for title, dirs in (
                ("core", paths.core_dirs()),
                (f"profile {paths.active_profile()}", paths.scope_dirs()),
            ):
                typer.echo(title)
                typer.echo(f"  config     {dirs.config}")
                typer.echo(f"  ephemeral  {dirs.ephemeral}")

    @app.command("overview")
    def show_overview() -> None:
        """Show what the app holds and where, as JSON."""
        from iamsupercb.overview import overview  # it will load the server's modules

        with cli_errors():
            echo_json(overview())

    app.command()(server_commands.serve)
    app.add_typer(server_commands.fastapi_commands(), name="fastapi")

    core = typer.Typer(no_args_is_help=True, help="What the app has once, whatever the profile.")
    core.add_typer(_config_commands(paths.CORE, "The core settings documents."), name="config")
    app.add_typer(core, name="core")
    app.add_typer(_config_commands(None, "The profile's settings documents."), name="config")
    app.add_typer(_profile_commands(), name="profile")
    app.add_typer(notes_commands(), name="notes")
    app.add_typer(dicom_commands(), name="dicom")
    app.add_typer(informatics_commands(), name="informatics")
    app.add_typer(home_commands(), name="home")
    app.add_typer(vendors_commands(), name="vendors")
