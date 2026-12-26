"""Keeps the DICOM libraries from writing values, which can name a patient, to a log."""

import logging
import warnings

_done = False


def quiet() -> None:
    """Silence the libraries' logging and warnings, which quote values."""
    global _done
    if _done:
        return
    from pydicom import config

    # Its errors carry a handler's exception or the element that would not encode. It has no
    # critical messages, so this stops all of it; what matters is logged by this library.
    logging.getLogger("pynetdicom").setLevel(logging.CRITICAL)
    # pydicom logs each warning as well as raising it, and they quote what was in the file.
    logging.getLogger("pydicom").setLevel(logging.CRITICAL)
    config.settings.reading_validation_mode = config.IGNORE
    config.settings.writing_validation_mode = config.IGNORE
    warnings.filterwarnings("ignore", module=r"py(net)?dicom(\.|$)")
    _done = True
