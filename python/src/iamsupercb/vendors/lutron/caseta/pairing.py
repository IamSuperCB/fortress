"""Pairing: getting a hub to sign a certificate for this app, which takes a press of its button.

This alone is done by `pylutron-caseta`, which holds the certificate and key of Lutron's own app
that a hub asks for, and checks that the hub is Lutron's. It is loaded only to pair.
"""

import asyncio
import ssl
from collections.abc import Callable

from iamsupercb import config, documents, paths
from iamsupercb.log import get_logger
from iamsupercb.vendors.lutron.caseta.errors import CasetaCertificateError, CasetaError
from iamsupercb.vendors.lutron.caseta.settings import CasetaSettings

logger = get_logger(__name__)


def asked_of(host: str | None, scope: paths.Scope = None) -> CasetaSettings:
    """A profile's settings with the address to pair with, where one is given."""
    settings = CasetaSettings.load(scope)
    given = {"host": host} if host is not None else {}
    wanted = documents.parse(
        settings.document, CasetaSettings, {**settings.document_values(), **given}
    )
    if not wanted.host:
        raise CasetaError("no address: give the hub's with --host (your router shows it)")
    return wanted


def pair(
    settings: CasetaSettings,
    scope: paths.Scope = None,
    ready: Callable[[], None] | None = None,
) -> CasetaSettings:
    """Get a certificate from the hub at the settings' address, and keep it with its key and the
    hub's authority. It blocks until the button is pressed, for up to 3 minutes; `ready` is called
    when the hub is waiting for that.

    Raises:
        CasetaError: the hub can't be reached or would not pair, or the button was not pressed.
    """
    from pylutron_caseta.pairing import async_pair

    waiting = False

    def press() -> None:
        nonlocal waiting
        waiting = True
        if ready:
            ready()

    where = f"at {settings.host}"
    try:
        given = asyncio.run(async_pair(settings.host, press))
        values = {
            **settings.document_values(),
            "private_key": given["key"],
            "certificate": given["cert"],
            "hub_ca": given["ca"],
        }
    except TimeoutError:
        if waiting:
            raise CasetaError(
                "the button on the back of the hub was not pressed in time: run it again"
            ) from None
        raise CasetaError(f"the Caséta hub {where} did not answer") from None
    except ssl.SSLError:
        raise CasetaCertificateError(
            f"what answers {where} is not a Lutron hub, or would not pair"
        ) from None
    except (OSError, UnicodeError) as error:
        reason = getattr(error, "strerror", None) or type(error).__name__
        raise CasetaError(f"the Caséta hub {where} can't be reached: {reason}") from None
    # The library takes what answers to be a hub, and fails in these ways when it isn't.
    except (AttributeError, KeyError, TypeError, ValueError) as error:
        raise CasetaError(
            f"what answers {where} did not pair as a Caséta hub does ({type(error).__name__})"
        ) from None
    paired = documents.parse(settings.document, CasetaSettings, values)
    config.save_config(paired.document, paired.document_values(), scope)
    logger.info("Caséta hub paired")
    return paired
