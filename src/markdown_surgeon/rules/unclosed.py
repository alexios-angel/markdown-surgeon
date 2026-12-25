"""The rule ``unclosed``: a code block and a ``:::`` block each have their last line."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass

from ..markdown import Markdown
from ..rule import Finding, Rule


@dataclass(frozen=True)
class Unclosed(Rule):
    """An open block swallows the rest of the page, which nobody sees in the source."""

    def check(self, doc: Markdown) -> Iterator[Finding]:
        """Find blocks that are left open."""
        for node in doc.root.walk("code", "div"):
            line = doc.line(node.start)
            if node.type == "div":
                if node.inside and node.inside[1] >= node.end:
                    yield Finding(line, "this ::: block, or one inside it, is never closed")
                continue
            first, *rest = doc.text[node.start : node.end].splitlines()
            mark = first[:1]
            fence = first[: len(first) - len(first.lstrip(mark))]
            last = rest[-1].strip(" \t>") if rest else ""
            if mark in ("`", "~") and not (last.startswith(fence) and not last.strip(mark)):
                yield Finding(line, "this code block is never closed")
