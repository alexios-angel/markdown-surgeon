"""The rule ``links``: a link inside the project leads to something that is there."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from functools import cache
from pathlib import Path

from ..errors import MarkdownError
from ..markdown import Markdown
from ..rule import Finding, Rule
from ..targets import anchors, targets


@dataclass(frozen=True)
class Links(Rule):
    """Look for each linked file and picture, and for each ``#name`` in this page and in others.

    Addresses with a scheme such as ``https:`` and those that start with ``/`` are not looked at.
    """

    def check(self, doc: Markdown) -> Iterator[Finding]:
        """Find links and pictures that lead nowhere."""

        @cache
        def names(path: Path | None) -> set[str] | None:
            return anchors(doc) if path is None else _anchors(path, doc)

        for target in targets(doc):
            path = target.file(doc)
            if path and not path.exists():
                what = "picture" if target.picture else "file"
                yield Finding(target.line, f"the {what} {target.url!r} is not there")
            elif target.anchor and (path or target.url.startswith("#")):
                known = names(path)
                if known is not None and target.anchor not in known:
                    where = path.name if path else "this page"
                    yield Finding(target.line, f"{where} has no heading or anchor #{target.anchor}")


def _anchors(path: Path, doc: Markdown) -> set[str] | None:
    """Return what ``#name`` can lead to in another page, or None when that cannot be told."""
    if path.suffix.lower() not in (".md", ".markdown"):
        return None
    try:
        return anchors(Markdown.read(path, syntax=doc.syntax))
    except (OSError, MarkdownError):
        return None
