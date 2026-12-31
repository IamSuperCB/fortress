"""The `vendors` commands. What a vendor needs loads only when one of its commands runs."""

import typer

from iamsupercb.vendors.lutron.cli import lutron_commands
from iamsupercb.vendors.philips.cli import philips_commands
from iamsupercb.vendors.sectra.cli import sectra_commands


def vendors_commands() -> typer.Typer:
    """The `vendors` group: one group for each vendor."""
    group = typer.Typer(
        no_args_is_help=True, help="Vendors: named integrations with one company's system."
    )
    group.add_typer(lutron_commands(), name="lutron")
    group.add_typer(philips_commands(), name="philips")
    group.add_typer(sectra_commands(), name="sectra")
    return group
