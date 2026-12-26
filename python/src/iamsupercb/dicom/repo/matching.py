"""What a query matches: one set of rules for every archive and for its index."""

import fnmatch
import re
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pydicom.dataset import Dataset

# QueryRetrieveLevel says how to search, and SpecificCharacterSet how text is written.
_NOT_MATCHED = frozenset({0x00080052, 0x00080005})

#: For each attribute matched on, its tag and the patterns any of which will do.
Conditions = list[tuple[int, list[re.Pattern[str]]]]


def values(value: object) -> list[str]:
    """An element's value as strings: one for each value of a list."""
    from pydicom.multival import MultiValue

    if value is None:
        return []
    found: list[str] = []
    for item in value if isinstance(value, list | tuple | MultiValue) else (value,):
        text = item.decode(errors="replace") if isinstance(item, bytes) else str(item)
        found.extend(text.split("\\"))
    return found


def _pattern(text: str) -> re.Pattern[str]:
    """`*` and `?` wildcards, and everything else as it is."""
    # `fnmatch` treats `[` as the start of a set, and its pattern can't blow up on many `*`.
    return re.compile(fnmatch.translate(text.replace("[", "[[]")))


def conditions(query: "Dataset") -> Conditions:
    """What a query asks to match: not empty values, sequences or the level."""
    found: Conditions = []
    for element in query:
        if element.tag in _NOT_MATCHED or element.VR == "SQ" or element.tag.element == 0:
            continue
        alternatives = [_pattern(text) for text in values(element.value) if text]
        if alternatives:
            found.append((int(element.tag), alternatives))
    return found


def any_match(alternatives: list[re.Pattern[str]], present: list[str]) -> bool:
    """Whether a value matches in full one of the patterns."""
    # A missing value is matched only by `*`, which asks for nothing.
    return any(pattern.match(value) for pattern in alternatives for value in present or [""])


def matches(dataset: "Dataset", wanted: Conditions) -> bool:
    """Whether an instance meets every condition."""
    return all(
        any_match(alternatives, values(dataset[tag].value) if tag in dataset else [])
        for tag, alternatives in wanted
    )
