"""The sign-in settings, in the core document `fastapi_auth`."""

import secrets
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, SecretStr, model_validator

from iamsupercb import config, documents, paths
from iamsupercb.log import get_logger

DOCUMENT = "fastapi_auth"
ENV_PREFIX = "IAMSUPERCB_FASTAPI_AUTH_"

logger = get_logger(__name__)


class AuthSettings(BaseModel):
    """Which ways of signing in are on, and how long what they give lasts."""

    model_config = ConfigDict(extra="forbid")

    jwt_secret_key: SecretStr = Field(min_length=32)
    jwt_algorithm: Literal["HS256", "HS384", "HS512"] = "HS256"
    issuer: str = Field("iamsupercb", min_length=1)
    access_expire_minutes: int = Field(30, gt=0)
    refresh_expire_minutes: int = Field(10080, gt=0)
    # How long one sign-in can be renewed, after which it is done again.
    session_expire_minutes: int = Field(43200, gt=0)
    challenge_ttl_seconds: int = Field(60, gt=0)
    login_max_attempts: int = Field(5, gt=0)
    login_lockout_seconds: int = Field(60, ge=0)
    os_user_enabled: bool = True
    ed25519_enabled: bool = True
    msal_enabled: bool = False
    msal_client_id: str = ""
    # The directory's ID, which also goes into Microsoft's address, so it can't hold a `/`.
    msal_tenant_id: str = Field("", pattern=r"^[A-Za-z0-9.-]*$")
    msal_client_secret: SecretStr = SecretStr("")
    msal_redirect_uri: str = ""
    msal_scopes: list[str] = []
    msal_allowed_users: list[str] = []

    @model_validator(mode="after")
    def _msal_is_complete(self) -> "AuthSettings":
        """Microsoft sign-in needs to know who is asking it."""
        if self.msal_enabled and not (
            self.msal_client_id
            and self.msal_tenant_id
            and self.msal_client_secret.get_secret_value()
        ):
            raise ValueError(
                "msal_enabled needs msal_client_id, msal_tenant_id and msal_client_secret"
            )
        return self


def _seed() -> dict[str, Any]:
    """A first document: the environment's choices and a new signing secret."""
    # The environment never supplies the secret.
    values = documents.from_environment(AuthSettings, ENV_PREFIX, exclude={"jwt_secret_key"})
    values["jwt_secret_key"] = secrets.token_urlsafe(64)
    settings = documents.parse_environment(AuthSettings, values, ENV_PREFIX)
    return {
        **settings.model_dump(mode="json"),
        "jwt_secret_key": settings.jwt_secret_key.get_secret_value(),
        "msal_client_secret": settings.msal_client_secret.get_secret_value(),
    }


def load_auth_settings() -> AuthSettings:
    """The settings, creating the document the first time."""
    value = config.load_or_seed_config(DOCUMENT, _seed, logger, paths.CORE)
    return documents.parse(DOCUMENT, AuthSettings, value)
