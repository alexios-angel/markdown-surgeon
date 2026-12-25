"""Find which square bracket closes which."""

from __future__ import annotations

import re
from functools import lru_cache

# An escape and a piece of code hold no bracket that counts.
_PARTS = re.compile(r"\\.|(?<!`)(`+)(?!`).*?(?<!`)\1(?!`)|[\[\]]", re.DOTALL)


@lru_cache(maxsize=32)
def pairs(text: str) -> dict[int, int]:
    """Return the place of each ``[`` that is closed, with the place of its ``]``."""
    closed: dict[int, int] = {}
    waiting: list[int] = []
    for match in _PARTS.finditer(text):
        if match[0] == "[":
            waiting.append(match.start())
        elif match[0] == "]" and waiting:
            closed[waiting.pop()] = match.start()
    return closed
