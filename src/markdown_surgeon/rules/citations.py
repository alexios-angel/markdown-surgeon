"""The rule ``citations``: author-year citations and the list of references agree."""

from __future__ import annotations

import calendar
import re
from collections.abc import Iterator
from dataclasses import dataclass
from functools import cache
from typing import Any, NamedTuple

from lark import Lark, Token, Tree, UnexpectedInput

from ..markdown import Markdown
from ..rule import Finding, Rule

_GRAMMAR = r"""
    start: _cited (";" _cited)*
    _cited: SEE? work (AS_CITED_IN work)?
    work: name (_and name)* ET_AL? "," YEAR (NEXT_YEAR | WHERE)*
    name: WORD+ ("[" short "]")?
    short: WORD+
    _and: "," | AND

    SEE.3: /(?:see also|see|compare)\b|e\.g\.,?|cf\./
    AS_CITED_IN.3: /,\s*as cited in\b/
    AND.3: /,?\s*(?:&|and\b)/
    ET_AL.3: /,?\s*et al\b\.?/
    YEAR.2: /(?:\d{4}[a-z]?|n\.d\.|in press)(?!\w)/
    NEXT_YEAR.2: /,\s*(?:\d{4}[a-z]?|n\.d\.|in press)(?!\w)/
    WHERE.-1: /[,:][^,;]*/
    WORD: /[^\W\d_][\w.'\u2019-]*/
    %ignore /\s+/
"""
_SMALL_WORD = re.compile(
    r"a[ln]?|bin|d[aeiou]|del(la)?|de[nr]|el|for|ibn|l[ae]|of|on|te[nr]|the|v[ao]n"
)
_BRACKETS = re.compile(r"\(([^()]*)\)")
_ENTRY = re.compile(r"(?P<authors>[^(]*\w[^(]*)\((?P<year>\d{4}[a-z]?|n\.d\.|in press)\b")
_BARE_YEAR = re.compile(r"\s*(\d{4}[a-z]?|n\.d\.|in press)(?!\w)")


@cache
def _parser() -> Lark:
    return Lark(_GRAMMAR, parser="lalr")


class _Citation(NamedTuple):
    names: str
    year: str
    in_sentence: bool
    """``Marsh (2024)``, where only capital letters tell the names from the sentence."""
    line: int = 0

    def is_of(self, authors: str) -> bool:
        first = re.escape(re.split(r",|\.\s|\s&|\sand\s", authors, maxsplit=1)[0].strip(" ."))
        if self.in_sentence:
            return bool(re.search(rf"\b{first}\b", self.names, re.IGNORECASE))
        return bool(re.match(rf"{re.escape(self.names)}(?!\w)", authors, re.IGNORECASE))


@dataclass(frozen=True)
class Citations(Rule):
    """Compare ``(Marsh, 2024)`` and ``Marsh (2024)`` with the entries, by first author and year."""

    heading: str = "References"

    def check(self, doc: Markdown) -> Iterator[Finding]:
        """Find citations without an entry, and entries that nothing cites."""
        lists = [s for s in doc.sections if s.title.casefold() == self.heading.casefold()]
        listed = {line for s in lists for line in range(s.line, s.line + s.text.count("\n") + 1)}
        entries: list[tuple[int, str, str]] = []
        citations: list[_Citation] = []
        short: dict[str, str] = {}
        for passage in doc.passages:
            line = doc.line(passage.node.start)
            if line not in listed:
                for at, each in _citations(passage.words, short):
                    place = passage.stretches(at, at + 1)[0][0]
                    citations.append(each._replace(line=doc.line(place)))
            elif entry := _ENTRY.match(passage.words):
                entries.append((line, entry["authors"].strip(), entry["year"]))
        if citations and not lists:
            yield Finding(citations[0].line, f"there is no section {self.heading!r} to look in")
            return
        citations = [each._replace(names=short.get(each.names, each.names)) for each in citations]
        for each in citations:
            if not any(each.year == year and each.is_of(authors) for _, authors, year in entries):
                message = f"{each.names} ({each.year}) has no entry under {self.heading}"
                yield Finding(each.line, message, "warning" if each.in_sentence else "error")
        for line, authors, year in entries:
            if not any(each.year == year and each.is_of(authors) for each in citations):
                yield Finding(line, f"{authors} ({year}) is cited nowhere")


def _citations(words: str, short: dict[str, str]) -> Iterator[tuple[int, _Citation]]:
    """Yield the citations in a passage with their places in it.

    ``short`` learns ``World Harbour Board [WHB]``.
    """
    for brackets in _BRACKETS.finditer(words):
        if year := _BARE_YEAR.match(brackets[1]):
            names = _names_before(words[: brackets.start()])
            if names:
                yield brackets.start(), _Citation(names, year[1], in_sentence=True)
            continue
        try:
            works = _parser().parse(brackets[1]).children
        except UnexpectedInput:  # any other words in brackets
            continue
        for work in works:
            if isinstance(work, Tree):
                yield from ((brackets.start(), each) for each in _works(work, short))


def _works(work: Tree[Any], short: dict[str, str]) -> Iterator[_Citation]:
    name = work.children[0]
    words = [str(each) for each in name.children if isinstance(each, Token)]
    if not all(_is_name(word) for word in words) or words[0] in calendar.month_name:
        return
    for each in name.find_data("short"):
        short[" ".join(map(str, each.children))] = " ".join(words)
    for each in work.children:
        if isinstance(each, Token) and each.type in ("YEAR", "NEXT_YEAR"):
            yield _Citation(" ".join(words), each.lstrip(", "), in_sentence=False)


def _is_name(word: str) -> bool:
    return word[0].isupper() or bool(_SMALL_WORD.fullmatch(word))


def _names_before(words: str) -> str:
    """Return the words with a capital at the end of some words, and what stands between them."""
    names: list[str] = []
    for word in reversed(words.split()):
        if not (_is_name(word) or word in ("and", "&", "et", "al.", "colleagues")):
            break
        names.insert(0, re.sub(r"['\u2019]s?$", "", word))
    return " ".join(names) if any(name[0].isupper() for name in names) else ""
