"""Command-line helpers."""

import typer
from typer.testing import CliRunner

from iamsupercb import clikit
from iamsupercb.errors import ProfileError


def run(error: Exception) -> object:
    """Run a command that raises inside `cli_errors`."""
    app = typer.Typer()

    @app.command()
    def command() -> None:
        with clikit.cli_errors():
            raise error

    return CliRunner().invoke(app, [])


def test_a_core_error_is_one_line_and_exit_1() -> None:
    """The message goes to stderr with no traceback."""
    result = run(ProfileError("there is no profile\nnamed x"))
    assert result.exit_code == 1
    assert result.stderr == "there is no profile named x\n"
    assert result.stdout == ""


def test_other_errors_are_not_swallowed() -> None:
    """A bug still shows itself."""
    result = run(KeyError("bug"))
    assert isinstance(result.exception, KeyError)
