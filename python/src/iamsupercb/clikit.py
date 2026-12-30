"""Command-line helpers."""

import contextlib
import json
from collections.abc import Iterator
from typing import NoReturn

import typer

from iamsupercb.errors import CoreError


def fail(message: str) -> NoReturn:
    """Print one line to stderr and exit 1."""
    typer.echo(" ".join(message.split()), err=True)
    raise typer.Exit(1)


def printable(value: str) -> str:
    """Text that was made elsewhere, safe to put on a terminal line."""
    return "".join(c if c.isprintable() else "?" for c in value)


def echo_json(value: object) -> None:
    """Print a value as JSON."""
    typer.echo(json.dumps(value, indent=2, ensure_ascii=False, default=str))


@contextlib.contextmanager
def cli_errors() -> Iterator[None]:
    """Report a `CoreError` raised inside as one line and exit 1."""
    try:
        yield
    except CoreError as error:
        fail(str(error))
