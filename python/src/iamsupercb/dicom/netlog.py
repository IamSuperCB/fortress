"""Keeps the DICOM libraries from writing values, which can name a patient, to a log."""

import logging
import warnings

_done = False


def quiet() -> None:
    """Silence what would quote values, and log only the network library's warnings."""
    global _done
    if _done:
        return
    from pydicom import config

    logging.getLogger("pynetdicom").setLevel(logging.WARNING)
    # pydicom logs each warning as well as raising it, and they quote what was in the file.
    logging.getLogger("pydicom").setLevel(logging.CRITICAL)
    config.settings.reading_validation_mode = config.IGNORE
    config.settings.writing_validation_mode = config.IGNORE
    warnings.filterwarnings("ignore", module=r"py(net)?dicom(\.|$)")
    _done = True
