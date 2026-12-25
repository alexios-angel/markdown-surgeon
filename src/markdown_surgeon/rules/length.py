"""The rule ``length``: a document has enough words, and not too many."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass

from ..markdown import Markdown
from ..rule import Finding, Rule


@dataclass(frozen=True)
class Length(Rule):
    """Count all words that a reader sees: headings, tables and notes too, code and math not."""

    min: int = 0
    max: int = 0
    """The most words. 0 sets no limit."""

    def check(self, doc: Markdown) -> Iterator[Finding]:
        """Find a document that is too short or too long."""
        words = [word for passage in doc.passages for word in passage.words.split()]
        count = sum(any(map(str.isalnum, word)) for word in words)
        if count < self.min:
            yield Finding(1, f"the word count is {count}: the least is {self.min}")
        if 0 < self.max < count:
            yield Finding(1, f"the word count is {count}: the most is {self.max}")
