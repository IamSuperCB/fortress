"""What to open in the PACS: a patient and/or an accession, for a user."""

import re
import time

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

# Characters that would change how the receiver splits the query string, and half a surrogate pair,
# which can't be sealed.
_FORBIDDEN = re.compile(r"[&=#\s\x00-\x1f\x7f\ud800-\udfff]")


def has_forbidden_characters(value: str) -> bool:
    """Whether `value` holds a character that would change how the receiver splits the query."""
    return bool(_FORBIDDEN.search(value))


#: Each identifier and the group it belongs to.
_PAIRS = (
    ("patient_id", "mrn_integration_id"),
    ("accession_number", "acc_no_integration_id"),
)


class LaunchRequest(BaseModel):
    """The parameters of one launch.

    A launch needs a patient (`patient_id` with `mrn_integration_id`), an accession
    (`accession_number` with `acc_no_integration_id`), or both, plus the `user_id` to sign
    in. An identifier without its integration id is refused, never left out: the receiver
    could not check the one against the other. Empty strings count as unset. Values are not
    escaped (the receiver reads the sealed
    text as a query string), so any that contain `&`, `=`, `#`, whitespace or control
    characters are refused instead of silently changing meaning.
    """

    model_config = ConfigDict(frozen=True)

    user_id: str = Field(min_length=1)
    patient_id: str | None = None
    mrn_integration_id: str | None = None
    accession_number: str | None = None
    acc_no_integration_id: str | None = None

    @field_validator(
        "user_id",
        "patient_id",
        "mrn_integration_id",
        "accession_number",
        "acc_no_integration_id",
        mode="before",
    )
    @classmethod
    def _trim(cls, value: str | None) -> str | None:
        return value.strip() if isinstance(value, str) else value

    @field_validator("*")
    @classmethod
    def _safe_characters(cls, value: str | None) -> str | None:
        if value and has_forbidden_characters(value):
            raise ValueError("must not contain &, =, #, whitespace or control characters")
        return value

    @model_validator(mode="after")
    def _complete_identifiers(self) -> "LaunchRequest":
        if not any(getattr(self, name) and getattr(self, group) for name, group in _PAIRS):
            raise ValueError(
                "give a patient (patient_id and mrn_integration_id) or an accession "
                "(accession_number and acc_no_integration_id)"
            )
        for name, group in _PAIRS:
            if getattr(self, name) and not getattr(self, group):
                raise ValueError(f"{name} is given without {group}, so it would be left out")
        return self

    def plain_text(self, now: float | None = None) -> str:
        """The query string to seal: each pair that is given, then `user_id` and `time`."""
        parts: list[str] = []
        if self.patient_id:
            parts += [f"pat_id={self.patient_id}", f"mrn_integration_id={self.mrn_integration_id}"]
        if self.accession_number:
            parts += [
                f"acc_no={self.accession_number}",
                f"acc_no_integration_id={self.acc_no_integration_id}",
            ]
        parts += [f"user_id={self.user_id}", f"time={int(time.time() if now is None else now)}"]
        return "&".join(parts)
