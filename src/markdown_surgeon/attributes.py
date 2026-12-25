"""Pandoc's attributes, ``{#id .class key="value"}``: read them and write them."""

from __future__ import annotations

import html
import re
from functools import cache

from lark import Lark, TextSlice, Token, Transformer, UnexpectedInput

# This reads what Pandoc reads. One item that is none, as in ``{plain .c}``, makes the whole thing
# plain text. The items need no blank between them.
_GRAMMAR = r"""
start: "{" (id | name | unnumbered | pair)* CLOSE
id: ID
name: CLASS
unnumbered: "-"
pair: KEY (QUOTED | BARE) | EMPTY

CLOSE: "}"
ID: /#[\w:.-]+/
CLASS: /\.[^\W\d_][\w:.-]*/
KEY: /[^\W\d_][\w:.-]*=/
EMPTY.2: /[^\W\d_][\w:.-]*=(?=[\s}])/
QUOTED.2: /"(?!\s)(\\.|[^"\\])+"|'(?!\s)(\\.|[^'\\])+'|""|''/s
BARE.1: /(\\[^\w\s]|[^\s}])+/
%ignore /\s+/
"""


def _unescape(words: str) -> str:
    return re.sub(r"\\([^\w\s])", r"\1", words)


def _unquote(words: str) -> str:
    """Undo the escapes, the entities and the line breaks between two quotation marks."""
    parts = re.split(r"(\\[^\w\s])", words[1:-1])
    parts[1::2] = [part[1:] for part in parts[1::2]]
    parts[::2] = [html.unescape(part.replace("\n", " ")) for part in parts[::2]]
    return "".join(parts)


class _Items(Transformer[Token, dict[str, str]]):
    """Gathers the items: the last identifier counts, the first of each key, and every class."""

    def start(self, items: list[tuple[str, str]]) -> dict[str, str]:
        found: dict[str, str] = {}
        for key, value in items[:-1]:  # the last one is the closing brace
            if key == "class" and key in found:
                found[key] += f" {value}"
            elif key == "id" or key not in found:
                found[key] = value
        return found

    def id(self, items: list[Token]) -> tuple[str, str]:
        return "id", items[0][1:]

    def name(self, items: list[Token]) -> tuple[str, str]:
        return "class", items[0][1:]

    def unnumbered(self, _: list[Token]) -> tuple[str, str]:
        return "class", "unnumbered"

    def pair(self, items: list[Token]) -> tuple[str, str]:
        key, value = items[0][:-1], items[1] if len(items) > 1 else Token("BARE", "")
        return key, _unquote(value) if value.type == "QUOTED" else _unescape(value)


@cache
def _parser() -> Lark:
    return Lark(_GRAMMAR, parser="lalr", transformer=_Items())


def read(text: str, start: int) -> tuple[dict[str, str], int] | None:
    """Return the attributes that begin at ``text[start]`` and where they end, or None."""
    if not text.startswith("{", start):
        return None
    parsing = _parser().parse_interactive(TextSlice(text, start, len(text)))
    try:
        for token in parsing.iter_parse():
            if token.type == "CLOSE":
                parsing.feed_token(token)
                return parsing.feed_eof(token), token.end_pos or 0
    except UnexpectedInput:
        pass
    return None


def write(attributes: dict[str, str]) -> str:
    """Return the attributes in their order, such as ``{#limits .note author="Ada"}``."""
    items: list[str] = []
    for key, value in attributes.items():
        if key == "class":
            items += [f".{name}" for name in value.split()]
        elif key == "id" and value[:1].isalpha():
            items.append(f"#{value}")
        else:
            words = re.sub(r'(["\\|]|&(?=#?\w+;))', r"\\\1", " ".join(value.split()))
            items.append(f'{key}="{words}"')
    return "{" + " ".join(items) + "}"
