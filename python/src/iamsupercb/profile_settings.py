"""Settings kept in a document of a profile, filled from the environment when it is first made."""

from typing import Any, ClassVar, Self

from pydantic import BaseModel, ConfigDict

from iamsupercb import config, documents, paths
from iamsupercb.errors import ConfigNotFoundError
from iamsupercb.log import get_logger

logger = get_logger(__name__)


class ProfileSettings(BaseModel):
    """The settings in a profile's document `document`.

    A subclass names the document and its fields. The environment's variables, named by
    `env_prefix`, fill the document when it is first made, and nothing after that.
    """

    model_config = ConfigDict(extra="forbid")

    document: ClassVar[str]
    env_prefix: ClassVar[str]

    @classmethod
    def load(cls, scope: paths.Scope = None) -> Self:
        """A profile's settings, creating the document the first time."""
        value = config.load_or_seed_config(
            cls.document, lambda: cls._from_environment().document_values(), logger, scope
        )
        return documents.parse(cls.document, cls, value)

    @classmethod
    def peek(cls, scope: paths.Scope = None) -> Self:
        """The settings `load` would give, creating nothing."""
        try:
            value = config.load_config(cls.document, scope)
        except ConfigNotFoundError:
            return cls._from_environment()
        return documents.parse(cls.document, cls, value)

    @classmethod
    def _from_environment(cls) -> Self:
        """The settings the environment asks for, with defaults for the rest."""
        values = documents.from_environment(cls, cls.env_prefix)
        return documents.parse_environment(cls, values, cls.env_prefix)

    def document_values(self) -> dict[str, Any]:
        """What a document holding these settings says."""
        return self.model_dump(mode="json")
