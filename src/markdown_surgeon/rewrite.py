"""Write new words into the source, or refuse when they would not read as they should."""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from itertools import groupby
from typing import NamedTuple

from .errors import MarkdownError
from .escape import escape
from .passages import Passage
from .reading import Edit, Reading, first_difference
from .tree import OBJECT


class Rewording(NamedTuple):
    """New words for ``passage.words[first:last]``."""

    passage: Passage
    first: int
    last: int
    new: str


def rewrite(
    reading: Reading, changes: Iterable[Rewording], marks: tuple[str, str] | None = None
) -> Reading:
    """Return the text with the new words where the first of the old ones stood.

    With ``marks``, the attributes of a deletion and of an insertion, the old words stay and both
    are marked. Raises MarkdownError when any word would then read differently than it should.
    """
    changes = list(changes)
    if not changes:
        return reading
    after = reading.edited(edit for change in changes for edit in _edits(reading, change, marks))
    failed = first_difference(reading, after, _reworded(changes))
    if failed:
        change = next((each for each in changes if each.passage is failed), changes[0])
        raise _refusal(reading, change, "the Markdown around it would then read differently")
    return after


def _edits(reading: Reading, change: Rewording, marks: tuple[str, str] | None) -> Iterator[Edit]:
    passage, first, last, new = change
    if OBJECT in passage.words[first:last] + new:
        raise _refusal(reading, change, "code, math, a picture or an address is part of it")
    ranges = _ranges(change) or [(passage.place(first),) * 2]
    line = reading.text[reading.line_start(ranges[0][0]) : ranges[0][0]]
    written = escape(
        new,
        begins_block=passage.node.type == "paragraph" and (first == 0 or not line.strip(" \t>")),
        in_table=passage.node.type == "tableCell",
    )
    for start, end in ranges:
        if marks is None:
            yield Edit(start, end, written)
        else:
            yield from _marked(start, end, written, *marks)
        written = ""


def _marked(start: int, end: int, new: str, deletion: str, insertion: str) -> Iterator[Edit]:
    if start < end:
        yield Edit(start, start, "[")
        yield Edit(end, end, f"]{deletion}")
    if new:
        yield Edit(end, end, f"[{new}]{insertion}")


def _ranges(change: Rewording) -> list[tuple[int, int]]:
    """Return the parts of the source that go: the old words, and markup left without any."""
    passage, first, last, new = change
    ranges = passage.stretches(first, last)
    for _, _, node in passage.wraps_in(first, last):
        if new and node.start <= ranges[0][0] < node.end:
            continue
        if not any(part.apart or part.reads == "" for part in node.walk()):
            outside = [part for part in ranges if not node.start <= part[0] < node.end]
            ranges = sorted([*outside, (node.start, node.end)])
    joined: list[tuple[int, int]] = []
    for start, end in ranges:
        if joined and joined[-1][1] == start:
            start = joined.pop()[0]
        joined.append((start, end))
    return joined


def _reworded(changes: list[Rewording]) -> dict[int, str]:
    """Return the new words of each passage that changes, under its ``id``."""
    words: dict[int, str] = {}
    for _, group in groupby(changes, key=lambda change: id(change.passage)):
        parts, done = [], 0
        for passage, first, last, new in group:
            parts += [passage.words[done:first], new]
            done = last
        words[id(passage)] = "".join([*parts, passage.words[done:]])
    return words


def _refusal(reading: Reading, change: Rewording, why: str) -> MarkdownError:
    old = change.passage.words[change.first : change.last].replace(OBJECT, "...")
    line = reading.line(change.passage.place(change.first))
    what = f"{old!r} cannot be changed" if old else f"{change.new!r} cannot go in"
    return MarkdownError(f"line {line}: {what}: {why}")
