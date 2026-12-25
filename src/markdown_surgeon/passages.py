"""The words a reader sees, tied to the places in the source where they stand."""

from __future__ import annotations

import html
import re
from bisect import bisect_right
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import NamedTuple

from .tree import OBJECT, Node

HOLDS_WORDS = {"heading", "paragraph", "tableCell"}
"""The blocks that hold words themselves. All others hold blocks, or none."""

_ODD_BLANKS = r"\t\v\f\x1c-\x1e\x85\u2028\u2029"
_PIECE = re.compile(
    rf"""\\(?P<escaped>[!-/:-@\[-`{{-~])
    | (?P<entity>&(?:\#\d{{1,7}}|\#[xX][\da-fA-F]{{1,6}}|[A-Za-z][A-Za-z\d]*);)
    | (?P<blank>[ {_ODD_BLANKS}]*\r?\n[ \t>]*   # a line end, with the marks of the next line
      | [ {_ODD_BLANKS}]{{2,}} | [{_ODD_BLANKS}])
    """,
    re.VERBOSE,
)


class Run(NamedTuple):
    """Neighbouring words that stand together in the source."""

    at: int
    """Where they begin in the passage's words."""
    start: int
    end: int
    exact: bool
    """The source is these very words. If not, all of it is one character: ``\\*`` is a star."""


class Wrap(NamedTuple):
    """Markup around some of the words, such as emphasis or a link."""

    first: int
    last: int
    node: Node


@dataclass
class Passage:
    """The words of one paragraph, heading, table cell, caption or note.

    Blanks and line ends in a row read as one blank. Code, math, addresses and pictures read as
    one :data:`~markdown_surgeon.tree.OBJECT` each, so that they are never taken for words.
    """

    node: Node
    words: str = ""
    runs: list[Run] = field(default_factory=list)
    wraps: list[Wrap] = field(default_factory=list)
    hidden: list[tuple[int, Node]] = field(default_factory=list)
    """What a reader does not see, such as a comment, with the place in the words where it is."""

    def stretches(self, first: int, last: int) -> list[tuple[int, int]]:
        """Return the parts of the source that hold ``words[first:last]``, in order."""
        found: list[tuple[int, int]] = []
        for index in range(self._run_at(first), len(self.runs)):
            run = self.runs[index]
            stop = self.runs[index + 1].at if index + 1 < len(self.runs) else len(self.words)
            if run.at >= last:
                break
            if stop <= first:
                continue
            start, end = run.start, run.end
            if run.exact:
                start, end = start + max(0, first - run.at), end - max(0, stop - last)
            if found and found[-1][1] == start:
                start = found.pop()[0]
            found.append((start, end))
        return found

    def is_exact(self, first: int, last: int) -> bool:
        """Tell whether ``words[first:last]`` stand in the source just like this."""
        if not self.runs:
            return False
        run = self.runs[self._run_at(first)]
        return run.exact and run.at <= first and last - run.at <= run.end - run.start

    def wraps_in(self, first: int, last: int) -> Iterator[Wrap]:
        """Yield the markup that holds some of ``words[first:last]`` and no others, inner first."""
        for index in range(
            bisect_right(self.wraps, first, key=lambda wrap: wrap.last), len(self.wraps)
        ):
            wrap = self.wraps[index]
            if wrap.last > last:  # they stand in the order of their ends
                break
            if first <= wrap.first < wrap.last:
                yield wrap

    def _run_at(self, place: int) -> int:
        return max(0, bisect_right(self.runs, place, key=lambda run: run.at) - 1)

    def place(self, at: int) -> int:
        """Return where in the source new words go in before ``words[at]``."""
        if at:
            return self.stretches(at - 1, at)[-1][1]
        inside = self.node.inside
        return self.runs[0].start if self.runs else inside[0] if inside else self.node.end


def passages(
    root: Node, text: str, reads: Mapping[Node, str | None] = MappingProxyType({})
) -> Iterator[Passage]:
    """Yield every passage below ``root`` in reading order, without what a reader does not see.

    ``reads`` says of some nodes what they are to read as instead: ``""`` hides them.
    """
    if root.apart or root.type in HOLDS_WORDS:
        gathering = _Gathering(Passage(root), text, reads)
        gathering.nodes(root.children)
        gathering.passage.words = "".join(gathering.parts)
        yield gathering.passage
        for node in gathering.apart:
            yield from passages(node, text, reads)
    else:
        for child in root.children:
            yield from passages(child, text, reads)


@dataclass
class _Gathering:
    """Fills a passage. The words are joined at the end, or a long paragraph would take long."""

    passage: Passage
    text: str
    reads: Mapping[Node, str | None]
    parts: list[str] = field(default_factory=list)
    length: int = 0
    apart: list[Node] = field(default_factory=list)

    def nodes(self, nodes: list[Node]) -> None:
        for node in nodes:
            shows = self.reads.get(node, node.reads)
            if node.type == "text":
                self.words_of(node)
            elif shows is None:
                first = self.length
                self.nodes(node.children)
                self.passage.wraps.append(Wrap(first, self.length, node))
            else:
                self.add(shows, node.start, node.end, exact=False)
                if not shows:
                    self.passage.hidden.append((self.length, node))
                if node.apart:
                    self.apart.append(node)

    def words_of(self, node: Node) -> None:
        text, done = self.text, node.start
        for piece in _PIECE.finditer(text, node.start, node.end):
            start, end = piece.span()
            character = piece["escaped"] or " "
            if piece["entity"]:
                character = html.unescape(piece["entity"])
                if character == piece["entity"]:  # an ampersand that begins no entity
                    continue
            self.add(text[done:start], done, start, exact=True)
            self.add(character if len(character) == 1 else OBJECT, start, end, exact=False)
            done = end
        self.add(text[done : node.end], done, node.end, exact=True)

    def add(self, words: str, start: int, end: int, *, exact: bool) -> None:
        if words:
            self.passage.runs.append(Run(self.length, start, end, exact))
            self.parts.append(words)
            self.length += len(words)
