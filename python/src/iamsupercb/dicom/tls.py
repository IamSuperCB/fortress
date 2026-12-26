"""TLS for DICOM associations."""

import ssl

from iamsupercb.dicom.errors import DicomError
from iamsupercb.log import get_logger

logger = get_logger(__name__)


def _no_password() -> str:
    """Refuse an encrypted key, rather than ask for its password at a terminal."""
    return ""


def _failed() -> DicomError:
    """An error that names no file."""
    return DicomError("the TLS certificate, key or authority file can't be loaded")


def build_server_context(
    certfile: str, keyfile: str, cafile: str = "", require_client_cert: bool = True
) -> ssl.SSLContext:
    """A listener's context. With a `cafile` it checks its clients' certificates."""
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    try:
        context.load_cert_chain(certfile, keyfile or None, password=_no_password)
        if cafile:
            context.load_verify_locations(cafile)
            context.verify_mode = ssl.CERT_REQUIRED if require_client_cert else ssl.CERT_OPTIONAL
    except (OSError, ValueError):  # ssl.SSLError is an OSError
        raise _failed() from None
    return context


def build_client_context(
    cafile: str = "", certfile: str = "", keyfile: str = "", verify: bool = True
) -> ssl.SSLContext:
    """A caller's context, which checks the server's certificate and name."""
    try:
        context = ssl.create_default_context(cafile=cafile or None)
        context.minimum_version = ssl.TLSVersion.TLSv1_2
        if certfile:
            context.load_cert_chain(certfile, keyfile or None, password=_no_password)
    except (OSError, ValueError):
        raise _failed() from None
    if not verify:
        context.check_hostname = False
        context.verify_mode = ssl.CERT_NONE
        logger.warning("TLS certificates are not checked, so the peer could be anyone")
    return context


def warn_if_exposed(host: str, tls_on: bool, what: str) -> None:
    """Warn when a listener that other machines can reach has no TLS."""
    from iamsupercb.fastapi.settings import is_loopback

    if not tls_on and not is_loopback(host):
        logger.warning(
            "%s can be reached by other machines and TLS is off: images and names travel in "
            "clear text",
            what,
        )
