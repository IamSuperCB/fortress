"""What every archive layout can do."""

from collections.abc import Iterator
from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from pydicom.dataset import Dataset


class DicomRepo(Protocol):
    """A store of DICOM instances, each known by its SOP Instance UID."""

    def store(self, dataset: "Dataset", data: bytes | None = None) -> None:
        """Keep an instance, replacing one with the same SOP Instance UID. `data` is the file to
        keep when there is one already, so that it isn't encoded again."""
        ...

    def retrieve(self, uid: str) -> "Dataset":
        """A whole instance."""
        ...

    def find(self, query: "Dataset") -> Iterator["Dataset"]:
        """The headers, without pixels, of the instances a query matches."""
        ...

    def exists(self, uid: str) -> bool:
        """Whether an instance is kept."""
        ...

    def delete(self, uid: str) -> None:
        """Remove an instance."""
        ...
