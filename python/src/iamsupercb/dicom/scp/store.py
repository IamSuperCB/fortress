"""C-STORE: keeping what a caller sends in the archive of the AE title it called."""

from collections.abc import Callable
from typing import TYPE_CHECKING

from iamsupercb.dicom import receive, status

if TYPE_CHECKING:
    from pynetdicom.events import Event


def make_handle_store(stored: Callable[[str], None]) -> Callable[["Event"], int]:
    """A store handler that reports to `stored` the AE title of each instance kept."""

    def handle_store(event: "Event") -> int:
        """Keep an instance."""
        session = getattr(event.assoc, "scp_session", None)
        if session is None:  # an association that was never routed
            return status.STORE_REJECTED
        route = session.route
        result = receive.keep(event, route.archive, route.min_free_bytes)
        if result == status.SUCCESS:
            session.stored += 1
            stored(route.ae_title)
        else:
            session.refused += 1
        return result

    return handle_store
