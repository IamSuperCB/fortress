"""The multitude command line."""

import typer

from iamsupercb.commands import register

app = typer.Typer(no_args_is_help=True)
register(app, "multitude")
