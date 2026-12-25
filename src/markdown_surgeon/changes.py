"""Tracked changes, in the notation that Pandoc exchanges with Word.

``[old]{.deletion author="Ada" date="2030-01-02T10:00:00Z"}[new]{.insertion author="Ada"
date="2030-01-02T10:00:00Z"}``. What was inserted counts as text, what was deleted does not.
"""

from __future__ import annotations

import re
from collections.abc import Collection, Iterable, Iterator
from dataclasses import dataclass
from itertools import groupby

from . import attributes
from .errors import MarkdownError
from .passages import HOLDS_WORDS, Passage, passages
from .reading import Edit, Reading
from .tree import Node

_KINDS = {"insertion", "deletion", "paragraph-insertion", "paragraph-deletion"}
PARAGRAPH_END = "\N{PILCROW SIGN}"


@dataclass(frozen=True)
class Change:
    """Words that somebody took out, put in or exchanged. ``¶`` is the end of a paragraph."""

    number: int
    """Its place among the changes, from 1."""
    line: int
    author: str
    date: str
    old: str
    new: str


def marks(author: str, date: str) -> tuple[str, str]:
    """Return the attributes of a deletion and of an insertion."""
    who = {"author": author, "date": date}
    return attributes.write({"class": "deletion", **who}), attributes.write(
        {"class": "insertion", **who}
    )


def listed(reading: Reading) -> list[Change]:
    """Return every change in reading order."""
    found = []
    for number, nodes in enumerate(_groups(reading), 1):
        words = {"deletion": "", "insertion": ""}
        for node in nodes:
            words[_kind(node).removeprefix("paragraph-")] += _words(node)
        named = nodes[0].attributes
        author, date = named.get("author", ""), named.get("date", "")
        old, new = words["deletion"], words["insertion"]
        found.append(Change(number, reading.line(nodes[0].start), author, date, old, new))
    return found


def _kind(node: Node) -> str:
    return next((name for name in node.classes if name in _KINDS), "")


def _words(node: Node) -> str:
    if _kind(node).startswith("paragraph-"):
        return PARAGRAPH_END
    return re.sub(r"\s+", " ", "".join(child.plain for child in node.children))


def _groups(reading: Reading) -> list[list[Node]]:
    """Return the marks of each change.

    Marks by the same person at the same time are one change when nothing that a reader sees
    stands between them, as in ``**[bo]{.deletion}[ferries]{.insertion}**[ats]{.deletion}``.
    """
    groups: list[list[Node]] = []
    is_next = False
    hidden_to = 0
    for node in reading.root.walk():
        if kind := _kind(node):
            if is_next and kind in ("insertion", "deletion") and _who(node) == _who(groups[-1][-1]):
                groups[-1].append(node)
            else:
                groups.append([node])
            is_next = kind in ("insertion", "deletion")
        elif node.start < hidden_to or (groups and node.start < groups[-1][-1].end):
            continue  # part of a comment or of the last mark
        elif node.reads == "":
            hidden_to = node.end
        elif node.reads or not node.children or node.type in HOLDS_WORDS:
            is_next = False
    return groups


def _who(mark: Node) -> dict[str, str]:
    return {**mark.attributes, "class": ""}


# Accept and reject --------------------------------------------------------------------------------


def resolve(reading: Reading, numbers: Collection[int] | None, *, accept: bool) -> Reading:
    """Accept or reject changes: all of them, or those with the given numbers.

    Emphasis, a paragraph or a list item that keeps no words goes with them.
    """
    groups = _groups(reading)
    for number in sorted(set(numbers or ()).difference(range(1, len(groups) + 1))):
        raise MarkdownError(f"there is no change {number}: there are {len(groups)}")
    stays = {
        node: _kind(node).endswith("insertion") == accept
        for number, nodes in enumerate(groups, 1)
        if numbers is None or number in numbers
        for node in nodes
    }
    after = reading.edited(_edits(reading, reading.root, stays))
    shown = {node: None if stay else "" for node, stay in stays.items()}
    wanted = passages(reading.root, reading.text, shown)
    failed = _first_wrong(wanted, " ".join(passage.words for passage in after.passages).split())
    if failed:
        line = reading.line(failed.node.start)
        verb = "accepting" if accept else "rejecting"
        raise MarkdownError(f"line {line}: {verb} this would change how the Markdown there reads")
    return after


def _first_wrong(wanted: Iterable[Passage], found: list[str]) -> Passage | None:
    """Return the first passage whose words are not the next ones found. Paragraphs may join."""
    done, passage = 0, None
    for passage in wanted:
        words = passage.words.split()
        if found[done : done + len(words)] != words:
            return passage
        done += len(words)
    return passage if done < len(found) else None


def _edits(
    reading: Reading, parent: Node, stays: dict[Node, bool], *, in_words: bool = False
) -> Iterator[Edit]:
    """Yield the edits below a node that is not empty itself afterwards."""
    children = parent.children
    in_words = in_words or parent.type in HOLDS_WORDS
    for emptied, group in groupby(
        range(len(children)), key=lambda index: _is_left(children[index], stays) is False
    ):
        indices = list(group)
        if emptied and in_words:
            yield from (Edit(children[index].start, children[index].end, "") for index in indices)
        elif emptied:
            yield _cut(reading, children, indices[0], indices[-1])
        else:
            for index in indices:
                child = children[index]
                if child in stays and child.inside:
                    yield Edit(child.start, child.inside[0], "")
                    yield Edit(child.inside[1], child.end, "")
                yield from _edits(reading, child, stays, in_words=in_words)
                yield from _joined(children[index : index + 2], stays)


def _is_left(node: Node, stays: dict[Node, bool]) -> bool | None:
    """Tell whether something of a node is left; None when it does not count, such as a blank."""
    if not stays.get(node, True):
        return False
    if node.type in ("text", "attributes"):
        return True if node.value.strip() else None
    left = {_is_left(child, stays) for child in node.children}
    if node.type.startswith("table") or True in left:
        return True
    if False in left:
        return False
    return None if node in stays else True


def _cut(reading: Reading, siblings: list[Node], first: int, last: int) -> Edit:
    """Take out neighbouring blocks with the blank lines behind them, or at the end before them."""
    start, end = siblings[first].start, siblings[last].end
    if last + 1 < len(siblings):
        end = siblings[last + 1].start
        line = reading.line_start(start)
        if not reading.text[line:start].strip(" \t>"):  # and not right behind a list mark
            start, end = line, reading.line_start(end)
    elif first:
        start = siblings[first - 1].end
    return Edit(start, end, "")


def _joined(pair: list[Node], stays: dict[Node, bool]) -> Iterator[Edit]:
    """Join two paragraphs when the end of the first one goes."""
    if [node.type for node in pair] != ["paragraph", "paragraph"]:
        return
    ends = [node for node in pair[0].walk("span") if _kind(node).startswith("paragraph-")]
    if any(not stays.get(node, True) for node in ends) and _is_left(pair[1], stays):
        yield Edit(pair[0].end, pair[1].start, " ")
