"""The base of a request body that holds nothing unexpected."""

from pydantic import BaseModel, ConfigDict, model_validator

from iamsupercb.fastapi.limits import MAX_BODY_KEYS


class RequestBody(BaseModel):
    """A request body, which holds nothing unexpected."""

    model_config = ConfigDict(extra="forbid")

    @model_validator(mode="before")
    @classmethod
    def _few_keys(cls, data: object) -> object:
        """One problem for a body of countless unknown keys, not one for each."""
        # A model with many fields may have twice as many keys as fields, so that a full body with
        # a misspelt one is still told which.
        most = max(MAX_BODY_KEYS, 2 * len(cls.model_fields))
        if isinstance(data, dict) and len(data) > most:
            raise ValueError("too many keys")
        return data
