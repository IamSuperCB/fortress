"""The `vendors philips` commands: one group for each product."""

import typer

from iamsupercb.vendors.philips.hue.cli import hue_commands


def philips_commands() -> typer.Typer:
    """The `vendors philips` group."""
    group = typer.Typer(no_args_is_help=True, help="Philips: Hue home lighting.")
    group.add_typer(hue_commands(), name="hue")
    return group
