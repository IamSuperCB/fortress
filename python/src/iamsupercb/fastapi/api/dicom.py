"""How the routes of DICOM data answer a refusal."""

import contextlib
from collections.abc import Iterator

from fastapi import HTTPException

from iamsupercb.dicom.errors import DicomConflictError, DicomNotFoundError, InvalidValueError
from iamsupercb.errors import ProfileError


@contextlib.contextmanager
def answered() -> Iterator[None]:
    """Answer what was refused with its status."""
    try:
        yield
    except DicomNotFoundError as error:
        raise HTTPException(404, str(error)) from None
    except DicomConflictError as error:
        raise HTTPException(409, str(error)) from None
    except InvalidValueError as error:
        raise HTTPException(422, str(error)) from None
    except ProfileError:
        raise HTTPException(404, "No such profile.") from None
