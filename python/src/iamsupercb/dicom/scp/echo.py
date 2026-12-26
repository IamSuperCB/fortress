"""C-ECHO: saying that the listener is there."""

from typing import TYPE_CHECKING

from iamsupercb.dicom import status

if TYPE_CHECKING:
    from pynetdicom.events import Event


def handle_echo(event: "Event") -> int:
    """Answer an echo."""
    return status.SUCCESS
