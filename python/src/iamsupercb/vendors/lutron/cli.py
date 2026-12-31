"""The `vendors lutron` commands: one group for each system."""

import typer

from iamsupercb.vendors.lutron.caseta.cli import caseta_commands


def lutron_commands() -> typer.Typer:
    """The `vendors lutron` group."""
    group = typer.Typer(no_args_is_help=True, help="Lutron: home lighting and shades.")
    group.add_typer(caseta_commands(), name="caseta")
    return group
