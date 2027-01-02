"""What every archive layout can do."""

from collections.abc import Iterable, Iterator
from pathlib import Path
from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from pydicom.dataset import Dataset

    from iamsupercb.dicom.repo.filesystem import Held


class DicomRepo(Protocol):
    """A store of DICOM instances, each known by its SOP Instance UID.

    What asks about one instance takes the `held` of a `look`, so that work on many of them
    looks through the store once.
    """

    def store(
        self, dataset: "Dataset", data: bytes | None = None, replace: bool = True
    ) -> Path | None:
        """Keep an instance, replacing one with the same SOP Instance UID, and say where. `data`
        is the file to keep when there is one already, so that it isn't encoded again. Without
        `replace`, one that is there already stays, and nothing is said."""
        ...

    def look(self, uids: Iterable[str]) -> "Held":
        """Where each of these instances is."""
        ...

    def retrieve(self, uid: str, held: "Held | None" = None) -> "Dataset":
        """A whole instance."""
        ...

    def find(self, query: "Dataset") -> Iterator["Dataset"]:
        """The headers, without pixels, of the instances a query matches."""
        ...

    def exists(self, uid: str, held: "Held | None" = None) -> bool:
        """Whether an instance is kept."""
        ...

    def version(self, uid: str, held: "Held | None" = None) -> object:
        """What changes whenever the instance is stored again."""
        ...

    def delete(self, uid: str, unchanged_since: object = None, held: "Held | None" = None) -> bool:
        """Remove an instance, unless it was stored again since its `version` was taken."""
        ...
