"""Where the links and pictures of a document lead, and what a link can lead to in it."""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Iterator
from html.parser import HTMLParser
from pathlib import Path
from typing import NamedTuple
from urllib.parse import unquote, urlsplit

from .markdown import Markdown
from .tree import Node


class Target(NamedTuple):
    """The address of a link or of a picture."""

    line: int
    url: str
    picture: bool

    @property
    def anchor(self) -> str:
        """The place in the page that it leads to, without the ``#``."""
        return unquote(urlsplit(self.url).fragment)

    def file(self, doc: Markdown) -> Path | None:
        """Return the file it leads to; None for a web address, or for a place in this page."""
        parts = urlsplit(self.url)
        if parts.scheme or parts.netloc or not parts.path or parts.path.startswith("/"):
            return None
        return doc.path.parent / unquote(parts.path) if doc.path else None


def targets(doc: Markdown) -> Iterator[Target]:
    """Yield every link and picture in reading order, those written in HTML included."""
    for node in doc.root.walk("link", "image", "html"):
        line = doc.line(node.start)
        if node.type != "html":
            yield Target(line, node.attributes.get("url", ""), node.type == "image")
            continue
        for tag, named in _tags(node):
            url = named.get("src") if tag == "img" else named.get("href") if tag == "a" else None
            if url:
                yield Target(line, url, tag == "img")


def anchors(doc: Markdown) -> set[str]:
    """Return every name that ``#name`` can lead to.

    A heading without an id of its own counts with those that Pandoc and GitHub would give it.
    """
    found: set[str] = set()
    seen: Counter[str] = Counter()
    for node in doc.root.walk():
        if node.type == "html":
            found.update(
                named[key] for _, named in _tags(node) for key in {"id", "name"} & named.keys()
            )
        elif "id" in node.attributes:
            found.add(node.attributes["id"])
        elif node.type == "heading" and not any("id" in each.attributes for each in node.children):
            for name in {_pandoc_id(node.plain), _github_id(node.plain)}:
                found.add(f"{name}-{seen[name]}" if seen[name] else name)
                seen[name] += 1
    return found


def _pandoc_id(title: str) -> str:
    kept = "-".join(re.sub(r"[^\w\s.-]", "", title).lower().split())
    return re.sub(r"^[\W\d_]+", "", kept) or "section"


def _github_id(title: str) -> str:
    return re.sub(r"[^\w\s-]", "", title.strip()).lower().replace(" ", "-")


class _Tags(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.found: list[tuple[str, dict[str, str]]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.found.append((tag, {name: value for name, value in attrs if value}))


def _tags(node: Node) -> list[tuple[str, dict[str, str]]]:
    parser = _Tags()
    parser.feed(node.value)
    return parser.found
