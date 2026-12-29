"""The listener's settings, in the core document `dicom_scp`."""

import contextlib
from collections.abc import Iterator
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from iamsupercb import config, documents, paths
from iamsupercb.dicom.remote import AllowedCaller, Destination, null_is_unset, validate_ae_title
from iamsupercb.dicom.repo.factory import RepoType
from iamsupercb.dicom.transfer_syntaxes import check_transfer_syntaxes
from iamsupercb.errors import ConfigNotFoundError, StorageError
from iamsupercb.locks import locked
from iamsupercb.log import get_logger
from iamsupercb.permissions import make_private_dirs

DOCUMENT = "dicom_scp"
ENV_PREFIX = "IAMSUPERCB_DICOM_SCP_"
LOCK_NAME = "dicom_scp.lock"
#: Each app has its own port, so both can listen at once.
APP_PORTS = {"solitude": 11112, "multitude": 11113}

logger = get_logger(__name__)


class AeTitle(BaseModel):
    """One called AE title: the archive of a profile, and who may use it."""

    model_config = ConfigDict(extra="forbid")

    profile: str
    #: Nobody, until a caller is listed here or `allow_any_caller` is set.
    allowed_callers: list[AllowedCaller] = []
    allow_any_caller: bool = False
    move_destinations: list[Destination] = []
    #: Those of the listener unless set.
    transfer_syntaxes: list[str] = []
    repo_type: RepoType | None = None

    _nulls = null_is_unset(
        "allowed_callers", "allow_any_caller", "move_destinations", "transfer_syntaxes"
    )
    _check_syntaxes = field_validator("transfer_syntaxes")(check_transfer_syntaxes)

    @field_validator("profile")
    @classmethod
    def _check_profile(cls, value: str) -> str:
        """A name a profile can have."""
        if not paths.is_name(value):
            raise ValueError("a profile name is letters, digits, _ and -")
        return value

    @model_validator(mode="after")
    def _consistent(self) -> "AeTitle":
        """One rule for who may call, and each destination once."""
        if self.allow_any_caller and self.allowed_callers:
            raise ValueError("allow_any_caller and allowed_callers can't both be set")
        titles = [destination.ae_title for destination in self.move_destinations]
        if len(set(titles)) != len(titles):
            raise ValueError("a move destination is listed twice")
        return self

    def admits(self, calling: str, address: str) -> bool:
        """Whether a caller with this AE title and address may use it."""
        return self.allow_any_caller or any(
            caller.allows(calling, address) for caller in self.allowed_callers
        )


def _default_port() -> int:
    """The chosen app's port."""
    return APP_PORTS.get(paths.app_name(), APP_PORTS["solitude"])


def _default_titles() -> dict[str, AeTitle]:
    """One AE title, named like the app, for the default profile."""
    return {paths.app_name().upper()[:16]: AeTitle(profile=paths.DEFAULT_PROFILE)}


class ScpSettings(BaseModel):
    """What the listener binds and serves."""

    model_config = ConfigDict(extra="forbid")

    enabled: bool = False
    #: An address or a name. It is logged, and can be set over the web.
    host: str = Field("127.0.0.1", max_length=253, pattern=r"^[A-Za-z0-9._:%-]+$")
    port: int = Field(default_factory=_default_port, ge=1, le=65535)
    timeout: int = Field(30, ge=1)
    max_pdu_length: int = Field(16382, ge=0)
    maximum_associations: int = Field(10, ge=1)
    transfer_syntaxes: list[str] = []
    repo_type: RepoType = RepoType.HIERARCHICAL
    tls_certfile: str = ""
    tls_keyfile: str = ""
    tls_cafile: str = ""
    tls_require_client_cert: bool = True
    #: A store is refused if it would leave less than this free on the disk; 0 sets no limit.
    min_free_mb: int = Field(1024, ge=0)
    ae_titles: dict[str, AeTitle] = Field(default_factory=_default_titles)

    _nulls = null_is_unset(
        "enabled",
        "transfer_syntaxes",
        "repo_type",
        "tls_certfile",
        "tls_keyfile",
        "tls_cafile",
        "min_free_mb",
    )
    _check_syntaxes = field_validator("transfer_syntaxes")(check_transfer_syntaxes)

    @field_validator("ae_titles")
    @classmethod
    def _check_titles(cls, value: dict[str, AeTitle]) -> dict[str, AeTitle]:
        """Each name is an AE title."""
        for title in value:
            validate_ae_title(title)
        return value

    @model_validator(mode="after")
    def _tls_files(self) -> "ScpSettings":
        """A key or an authority without a certificate would leave TLS off unnoticed."""
        if not self.tls_certfile and (self.tls_keyfile or self.tls_cafile):
            raise ValueError("tls_keyfile and tls_cafile need tls_certfile")
        return self


def validate_document(value: dict[str, Any]) -> ScpSettings:
    """A document's value as settings; a bad one is refused, naming the field."""
    return documents.parse(DOCUMENT, ScpSettings, value)


def _from_environment() -> ScpSettings:
    """The settings the environment asks for, with defaults for the rest."""
    values = documents.from_environment(ScpSettings, ENV_PREFIX, exclude=("ae_titles",))
    return documents.parse_environment(ScpSettings, values, ENV_PREFIX)


@contextlib.contextmanager
def scp_lock() -> Iterator[None]:
    """Alone with the document, across processes. Don't take it twice."""
    folder = paths.core_dirs().ephemeral
    with contextlib.ExitStack() as held:
        # Only the taking: a failure inside the block is not the lock's.
        try:
            make_private_dirs(folder)
            held.enter_context(locked(folder / LOCK_NAME))
        except OSError as error:
            raise StorageError(f"the SCP settings can't be locked: {error.strerror}") from None
        yield


def load_scp_settings() -> ScpSettings:
    """The settings, creating the document from the environment the first time."""
    value = config.load_or_seed_config(
        DOCUMENT, lambda: _from_environment().model_dump(mode="json"), logger, paths.CORE
    )
    return validate_document(value)


def peek_scp_settings() -> ScpSettings:
    """The settings the listener would use, creating nothing."""
    try:
        value = config.load_config(DOCUMENT, paths.CORE)
    except ConfigNotFoundError:
        return _from_environment()
    return validate_document(value)


def _completed(current: Any, full: Any) -> Any:
    """`current` with the fields it lacks taken from `full`."""
    if not (isinstance(current, dict) and isinstance(full, dict)):
        return current
    return full | {key: _completed(value, full.get(key)) for key, value in current.items()}


def ensure_document() -> ScpSettings:
    """The settings, with every field written into the document. No value changes."""
    with scp_lock():
        settings = load_scp_settings()
        current = config.load_config(DOCUMENT, paths.CORE)
        completed = _completed(current, settings.model_dump(mode="json"))
        if completed != current:
            config.save_config(DOCUMENT, completed, paths.CORE)
    return settings


def titles_serving(profile: str) -> list[str]:
    """The AE titles whose archive is a profile's."""
    try:
        value = config.load_config(DOCUMENT, paths.CORE)
    except ConfigNotFoundError:
        return []
    titles = validate_document(value).ae_titles
    return sorted(
        title for title, entry in titles.items() if entry.profile.lower() == profile.lower()
    )
