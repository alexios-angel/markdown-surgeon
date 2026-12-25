"""The syntax tree: each part of a document, with its place in the source."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, field

OBJECT = "\ufffc"
"""Stands among the words for a part that has none to change: code, math, an address."""


@dataclass(eq=False, slots=True)
class Node:
    """One part of a document: the source from offset ``start`` up to ``end``.

    ``type`` is the name that mdast gives it (``heading``, ``link``, ``inlineCode``), or the name
    of the syntax form that found it.
    """

    type: str
    start: int
    end: int
    children: list[Node] = field(default_factory=list)
    attributes: dict[str, str] = field(default_factory=dict)
    value: str = ""
    """Its text, when it is no Markdown. Tabs at the start of its lines read as blanks."""
    inside: tuple[int, int] | None = None
    """The part of the source that ``children`` were read from, when the marks are around it."""
    reads: str | None = None
    """The one character, or nothing, that a reader sees here. None: the words of its children."""
    apart: bool = False
    """Its words stand by themselves, as a footnote's do, and not in the sentence around it."""

    def walk(self, *types: str) -> Iterator[Node]:
        """Yield this node and all below it in reading order; only the ``types``, when given."""
        waiting: list[Node] = [self]
        while waiting:
            node = waiting.pop()
            if not types or node.type in types:
                yield node
            waiting.extend(reversed(node.children))

    @property
    def classes(self) -> list[str]:
        """The names in its ``class`` attribute."""
        return self.attributes.get("class", "").split()

    @property
    def plain(self) -> str:
        """All its words, code and math included, as a heading shows them in a list of contents."""
        if self.reads == "" or self.apart:
            return ""
        words = self.value or "".join(child.plain for child in self.children)
        return words or (self.reads or "").replace(OBJECT, "")
