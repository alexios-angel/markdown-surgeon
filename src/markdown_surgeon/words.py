"""Find the words a reader sees, whatever markup stands between them, and say how to change them."""

from __future__ import annotations

import re
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from difflib import SequenceMatcher
from itertools import accumulate

from .errors import SettingsError
from .passages import Passage
from .reading import Reading
from .rewrite import Rewording


@dataclass(frozen=True)
class Hit:
    """Words that a search found."""

    words: str
    line: int
    start: int
    """Where they begin in the source, and ``end`` where they end."""
    end: int
    passage: str
    """All the words of the paragraph, heading, table cell, caption or note around them."""
    at: int
    """Where they begin in the passage."""


def compile_pattern(pattern: str, *, fixed: bool = False) -> re.Pattern[str]:
    """Return a pattern for the words of a passage. ``fixed``: these are the words themselves."""
    if fixed:
        return re.compile(re.escape(re.sub(r"\s+", " ", pattern)))
    try:
        return re.compile(pattern)
    except re.error as error:
        raise SettingsError(f"{pattern!r} is no regular expression: {error}") from error


def search(reading: Reading, pattern: re.Pattern[str]) -> Iterator[Hit]:
    """Yield every match in reading order."""
    for passage in reading.passages:
        for match in pattern.finditer(passage.words):
            if match[0]:
                stretches = passage.stretches(*match.span())
                start, end = stretches[0][0], stretches[-1][1]
                line = reading.line(start)
                yield Hit(match[0], line, start, end, passage.words, match.start())


def reword(
    reading: Reading, pattern: re.Pattern[str], new: Callable[[re.Match[str]], str]
) -> tuple[list[Rewording], int]:
    """Return the changes that give every match its new words, and how many matches change."""
    changes: list[Rewording] = []
    count = 0
    for passage in reading.passages:
        for match in pattern.finditer(passage.words):
            if not match[0]:
                raise SettingsError(
                    f"{pattern.pattern!r} also matches a place without words, "
                    "where it would put something in: write it so that it needs a character"
                )
            wanted = re.sub(r"\s+", " ", new(match))
            if wanted != match[0]:
                count += 1
                changes += _differences(passage, match.start(), match[0], wanted)
    return changes, count


_TOKEN = re.compile(r"\w+|\s+|[^\w\s]")


def _differences(passage: Passage, at: int, old: str, new: str) -> list[Rewording]:
    """Compare word by word, so that a word that stays keeps its markup.

    Two changes with only a blank between them become one, unless a line ends there.
    """
    before, after = _TOKEN.findall(old), _TOKEN.findall(new)
    places = list(accumulate(map(len, before), initial=at))
    changes: list[Rewording] = []
    compared = SequenceMatcher(None, before, after, autojunk=False)
    for kind, i, j, k, m in compared.get_opcodes():
        if kind == "equal":
            continue
        change = Rewording(passage, places[i], places[j], "".join(after[k:m]))
        if changes:
            first, gap = changes[-1].first, passage.words[changes[-1].last : change.first]
            if gap == " " and passage.is_exact(first, change.last):
                new_words = changes.pop().new + gap + change.new
                change = change._replace(first=first, new=new_words)
        changes.append(change)
    return changes
