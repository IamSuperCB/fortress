"""Command-line helpers."""

import contextlib
from collections.abc import Iterator
from typing import NoReturn

import typer

from iamsupercb.errors import CoreError


def fail(message: str) -> NoReturn:
    """Print one line to stderr and exit 1."""
    typer.echo(" ".join(message.split()), err=True)
    raise typer.Exit(1)


@contextlib.contextmanager
def cli_errors() -> Iterator[None]:
    """Report a `CoreError` raised inside as one line and exit 1."""
    try:
        yield
    except CoreError as error:
        fail(str(error))
