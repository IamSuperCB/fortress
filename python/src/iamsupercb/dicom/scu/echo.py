"""C-ECHO: asking whether a system is there."""

from iamsupercb.dicom import status
from iamsupercb.dicom.scu.association import Remote, open_association
from iamsupercb.dicom.scu.settings import ScuSettings


def c_echo(settings: ScuSettings, remote: Remote, calling: str | None = None) -> int | None:
    """The status a remote answers an echo with."""
    from pynetdicom.presentation import build_context
    from pynetdicom.sop_class import Verification

    contexts = [build_context(Verification)]
    with open_association(settings, remote, contexts, calling) as association:
        return status.status_code(association.send_c_echo())
