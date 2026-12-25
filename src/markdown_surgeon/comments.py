"""Comments, in the notation that Pandoc exchanges with Word.

A comment is two marks around the words it is about: ``[Its text.]{.comment-start id="1"
author="Ada" date="2030-01-02T10:00:00Z"}these words[]{.comment-end id="1"}``.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from . import attributes
from .errors import MarkdownError
from .escape import escape
from .passages import Passage
from .reading import Edit, Reading, first_difference
from .tree import OBJECT, Node
from .words import compile_pattern


@dataclass(frozen=True)
class Comment:
    """A remark about some of the words."""

    id: str
    line: int
    author: str
    date: str
    text: str
    about: str
    """The words that it is about. Several paragraphs are divided by line ends."""


def listed(reading: Reading) -> list[Comment]:
    """Return every comment in reading order."""
    about: dict[str, list[str]] = {}
    starts: list[Node] = []
    open_: dict[str, int] = {}
    for passage in reading.passages:
        open_ = dict.fromkeys(open_, 0)
        for place, node in passage.hidden:
            key = _id(node)
            if "comment-start" in node.classes and key not in about:
                starts.append(node)
                about[key], open_[key] = [], place
            elif "comment-end" in node.classes and key in open_:
                about[key].append(passage.words[open_.pop(key) : place])
        for key, place in open_.items():
            about[key].append(passage.words[place:])
    return [_comment(reading, node, about[_id(node)]) for node in starts]


def _id(node: Node) -> str:
    # Pandoc writes "id" by hand and "comment-id" when it reads a Word file, and takes both.
    return node.attributes.get("id") or node.attributes.get("comment-id", "")


def _comment(reading: Reading, node: Node, about: list[str]) -> Comment:
    named = node.attributes
    text = " ".join("".join(part.plain for part in node.children).split())
    words = "\n".join(words.replace(OBJECT, "...") for words in about)
    line = reading.line(node.start)
    return Comment(_id(node), line, named.get("author", ""), named.get("date", ""), text, words)


def add(reading: Reading, text: str, at: str, author: str, date: str) -> tuple[Reading, str]:
    """Put a comment around the words ``at``, which must stand in one place only.

    Returns the new reading and the comment's id.
    """
    passage, first, last = _only_place(reading, at)
    start = passage.stretches(first, first + 1)[0][0]
    end = passage.stretches(last - 1, last)[-1][1]
    for _, _, node in passage.wraps_in(first, last):  # around emphasis and links, not inside
        start, end = min(start, node.start), max(end, node.end)
    for _, node in passage.hidden:  # and behind the attributes of a link
        end = node.end if node.type == "attributes" and node.start == end else end
    used = [int(each.id) for each in listed(reading) if each.id.isdecimal()]
    key = str(max(used, default=0) + 1)
    opening = {"class": "comment-start", "id": key, "author": author, "date": date}
    closing = {"class": "comment-end", "id": key}
    marks = [
        Edit(start, start, f"[{_written(text, passage)}]{attributes.write(opening)}"),
        Edit(end, end, f"[]{attributes.write(closing)}"),
    ]
    return _checked(reading, marks), key


def edit(reading: Reading, key: str, text: str) -> Reading:
    """Give a comment another text."""
    for passage in reading.passages:
        for _, node in passage.hidden:
            if "comment-start" in node.classes and _id(node) == key and node.inside:
                return _checked(reading, [Edit(*node.inside, _written(text, passage))])
    raise _unknown(reading, key)


def remove(reading: Reading, keys: Iterable[str]) -> Reading:
    """Take comments out. The words they are about stay."""
    keys = set(keys)
    marks = [
        (_id(node), Edit(node.start, node.end, ""))
        for passage in reading.passages
        for _, node in passage.hidden
        if {"comment-start", "comment-end"}.intersection(node.classes)
    ]
    for key in sorted(keys.difference(key for key, _ in marks)):
        raise _unknown(reading, key)
    return _checked(reading, [mark for key, mark in marks if key in keys])


def _checked(reading: Reading, edits: list[Edit]) -> Reading:
    """Make the edits, which may not change what a reader sees."""
    after = reading.edited(edits)
    failed = first_difference(reading, after, {})
    if failed:
        line = reading.line(failed.node.start)
        raise MarkdownError(f"line {line}: this comment is part of the Markdown around it")
    return after


def _written(text: str, passage: Passage) -> str:
    return escape(" ".join(text.split()), in_table=passage.node.type == "tableCell")


def _only_place(reading: Reading, at: str) -> tuple[Passage, int, int]:
    places = [
        (passage, *match.span())
        for passage in reading.passages
        for match in compile_pattern(at, fixed=True).finditer(passage.words)
        if match[0]
    ]
    if len(places) == 1:
        return places[0]
    if not places:
        raise MarkdownError(f"{at!r} is not in the text")
    lines = ", ".join(str(reading.line(passage.place(first + 1))) for passage, first, _ in places)
    raise MarkdownError(f"{at!r} stands in {len(places)} places (lines {lines}): give more words")


def _unknown(reading: Reading, key: str) -> MarkdownError:
    known = ", ".join(each.id for each in listed(reading)) or "none"
    return MarkdownError(f"there is no comment {key!r}; the comments are: {known}")
