"""The config documents whose shape the app knows."""

import contextlib
import json
import os
from collections.abc import Callable, Collection
from typing import Any, get_args, get_origin

from iamsupercb import config, paths
from iamsupercb.errors import ConfigInvalidError


def _server_settings() -> Any:
    """The server's settings model."""
    from iamsupercb.fastapi.settings import FastapiSettings

    return FastapiSettings


def _auth_settings() -> Any:
    """The sign-in settings model."""
    from iamsupercb.fastapi.auth.settings import AuthSettings

    return AuthSettings


def _notes_settings() -> Any:
    """The notes settings model."""
    from iamsupercb.notes.locations import NotesSettings

    return NotesSettings


def _scu_settings() -> Any:
    """The DICOM SCU settings model."""
    from iamsupercb.dicom.scu.settings import ScuSettings

    return ScuSettings


def _scp_settings() -> Any:
    """The DICOM SCP settings model."""
    from iamsupercb.dicom.scp.settings import ScpSettings

    return ScpSettings


def _vendors_settings() -> Any:
    """The model of which vendors a profile uses."""
    from iamsupercb.vendors.registry import VendorsSettings

    return VendorsSettings


def _informatics_settings() -> Any:
    """The informatics settings model."""
    from iamsupercb.informatics.settings import InformaticsSettings

    return InformaticsSettings


def _hue_settings() -> Any:
    """The Philips Hue settings model."""
    from iamsupercb.vendors.philips.hue.settings import HueSettings

    return HueSettings


def _caseta_settings() -> Any:
    """The Lutron Caséta settings model."""
    from iamsupercb.vendors.lutron.caseta.settings import CasetaSettings

    return CasetaSettings


def _sectra_settings() -> Any:
    """The Sectra settings model."""
    from iamsupercb.vendors.sectra.settings import SectraSettings

    return SectraSettings


#: The Pydantic model of each known document, by (whether it is core, name). Each value returns the
#: class, so a model's module is loaded only when its document is used.
MODELS: dict[tuple[bool, str], Callable[[], Any]] = {
    (True, "fastapi"): _server_settings,
    (True, "fastapi_auth"): _auth_settings,
    (True, "notes"): _notes_settings,
    (True, "dicom_scp"): _scp_settings,
    (False, "dicom_scu"): _scu_settings,
    (False, "informatics"): _informatics_settings,
    (False, "vendors"): _vendors_settings,
    (False, "vendor_lutron_caseta"): _caseta_settings,
    (False, "vendor_philips_hue"): _hue_settings,
    (False, "vendor_sectra"): _sectra_settings,
}


def changing(name: str, scope: paths.Scope = None) -> contextlib.AbstractContextManager[None]:
    """What to hold while replacing a document that its own commands also change."""
    if scope is paths.CORE and name.lower() == "dicom_scp":
        from iamsupercb.dicom.scp.settings import scp_lock

        return scp_lock()
    if scope is paths.CORE and name.lower() == "notes":
        from iamsupercb.notes.locations import changing_settings

        return changing_settings()
    return contextlib.nullcontext()


def describe(error: ValueError) -> str:
    """The bad fields of a Pydantic validation error, never their values."""
    # A rule about the whole document has no field, and its message is written by the model.
    return ", ".join(
        sorted(
            {
                ".".join(map(str, item["loc"])) or item["msg"].removeprefix("Value error, ")
                for item in error.errors()
            }
        )
    )


def parse(document: str, model: Any, value: dict[str, Any]) -> Any:
    """A document's value as its model."""
    try:
        return model.model_validate(value)
    except ValueError as error:
        raise ConfigInvalidError(
            f"config document {document} is invalid: {describe(error)}"
        ) from None


def from_environment(model: Any, prefix: str, exclude: Collection[str] = ()) -> dict[str, Any]:
    """The fields of a model that the environment sets; a list is JSON or comma-separated."""
    found: dict[str, Any] = {}
    for name, field in model.model_fields.items():
        text = os.environ.get(f"{prefix}{name.upper()}")
        if name in exclude or text is None:
            continue
        if get_origin(field.annotation) is not list:
            found[name] = text
        elif text.lstrip().startswith("["):
            try:
                found[name] = json.loads(text)
            except ValueError:
                raise ConfigInvalidError(f"{prefix}{name.upper()} is not a JSON list") from None
        else:
            found[name] = [part.strip() for part in text.split(",") if part.strip()]
    return found


def parse_environment(model: Any, values: dict[str, Any], prefix: str) -> Any:
    """Settings that came from the environment, as their model."""
    try:
        return model.model_validate(values)
    except ValueError as error:
        raise ConfigInvalidError(
            f"the {prefix}* environment settings are invalid: {describe(error)}"
        ) from None


def check_document(name: str, value: dict[str, Any], scope: paths.Scope = None) -> Any:
    """The document as its model, or None if it has none; a value that doesn't fit is refused."""
    document = config.config_path(name, scope).stem
    load = MODELS.get((scope is paths.CORE, document))
    return None if load is None else parse(document, load(), value)


def _named_by_the_user(model: Any) -> set[str]:
    """The fields that hold settings under names the user chose, such as AE titles."""
    return {
        name
        for name, field in type(model).model_fields.items()
        if get_origin(field.annotation) is dict
        and hasattr(get_args(field.annotation)[1], "model_fields")
    }


def shown_document(name: str, scope: paths.Scope = None) -> dict[str, Any]:
    """A document fit to show, with its secrets replaced."""
    value = config.load_config(name, scope)
    model = check_document(name, value, scope)
    if model is None:
        return config.redact_sensitive_values(value)
    # The model's own view of what the file holds keeps the types that mark secrets.
    value = model.model_dump(exclude_unset=True)
    return config.redact_sensitive_values(value, _named_by_the_user(model))
