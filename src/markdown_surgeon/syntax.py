"""The contract for a syntax plug-in: a list of forms that teach the parser more Markdown."""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Protocol


@dataclass(frozen=True)
class Found:
    """What a form found at the place where it was asked to look."""

    end: int
    """Where it ends: an offset in the text, or for a block the number of the line after it."""
    inside: tuple[int, int] | None = None
    """The part of it that is Markdown again, from and up to, counted like ``end``."""
    attributes: dict[str, str] = field(default_factory=dict)
    value: str = ""
    """Its text, when it is no Markdown, such as a formula."""
    reads: str | None = None
    """What a reader sees: ``""`` for nothing, or one character. None: the words ``inside`` it,
    or something without words that no edit may touch when nothing is inside."""
    apart: bool = False
    """Its words stand by themselves, as a footnote's do, and not in the sentence around it."""
    margin: int = 0
    """For a block: how many blanks to take from the start of each line ``inside`` it."""


class InlineReader(Protocol):
    """Reads a form that stands inside a paragraph, a heading or a table cell."""

    def __call__(self, text: str, start: int, /) -> Found | None:
        """Return what stands at ``text[start]``, or None when it is not this form.

        ``text`` is the whole paragraph, without the indentation and the ``>`` of its lines.
        ``text[start]`` is the form's opener. It must not raise.
        """
        ...


class BlockReader(Protocol):
    """Reads a form that takes whole lines."""

    def __call__(self, lines: Sequence[str], start: int, /) -> Found | None:
        """Return what begins on ``lines[start]``, or None when it is not this form.

        ``lines`` are those of the whole file, list item or quote, and end in a line feed. It must
        not raise.
        """
        ...


@dataclass(frozen=True)
class InlineForm:
    """A form inside a line. ``name`` is its node type, ``opener`` the character it starts with."""

    name: str
    opener: str
    read: InlineReader


@dataclass(frozen=True)
class BlockForm:
    """A form of whole lines, which starts a block: never in the middle of a paragraph.

    ``opener`` is a regular expression for the start of its first line, up to three blanks aside.
    """

    name: str
    opener: str
    read: BlockReader
    under: str = ""
    """For a form whose first line may look like any other, as the names over the columns of a
    table do: a regular expression for the line under it. The reader still gets the first line."""


Form = InlineForm | BlockForm


def pattern(expression: str, *, reads: str | None = None, apart: bool = False) -> InlineReader:
    """Make a reader from a regular expression.

    The group ``words`` is Markdown again, the group ``value`` is text that is not, and every
    other named group becomes an attribute.
    """
    compiled = re.compile(expression, re.DOTALL)

    def read(text: str, start: int) -> Found | None:
        match = compiled.match(text, start)
        if match is None:
            return None
        named = {name: words for name, words in match.groupdict().items() if words is not None}
        inside = match.span("words") if named.pop("words", None) is not None else None
        value = named.pop("value", "")
        return Found(match.end(), inside, named, value, reads=reads, apart=apart)

    return read
