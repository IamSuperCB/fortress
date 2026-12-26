"""Other DICOM systems: AE titles, who may call, and where to send."""

import ipaddress
import re

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from iamsupercb.dicom.errors import InvalidValueError
from iamsupercb.dicom.transfer_syntaxes import normalize_transfer_syntaxes


def validate_ae_title(value: str) -> str:
    """An AE title of 1 to 16 printable ASCII characters."""
    if not 1 <= len(value) <= 16:
        raise InvalidValueError("an AE title has 1 to 16 characters")
    # A backslash separates values in DICOM, and a slash would end a web address.
    if not all(" " <= c <= "~" and c not in "\\/" for c in value):
        raise InvalidValueError("an AE title is printable ASCII without \\ or /")
    if value != value.strip():
        raise InvalidValueError("an AE title has no space at either end")
    # A browser takes these for steps in an address.
    if value in {".", ".."}:
        raise InvalidValueError("an AE title can't be . or ..")
    return value


def null_is_unset(*names: str):
    """A model validator under which an explicit `null` leaves these fields at their defaults.
    An earlier generation wrote its unset ones so."""

    def drop(cls, values: object) -> object:
        if not isinstance(values, dict):
            return values
        return {
            key: value for key, value in values.items() if value is not None or key not in names
        }

    return model_validator(mode="before")(classmethod(drop))


class _Peer(BaseModel):
    """Something with an AE title."""

    model_config = ConfigDict(extra="forbid")

    ae_title: str

    _check_title = field_validator("ae_title")(validate_ae_title)


class AllowedCaller(_Peer):
    """A calling AE title that is accepted, from any host or from an address or subnet."""

    host: str = Field("", max_length=253)

    _nulls = null_is_unset("host")

    @field_validator("host")
    @classmethod
    def _check_host(cls, value: str) -> str:
        """An address or subnet: a name could be made to point anywhere."""
        if not value:
            return value
        # `ipaddress` takes any text after a `%`, line breaks too, and a host goes into the log.
        if not re.fullmatch(r"[A-Za-z0-9._:%/-]+", value):
            raise InvalidValueError("a caller's host is an IP address or subnet")
        try:
            ipaddress.ip_network(value, strict=False)
        except ValueError:
            raise InvalidValueError("a caller's host is an IP address or subnet") from None
        return value

    def allows(self, ae_title: str, address: str) -> bool:
        """Whether a caller with this title and address is this one."""
        if ae_title.strip() != self.ae_title:
            return False
        if not self.host:
            return True
        try:
            found = ipaddress.ip_address(address)
        except ValueError:
            return False
        # An IPv4 caller of an IPv6 listener arrives as `::ffff:10.0.0.5`.
        found = getattr(found, "ipv4_mapped", None) or found
        return found in ipaddress.ip_network(self.host, strict=False)


class Destination(_Peer):
    """Where a C-MOVE may send."""

    host: str = Field(min_length=1, max_length=253, pattern=r"^[A-Za-z0-9._:%-]+$")
    port: int = Field(ge=1, le=65535)
    tls: bool = False
    transfer_syntaxes: list[str] = []

    _nulls = null_is_unset("transfer_syntaxes")
    _check_syntaxes = field_validator("transfer_syntaxes")(normalize_transfer_syntaxes)
