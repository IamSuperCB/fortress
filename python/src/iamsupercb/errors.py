"""The errors the library raises for failures a user should see."""


class CoreError(Exception):
    """A failure that a command prints as one line and a route answers with a status."""


class ConfigNotFoundError(CoreError):
    """A config document does not exist."""


class ConfigInvalidError(CoreError):
    """A config document or setting can't be used."""


class ProfileError(CoreError):
    """A profile is missing, badly named or protected."""


class StorageError(CoreError):
    """A file or folder can't be written or kept private."""


class PortUnavailableError(CoreError, RuntimeError):
    """A port can't be listened on."""


class ServiceDiedError(CoreError):
    """A running service stopped by itself."""


class NoteError(CoreError):
    """A note operation failed."""


class NoteNotFoundError(NoteError):
    """A note or location does not exist."""


class NoteExistsError(NoteError):
    """A note or location exists already."""


class NoteConflictError(NoteError):
    """A note changed since it was read."""


class NoteLockedError(NoteError):
    """A note is checked out by someone else."""


class NoteForbiddenError(NoteError):
    """The caller may not do this to a note."""


class NoteTooLargeError(NoteError):
    """A note or image is over its size limit."""


class NoteTypeError(NoteError):
    """A file is not of a type the notes accept."""
