"""The `vendors` commands. What a vendor needs loads only when one of its commands runs."""

import typer

from iamsupercb.vendors.sectra.cli import sectra_commands


def vendors_commands() -> typer.Typer:
    """The `vendors` group: one group for each vendor."""
    group = typer.Typer(
        no_args_is_help=True, help="Vendors: named integrations with one DICOM system."
    )
    group.add_typer(sectra_commands(), name="sectra")
    return group
