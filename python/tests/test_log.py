"""Logging setup."""

import logging
import re
import subprocess
import sys
from collections.abc import Iterator

import pytest

from iamsupercb import log
from iamsupercb.errors import ConfigInvalidError


@pytest.fixture(autouse=True)
def restore_level() -> Iterator[None]:
    """Put the library's log level back."""
    library = logging.getLogger("iamsupercb")
    before = library.level
    yield
    library.setLevel(before)


@pytest.mark.parametrize(
    ("level", "number"),
    [("info", logging.INFO), ("DEBUG", logging.DEBUG), ("trace", logging.DEBUG)],
)
def test_level_applies_to_the_library(level: str, number: int) -> None:
    """The chosen level is set on the library's loggers."""
    log.configure_logging(level)
    assert log.get_logger("iamsupercb.somewhere").getEffectiveLevel() == number


def test_unknown_level_is_refused() -> None:
    """A level that does not exist is a readable error."""
    with pytest.raises(ConfigInvalidError, match="log level"):
        log.configure_logging("loud")


def test_lines_have_the_format_and_other_packages_stay_quiet() -> None:
    """Library lines are written to stderr; another package's debug lines are not."""
    code = (
        "from iamsupercb import log\n"
        "log.configure_logging('debug')\n"
        "log.get_logger('iamsupercb.x').debug('ours')\n"
        "log.get_logger('other.package').debug('theirs')\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=True
    )
    assert re.fullmatch(r"\d{4}-\d\d-\d\d [\d:,]+ DEBUG iamsupercb\.x: ours\n", result.stderr)
    assert result.stdout == ""
