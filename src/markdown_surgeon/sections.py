"""Sections: a heading and all below it, down to the next heading that is not deeper."""

from __future__ import annotations

import re
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from difflib import get_close_matches
from functools import lru_cache
from itertools import zip_longest

from .errors import MarkdownError
from .reading import Edit, Reading
from .tree import Node

_HOLDS_SECTIONS = {"root", "div"}


@dataclass(frozen=True)
class Place:
    """Where a section stands. ``start`` and the fields after it are offsets in the source."""

    title: str
    depth: int
    line: int
    path: tuple[str, ...]
    """The titles of the headings above it, and its own."""
    start: int
    body: int
    """The line below its heading."""
    own_end: int
    """Where its first subsection begins, or its end if it has none."""
    end: int


@lru_cache(maxsize=4)
def outline(reading: Reading) -> tuple[Place, ...]:
    """Return every section in reading order. A heading in a quote or a list item makes none."""
    return tuple(_places(reading, reading.root, []))


def _places(reading: Reading, holder: Node, above: list[tuple[int, str]]) -> Iterator[Place]:
    bottom = holder.inside[1] if holder.type == "div" and holder.inside else len(reading.text)
    headings = [node for node in holder.children if node.type == "heading"]
    starts = [*(reading.line_start(node.start) for node in headings), bottom]
    depths = [*(int(node.attributes["depth"]) for node in headings), 0]  # nothing is deeper
    at = 0
    for node in holder.children:
        if node.type in _HOLDS_SECTIONS:
            yield from _places(reading, node, above)
        elif node.type == "heading":
            depth, title = depths[at], " ".join(node.plain.split())
            above = [*(each for each in above if each[0] < depth), (depth, title)]
            path = tuple(name for _, name in above)
            end = next(starts[i] for i in range(at + 1, len(starts)) if depths[i] <= depth)
            body, own_end = reading.next_line(node.end), starts[at + 1]
            yield Place(
                title, depth, reading.line(node.start), path, starts[at], body, own_end, end
            )
            at += 1


# Finding one --------------------------------------------------------------------------------------


def find(reading: Reading, name: str) -> Place:
    """Return the section with this title, with these titles (``Results > Limits``) or this line.

    Capital letters only count when there is a choice.
    """
    places = outline(reading)
    for same in (str, str.casefold):
        found = [place for place in places if _is_named(place, name, same)]
        if len(found) == 1:
            return found[0]
        if found:
            these = ", ".join(f"{' > '.join(p.path)} (line {p.line})" for p in found)
            raise MarkdownError(
                f"{name!r} names {len(found)} sections: {these}; give more headings or the line"
            )
    if name.isdecimal():
        inside = [p for p in places if p.line <= int(name) <= reading.line(max(p.start, p.end - 1))]
        if inside:
            return inside[-1]
        raise MarkdownError(f"line {name} is in no section")
    near = get_close_matches(name, [place.title for place in places], n=1)
    hint = f": is it {near[0]!r}?" if near else ""
    raise MarkdownError(f"there is no section {name!r}{hint}")


def _is_named(place: Place, name: str, same: Callable[[str], str]) -> bool:
    titles = [same(" ".join(part.split())) for part in name.split(" > ")]
    own = [same(title) for title in place.path]
    return own[-len(titles) :] == titles or own[-1] == same(" ".join(name.split()))


# Changing one -------------------------------------------------------------------------------------


def replace(reading: Reading, place: Place, new: str) -> Reading:
    """Put new text in place of the whole section, its heading included."""
    return _put(reading, place.start, _end(reading, place.start, place.end), new)


def replace_body(reading: Reading, place: Place, new: str) -> Reading:
    """Put new text in place of all below the heading."""
    end = _end(reading, place.start, place.end)
    below = reading.text[place.body : end]
    start = place.body + len(below) - len(below.lstrip("\r\n"))
    return _put(reading, min(start, end), end, new)


def insert_before(reading: Reading, place: Place, new: str) -> Reading:
    """Put new text in front of the heading."""
    return _put(reading, place.start, place.start, new)


def insert_after(reading: Reading, place: Place, new: str) -> Reading:
    """Put new text behind the section and all its subsections."""
    end = _end(reading, place.start, place.end)
    return _put(reading, end, end, new)


def append(reading: Reading, place: Place, new: str) -> Reading:
    """Put new text at the end of the section's own text, before its first subsection."""
    end = _end(reading, place.start, place.own_end)
    return _put(reading, end, end, new)


def delete(reading: Reading, place: Place) -> Reading:
    """Take the section out, its heading and its subsections included."""
    return _checked(reading, [_without(reading, place)])


