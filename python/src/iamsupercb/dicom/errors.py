"""The errors the DICOM modules raise. Their messages never hold patient data or a path."""

from iamsupercb.errors import CoreError


class DicomError(CoreError):
    """A DICOM operation failed."""


class DicomStoreError(DicomError):
    """An instance can't be stored or removed."""


class DicomNotFoundError(DicomError):
    """There is no such instance, AE title or destination."""


class DicomConflictError(DicomError):
    """What was asked clashes with what is there."""


class InvalidValueError(DicomError, ValueError):
    """A value such as an AE title or a transfer syntax is not valid."""


class InvalidQueryError(InvalidValueError):
    """A query or filter can't be used."""


class DicomServerError(DicomError):
    """The DICOM listener can't do what was asked."""
