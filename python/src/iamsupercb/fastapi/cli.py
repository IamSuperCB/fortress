"""The `serve` and `fastapi` commands. The server's libraries load only when one runs."""

import os
from pathlib import Path
from typing import Annotated

import typer

from iamsupercb import documents, paths
from iamsupercb.clikit import cli_errors, echo_json, fail
from iamsupercb.errors import StorageError
from iamsupercb.lifecycle import ensure_port_available
from iamsupercb.log import configure_logging, get_logger
from iamsupercb.permissions import create_private_file

logger = get_logger(__name__)


def serve() -> None:
    """Run the web server."""
    with cli_errors():
        from iamsupercb.fastapi.app import create_app
        from iamsupercb.fastapi.server import Server, server_config
        from iamsupercb.fastapi.settings import is_loopback, load_fastapi_settings

        settings = load_fastapi_settings()
        for field in ("tls_certfile", "tls_keyfile"):
            value = getattr(settings, field)
            # Not `Path.is_file()`, which raises for a folder that can't be entered.
            if value and not os.path.isfile(value):
                fail(f"{field} not found: {value}")
        configure_logging(settings.log_level)
        app = create_app(settings)
        if not is_loopback(settings.host) and not settings.tls_certfile:
            logger.warning(
                "other machines can reach this server and TLS is off: passwords and tokens "
                "travel in clear text"
            )
        if not app.state.idp.any_method_available():
            logger.warning(
                "no sign-in method is usable: see `%s fastapi auth settings`", paths.app_name()
            )
        ensure_port_available(settings.host, settings.port)
        config = server_config(app, settings)
        try:
            config.load()
        except (OSError, ValueError):  # ssl.SSLError is an OSError
            fail("the TLS certificate or key can't be loaded")
        server = Server(config, f"the {paths.app_name()} server")
        server.run()
        if not server.started:
            raise typer.Exit(3)


def _key_commands() -> typer.Typer:
    """`fastapi auth keys`."""
    group = typer.Typer(no_args_is_help=True, help="The keys that may sign in.")
    Label = Annotated[str, typer.Option("--label", help="A name to know the key by.")]

    @group.command()
    def generate(
        out: Annotated[Path, typer.Option("--out", help="Where to write the private key.")],
        label: Label = "",
    ) -> None:
        """Make a key pair: register the public half and write the private half."""
        with cli_errors():
            from iamsupercb.fastapi.auth.methods.ed25519 import KeyRegistry, generate_keypair

            private, public = generate_keypair()
            create_private_file(out, private)
            try:
                key_id = KeyRegistry().add(public, label)
            except BaseException:
                out.unlink(missing_ok=True)  # a private key nobody registered is only a risk
                raise
            typer.echo(f"registered key {key_id}")
            typer.echo(f"private key written to {out}")

    @group.command()
    def add(
        file: Annotated[Path, typer.Argument(help="A public key: PEM, OpenSSH or base64.")],
        label: Label = "",
    ) -> None:
        """Register a public key made elsewhere."""
        with cli_errors():
            from iamsupercb.fastapi.auth.methods.ed25519 import KeyRegistry, read_public_key

            try:
                data = file.read_bytes()
            except OSError as error:
                raise StorageError(f"{file} can't be read: {error.strerror}") from error
            typer.echo(f"registered key {KeyRegistry().add(read_public_key(data), label)}")

    @group.command("list")
    def list_keys() -> None:
        """List the registered keys."""
        with cli_errors():
            from iamsupercb.fastapi.auth.methods.ed25519 import KeyRegistry

            for key_id, entry in KeyRegistry().entries().items():
                label = entry.get("label", "") if isinstance(entry, dict) else ""
                typer.echo(f"{key_id}  {label}".rstrip())

    @group.command()
    def remove(key_id: str) -> None:
        """Forget a key. Its sessions end when their access tokens run out."""
        with cli_errors():
            from iamsupercb.fastapi.auth.methods.ed25519 import KeyRegistry

            KeyRegistry().remove(key_id)
            typer.echo(f"removed key {key_id}")

    return group


def fastapi_commands() -> typer.Typer:
    """The `fastapi` group."""
    group = typer.Typer(no_args_is_help=True, help="The web server's settings and sign-in.")
    auth = typer.Typer(no_args_is_help=True, help="Sign-in settings and keys.")

    @group.command("settings")
    def server_settings() -> None:
        """Show the server settings, creating them the first time."""
        with cli_errors():
            from iamsupercb.fastapi.settings import load_fastapi_settings

            load_fastapi_settings()
            echo_json(documents.shown_document("fastapi", paths.CORE))

    @auth.command("settings")
    def auth_settings() -> None:
        """Show the sign-in settings with their secrets hidden, creating them the first time."""
        with cli_errors():
            from iamsupercb.fastapi.auth.settings import load_auth_settings

            load_auth_settings()
            echo_json(documents.shown_document("fastapi_auth", paths.CORE))

    auth.add_typer(_key_commands(), name="keys")
    group.add_typer(auth, name="auth")
    return group
