"""One text and what was read from it. An edit makes a new reading and leaves the old one alone."""

from __future__ import annotations

import re
from bisect import bisect_right
from collections.abc import Iterable, Mapping, Sequence
from functools import cached_property
from typing import NamedTuple

from .parser import parse
from .passages import Passage, passages
from .syntax import Form
from .tree import OBJECT, Node


class Edit(NamedTuple):
    """Put ``new`` in place of ``text[start:end]``."""

    start: int
    end: int
    new: str


class Reading:
    """A text with its tree and its passages, which are read when they are first asked for."""

    def __init__(self, text: str, forms: Sequence[Form] = ()) -> None:
        self.text = text
        self.forms = tuple(forms)

    @cached_property
    def root(self) -> Node:
        """The syntax tree."""
        return parse(self.text, self.forms)

    @cached_property
    def passages(self) -> list[Passage]:
        """Every stretch of words, in reading order."""
        return list(passages(self.root, self.text))

    @cached_property
    def newline(self) -> str:
        """The line end that this text uses."""
        first = re.search(r"\r\n?|\n", self.text)
        return first[0] if first else "\n"

    @cached_property
    def _line_starts(self) -> list[int]:
        return [0, *(match.end() for match in re.finditer(r"\r\n?|\n", self.text))]

    def line(self, offset: int) -> int:
        """Return the number of the line that holds an offset. The first line is 1."""
        return bisect_right(self._line_starts, offset)

    def line_start(self, offset: int) -> int:
        """Return the offset at which the line around an offset begins."""
        return self._line_starts[self.line(offset) - 1]

    def next_line(self, offset: int) -> int:
        """Return the offset at which the line after the one around an offset begins."""
        line = self.line(offset)
        return self._line_starts[line] if line < len(self._line_starts) else len(self.text)

    def edited(self, edits: Iterable[Edit]) -> Reading:
        """Return the reading of the text with every edit made. They must not overlap."""
        parts, done = [], 0
        for start, end, new in sorted(edits, key=lambda edit: edit[:2]):
            if start < done:
                raise ValueError(f"two edits overlap at offset {start}")
            parts += [self.text[done:start], new]
            done = end
        return Reading("".join([*parts, self.text[done:]]), self.forms)


def first_difference(before: Reading, after: Reading, changed: Mapping[int, str]) -> Passage | None:
    """Return the first passage that does not read as it should after an edit, or None.

    ``changed`` holds the new words of a passage under its ``id``. All others read as before.
    """
    wanted = [(each, _tidy(changed.get(id(each), each.words))) for each in before.passages]
    wanted = [pair for pair in wanted if pair[1]]
    found = [words for each in after.passages if (words := _tidy(each.words))]
    for (passage, words), read in zip(wanted, found, strict=False):
        if read != words and not (id(passage) in changed and _reads_as(read, words)):
            return passage
    if len(found) < len(wanted):
        return wanted[len(found)][0]
    return before.passages[-1] if len(found) > len(wanted) else None


def _tidy(words: str) -> str:
    return " ".join(words.split())


def _reads_as(read: str, words: str) -> bool:
    """Tell whether they differ only where the parser now sees an address in the new words."""
    return bool(re.fullmatch(re.escape(read).replace(OBJECT, r"\S+"), words))
