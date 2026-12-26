"""Logging setup."""

import logging

from iamsupercb.errors import ConfigInvalidError

LOG_FORMAT = "%(asctime)s %(levelname)s %(name)s: %(message)s"

_LEVELS = {
    "critical": logging.CRITICAL,
    "error": logging.ERROR,
    "warning": logging.WARNING,
    "info": logging.INFO,
    "debug": logging.DEBUG,
    "trace": logging.DEBUG,
}


def configure_logging(level: str) -> None:
    """Log to stderr, showing this library from `level` up and other packages from warnings up."""
    number = _LEVELS.get(level.lower())
    if number is None:
        raise ConfigInvalidError(f"the log level must be one of: {', '.join(_LEVELS)}")
    logging.basicConfig(format=LOG_FORMAT)
    logging.getLogger("iamsupercb").setLevel(number)


def get_logger(name: str) -> logging.Logger:
    """The logger for a module."""
    return logging.getLogger(name)
