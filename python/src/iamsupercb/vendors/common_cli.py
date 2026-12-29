"""The commands every vendor has: `vendors <vendor> settings` and `status`."""

from collections.abc import Callable
from typing import TYPE_CHECKING

import typer

from iamsupercb.clikit import cli_errors, echo_json, fail

if TYPE_CHECKING:  # loading the model loads Pydantic, which building the commands must not
    from iamsupercb.vendors.base import VendorSettings


def vendor_commands(help_text: str, load: Callable[[], "VendorSettings"]) -> typer.Typer:
    """A vendor's group with its common commands; `load` returns the profile's settings."""
    group = typer.Typer(no_args_is_help=True, help=help_text)

    @group.command("settings")
    def show_settings() -> None:
        """Show the settings, with their secrets hidden."""
        from iamsupercb import config

        with cli_errors():
            echo_json(config.redact_sensitive_values(load().model_dump()))

    @group.command()
    def status() -> None:
        """Send a C-ECHO to the vendor's system."""
        from iamsupercb.vendors.base import check_status

        with cli_errors():
            result = check_status(load())
        if not result.reachable:
            fail(f"[FAIL] {result.detail}")
        typer.echo(f"[PASS] {result.detail}")

    return group
