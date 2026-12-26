"""A profile's settings for asking other systems, in its document `dicom_scu`."""

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from iamsupercb import config, documents, paths
from iamsupercb.dicom.remote import null_is_unset, validate_ae_title
from iamsupercb.dicom.transfer_syntaxes import normalize_transfer_syntaxes
from iamsupercb.log import get_logger

DOCUMENT = "dicom_scu"
ENV_PREFIX = "IAMSUPERCB_DICOM_SCU_"

logger = get_logger(__name__)


def _default_title() -> str:
    """This app's calling AE title."""
    return f"{paths.app_name().upper()[:12]}_SCU"


class ScuSettings(BaseModel):
    """Who to call as, where to call by default, and how."""

    model_config = ConfigDict(extra="forbid")

    ae_title: str = Field(default_factory=_default_title)
    default_remote_host: str = Field("localhost", min_length=1)
    default_remote_port: int = Field(104, ge=1, le=65535)
    default_remote_ae: str = "REMOTE_SCP"
    timeout: int = Field(30, ge=1)
    max_pdu_length: int = Field(16382, ge=0)
    transfer_syntaxes: list[str] = []
    tls: bool = False
    tls_verify: bool = True
    tls_cafile: str = ""
    tls_certfile: str = ""
    tls_keyfile: str = ""
    tls_server_hostname: str = ""

    _nulls = null_is_unset(
        "transfer_syntaxes", "tls_cafile", "tls_certfile", "tls_keyfile", "tls_server_hostname"
    )
    _check_titles = field_validator("ae_title", "default_remote_ae")(validate_ae_title)
    _check_syntaxes = field_validator("transfer_syntaxes")(normalize_transfer_syntaxes)

    @model_validator(mode="after")
    def _key_and_certificate(self) -> "ScuSettings":
        """A key is no use without its certificate."""
        if self.tls_keyfile and not self.tls_certfile:
            raise ValueError("tls_keyfile needs tls_certfile")
        return self


def _from_environment() -> ScuSettings:
    """The settings the environment asks for, with defaults for the rest."""
    values = documents.from_environment(ScuSettings, ENV_PREFIX)
    return documents.parse_environment(ScuSettings, values, ENV_PREFIX)


def load_scu_settings(scope: paths.Scope = None) -> ScuSettings:
    """A profile's settings, creating the document from the environment the first time."""
    value = config.load_or_seed_config(
        DOCUMENT, lambda: _from_environment().model_dump(mode="json"), logger, scope
    )
    return documents.parse(DOCUMENT, ScuSettings, value)
