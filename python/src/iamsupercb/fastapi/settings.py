"""The server's settings, in the core document `fastapi`."""

import ipaddress
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from iamsupercb import config, documents, paths
from iamsupercb.errors import ConfigNotFoundError
from iamsupercb.log import get_logger

DOCUMENT = "fastapi"
ENV_PREFIX = "IAMSUPERCB_FASTAPI_"
#: Each app has its own port, so both can run at once.
APP_PORTS = {"solitude": 8000, "multitude": 8001}

logger = get_logger(__name__)


def _default_port() -> int:
    """The chosen app's port."""
    return APP_PORTS.get(paths.app_name(), APP_PORTS["solitude"])


class FastapiSettings(BaseModel):
    """What the server binds and serves."""

    model_config = ConfigDict(extra="forbid")

    host: str = Field("127.0.0.1", min_length=1)
    port: int = Field(default_factory=_default_port, ge=1, le=65535)
    log_level: Literal["critical", "error", "warning", "info", "debug", "trace"] = "info"
    tls_certfile: str = ""
    tls_keyfile: str = ""
    spa_dist_dir: str = ""

    @model_validator(mode="after")
    def _tls_pair(self) -> "FastapiSettings":
        """A certificate needs its key, and a key its certificate."""
        if bool(self.tls_certfile) != bool(self.tls_keyfile):
            raise ValueError("tls_certfile and tls_keyfile go together: set both or neither")
        return self


def _from_environment() -> FastapiSettings:
    """The settings the environment asks for, with defaults for the rest."""
    values = documents.from_environment(FastapiSettings, ENV_PREFIX)
    return documents.parse_environment(FastapiSettings, values, ENV_PREFIX)


def load_fastapi_settings() -> FastapiSettings:
    """The settings, creating the document from the environment the first time."""
    value = config.load_or_seed_config(
        DOCUMENT, lambda: _from_environment().model_dump(mode="json"), logger, paths.CORE
    )
    return documents.parse(DOCUMENT, FastapiSettings, value)


def peek_fastapi_settings() -> FastapiSettings:
    """The settings `serve` would use, creating nothing."""
    try:
        value = config.load_config(DOCUMENT, paths.CORE)
    except ConfigNotFoundError:
        return _from_environment()
    return documents.parse(DOCUMENT, FastapiSettings, value)


def save_fastapi_settings(settings: FastapiSettings) -> None:
    """Replace the document."""
    config.save_config(DOCUMENT, settings.model_dump(mode="json"), paths.CORE)


def is_loopback(host: str) -> bool:
    """Whether only this machine can reach a server bound to `host`."""
    if host.lower() == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False
