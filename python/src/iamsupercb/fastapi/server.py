"""Running the app with uvicorn."""

import asyncio
import logging
import signal
from types import FrameType

import uvicorn
from fastapi import FastAPI

from iamsupercb.fastapi.settings import FastapiSettings
from iamsupercb.lifecycle import ask_to_exit


class _WithoutQuery(logging.Filter):
    """Keeps query strings out of the access log: they can carry sign-in codes and patient details."""

    def filter(self, record: logging.LogRecord) -> bool:
        """Cut the query off the address in an access line."""
        if isinstance(record.args, tuple) and len(record.args) == 5:
            client, method, address, version, status = record.args
            record.args = (client, method, str(address).partition("?")[0], version, status)
        return True


_without_query = _WithoutQuery()


def server_config(app: FastAPI, settings: FastapiSettings) -> uvicorn.Config:
    """Uvicorn's settings for this app."""
    config = uvicorn.Config(
        app,
        host=settings.host,
        port=settings.port,
        # Uvicorn's `trace` writes every request's address and query to the log.
        log_level="debug" if settings.log_level == "trace" else settings.log_level,
        ssl_certfile=settings.tls_certfile or None,
        ssl_keyfile=settings.tls_keyfile or None,
    )
    logging.getLogger("uvicorn.access").addFilter(_without_query)
    return config


class Server(uvicorn.Server):
    """A uvicorn server that asks before stopping on Ctrl+C, and obeys `SIGTERM` at once."""

    def __init__(self, config: uvicorn.Config, label: str) -> None:
        super().__init__(config)
        self.label = label
        self._asking = False

    def handle_exit(self, sig: int, frame: FrameType | None) -> None:
        """Decide what a signal does."""
        # Not calling uvicorn's own: it raises the signal again after shutting down, which
        # would end a stop the user asked for as a failure.
        if sig != signal.SIGINT:  # a service manager can't answer a question
            self.should_exit = True
        elif self.should_exit:
            self.force_exit = True
        elif self._asking:
            self.should_exit = True  # a second Ctrl+C answers the question with yes
        else:
            self._asking = True
            # Asked through the event loop, so that requests are answered meanwhile.
            loop = asyncio.get_running_loop()
            loop.call_soon_threadsafe(ask_to_exit, loop, self.label, self._answered)

    def _answered(self, stop: bool) -> None:
        """Take the answer. A no does not take back a stop that a signal has asked for."""
        self._asking = False
        if stop:
            self.should_exit = True
