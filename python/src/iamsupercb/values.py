"""What a value that ends up in a launch query may not be: one rule for the launcher, and for
the settings and stores that keep values for it."""

import re

#: The longest value a launch may hold.
MAX_VALUE_LENGTH = 200

# Characters that would change how the receiver splits the query string, `%`, which would too if
# the receiver decoded the text first, control characters, and half a surrogate pair, which can't
# be sealed.
_FORBIDDEN = re.compile(r"[&=#%\s\x00-\x1f\x7f-\x9f\ud800-\udfff]")


def has_forbidden_characters(value: str) -> bool:
    """Whether `value` holds a character that would change how the receiver splits the query."""
    return bool(_FORBIDDEN.search(value))


def value_problem(value: str) -> str | None:
    """Why a launch could not hold `value`, or None."""
    if len(value) > MAX_VALUE_LENGTH:
        return f"at most {MAX_VALUE_LENGTH} characters"
    if has_forbidden_characters(value):
        return "must not contain &, =, #, %, whitespace or control characters"
    return None
