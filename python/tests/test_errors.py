"""The error tree."""

from iamsupercb import errors


def test_every_error_is_a_core_error() -> None:
    """Anything the library raises for a user can be caught as one type."""
    found = [
        value
        for value in vars(errors).values()
        if isinstance(value, type) and issubclass(value, Exception)
    ]
    assert len(found) > 1
    assert all(issubclass(error, errors.CoreError) for error in found)


def test_note_errors_and_port_errors() -> None:
    """Note errors share a parent, and a port error is also a runtime error."""
    assert issubclass(errors.NoteConflictError, errors.NoteError)
    assert issubclass(errors.PortUnavailableError, RuntimeError)