def move(reading: Reading, place: Place, other: Place, *, before: bool) -> Reading:
    """Take the section out and put it in front of another one, or behind it."""
    if place.start <= other.start < place.end:
        raise MarkdownError(f"{place.title!r} cannot move into itself")
    at = other.start if before else _end(reading, other.start, other.end)
    if at <= place.end and not reading.text[at : place.start].strip():
        return reading  # it stands there already
    source = reading.text[place.start : _end(reading, place.start, place.end)]
    edits = [_without(reading, place), _edit(reading, at, at, source)]
    return _checked(reading, edits, moved=True)


def _end(reading: Reading, start: int, end: int) -> int:
    """Return where the last line with words between two offsets ends, without its line end."""
    words = reading.text[start:end].rstrip()
    blanks = reading.text[start + len(words) : end]
    return start + len(words) + len(blanks) - len(blanks.lstrip(" \t"))


def _without(reading: Reading, place: Place) -> Edit:
    if reading.text[place.end :].strip():
        return Edit(place.start, place.end, "")
    before = _end(reading, 0, place.start)  # the last one: the end of the file stays as it is
    return Edit(before, _end(reading, place.start, place.end) if before else place.end, "")


def _put(reading: Reading, start: int, end: int, new: str) -> Reading:
    return _checked(reading, [_edit(reading, start, end, new)])


def _checked(reading: Reading, edits: list[Edit], *, moved: bool = False) -> Reading:
    """Make the edits, which may change nothing in the rest of the page, nor in what is moved.

    The address of ``[words][name]`` and the text of a note can stand in any section.
    """
    edits = sorted(edits)
    after = reading.edited(edits)
    shift, new_places = 0, []
    for start, end, new in edits:
        new_places.append((start + shift, start + shift + len(new)))
        shift += len(new) - (end - start)
    old = _meanings(reading, [(start, end) for start, end, _ in edits], moved)
    new = _meanings(after, new_places, moved)
    for (node, was), (_, now) in zip_longest(old, new, fillvalue=(None, None)):
        if was != now:
            line = reading.line(node.start if node else len(reading.text))
            raise MarkdownError(
                f"line {line} would then read differently: "
                "a [name], a note or a line there would get another meaning"
            )
    return after


def _meanings(
    reading: Reading, places: list[tuple[int, int]], moved: bool
) -> Iterator[tuple[Node, tuple[object, ...]]]:
    """Yield what a node is and holds, for each one that is not wholly in one of the places.

    Those in the places come last, when they are ``moved``. A reference to a note holds how many
    notes have its name, and all their words in order when they are moved.
    """
    notes: dict[str, list[str]] = {}
    for note in reading.root.walk("footnoteDefinition"):
        words = "\n".join(child.plain for child in note.children)
        notes.setdefault(note.attributes["identifier"], []).append(words)
    inside = []
    for node in reading.root.walk():
        about: list[str] | int = 0
        if node.type == "footnoteReference":
            same = notes.get(node.attributes["identifier"], [])
            about = same if moved else len(same)
        # the last block of a file can lack its line end, and gets one when it moves
        each = node, (node.type, node.value.rstrip(), node.attributes, about)
        if any(start <= node.start and node.end <= end for start, end in places):
            inside.append(each)
        else:
            yield each
    if moved:
        yield from inside


def _edit(reading: Reading, start: int, end: int, new: str) -> Edit:
    """Put blocks in place of ``text[start:end]``, with a blank line between them and the rest."""
    new = re.sub(
        r"\r\n?|\n", reading.newline, re.sub(r"\A(?:[ \t]*(?:\r\n?|\n))+", "", new.rstrip())
    )
    if not new:
        raise MarkdownError("the new text is empty")
    *_, last = Reading(f"{new}\n\nx", reading.forms).root.children
    if last.type != "paragraph" or last.end - last.start != 1:
        raise MarkdownError("the new text leaves a block open, which would swallow what follows it")
    before, after = reading.text[:start], reading.text[end:]
    above = before[len(before.rstrip()) :]
    below = after[: len(after) - len(after.lstrip())]
    next_line = reading.line_start(end + len(below))
    bottoms = (node.inside[1] for node in reading.root.walk("div") if node.inside)
    need = 1 if next_line in bottoms else 2  # the last line of a div needs no blank line above
    if before.strip():
        new = reading.newline * (2 - _line_ends(above)) + new
    if after.strip():
        new += reading.newline * (need - _line_ends(below))
    return Edit(start, end, new)


def _line_ends(blanks: str) -> int:
    return len(re.findall(r"\r\n?|\n", blanks))
