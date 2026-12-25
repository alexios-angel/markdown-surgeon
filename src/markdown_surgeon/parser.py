"""Turn Markdown into a tree. No other module knows wenmode, the parser that does the work."""

from __future__ import annotations

import re
import warnings
from array import array
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, fields
from functools import cache, lru_cache
from typing import Any, ClassVar

from wenmode import nodes, rules
from wenmode.parser import Parser
from wenmode.presets import create_preset, github
from wenmode.state import BlockState

from .brackets import pairs
from .syntax import BlockForm, Form, Found, InlineForm
from .tree import OBJECT, Node

_READS = {
    "break": " ",
    "footnoteReference": "",
    "html": "",
    "image": OBJECT,
    "inlineCode": OBJECT,
}


def parse(text: str, forms: Sequence[Form] = ()) -> Node:
    """Return the root of the tree. Every offset in it counts in ``text`` as it was given."""
    clean, places = _clean(text)
    root = _convert(_engine(tuple(forms)).parse(clean), clean, places)
    root.start, root.end = 0, len(text)
    return root


# What the parser is given ------------------------------------------------------------------------

_LINE_ENDS = re.compile(r"\r\n?|[\v\f\x1c-\x1e\x85\u2028\u2029]")
_MARGIN = re.compile(r"(?:^|(?<=\r))[ \t]*(?:(?:>|[-+*]|\d{1,9}[.)])[ \t]*)*", re.MULTILINE)
_TROUBLE = re.compile(rf"{_LINE_ENDS.pattern}|{_MARGIN.pattern}", re.MULTILINE)


def _clean(text: str) -> tuple[str, Sequence[int]]:
    """Return the text as wenmode reads it right, and where each of its characters came from.

    Every line ends in a line feed, characters that Python takes for a line end and Markdown does
    not become blanks, and so do the tabs at the start of a line, around list marks and ``>`` too:
    wenmode takes each for one character when it says where the words of a list item stand.
    """
    if "\t" not in text and not _LINE_ENDS.search(text):
        return text, range(len(text) + 1)
    parts: list[str] = []
    places = array("Q")
    done = 0
    for match in _TROUBLE.finditer(text):
        found, start = match[0], match.start()
        if not ("\t" in found or _LINE_ENDS.match(found)):
            continue
        parts.append(text[done:start])
        places.extend(range(done, start))
        for place, new in _replacements(found, start):
            parts.append(new)
            places.extend([place] * len(new))
        done = match.end()
    parts.append(text[done:])
    places.extend(range(done, len(text) + 1))
    return "".join(parts), places


def _replacements(found: str, start: int) -> list[tuple[int, str]]:
    if found.startswith("\r"):
        return [(start, "\n")]
    if len(found) == 1 and found != "\t":
        return [(start, " ")]
    column, new = 0, []
    for index, character in enumerate(found):
        words = " " * (4 - column % 4) if character == "\t" else character
        column += len(words)
        new.append((start + index, words))
    return new


# The rules that wenmode gets ---------------------------------------------------------------------


@dataclass
class _FormNode(nodes.Parent):
    """What one of our forms found, on its way through wenmode."""

    name: str = ""
    found: Found = field(default_factory=lambda: Found(0))
    inner: nodes.Position | None = None
    type: str = "form"


def _ask(form: Form, read: Callable[..., Found | None], source: Any, start: int) -> Found | None:
    """Ask a form what stands there. One that fails is named in a warning and left out."""
    try:
        found = read(source, start)
        if found is not None and not start < found.end <= len(source):
            raise ValueError(f"it ends at {found.end}, outside {start + 1} to {len(source)}")
        if found and found.inside and not start <= found.inside[0] <= found.inside[1] <= found.end:
            raise ValueError(f"its inside {found.inside} is not inside of {start} to {found.end}")
    except Exception as error:
        warnings.warn(f"the syntax form {form.name!r} failed: {error!r}", stacklevel=2)
        return None
    return found


class _Inline(rules.InlineRule):
    order: ClassVar[int] = 10  # before links and footnotes

    def __init__(self, form: InlineForm, number: int) -> None:
        super().__init__(name=f"form_{number}", opener=form.opener)
        self.form = form

    def parse(
        self, parser: Parser, text: str, candidate: rules.InlineCandidate, state: BlockState
    ) -> tuple[nodes.Node | None, int]:
        found = _ask(self.form, self.form.read, text, candidate.start)
        if found is None:
            return None, candidate.start
        node = _FormNode(name=self.form.name, found=found)
        if found.inside:
            start, end = found.inside
            source = parser.inline_source(text, state, start, end)
            node.children = parser.parse_inlines(text[start:end], state, source=source)
            node.inner = source.position(0, end - start) if source else None
        return node, found.end


class _Blocks(rules.BlockRule):
    """Asks every block form, and then reads indented code.

    They share one rule because indented code is the one block that wenmode does not let end a
    paragraph, and Pandoc's forms do not end one either.
    """

    order: ClassVar[int] = 10

    def __init__(self, forms: Sequence[BlockForm]) -> None:
        self.code = rules.IndentedCode()
        self.forms = [(re.compile(rf" {{0,3}}(?:{form.opener})"), form) for form in forms]
        openers = [opener.pattern for opener, _ in self.forms]
        super().__init__(self.code.name, "|".join([*openers, self.code.pattern]))

    def parse(
        self, parser: Parser, state: BlockState, candidate: rules.BlockCandidate
    ) -> nodes.Node | None:
        for opener, form in self.forms:
            node = _block(form, parser, state, 0) if opener.match(candidate.line) else None
            if node:
                return node
        code = self.code.match_candidate(candidate.line)
        return self.code.parse(parser, state, code) if code else None


class _Under(rules.ContinueRule):
    """Asks the block forms that only their second line gives away."""

    name = "form_under"

    def __init__(self, forms: Sequence[BlockForm]) -> None:
        super().__init__()
        self.forms = [(re.compile(form.under), form) for form in forms if form.under]

    def match_candidate(self, line: str) -> rules.ContinueCandidate | None:
        known = any(under.match(line) for under, _ in self.forms)
        return rules.ContinueCandidate(line) if known else None

    def parse_paragraph_continuation(
        self,
        parser: Parser,
        state: BlockState,
        lines: list[str],
        candidate: rules.ContinueCandidate,
    ) -> nodes.Node | None:
        for under, form in self.forms:
            fits = len(lines) == 1 and under.match(candidate.line)
            node = _block(form, parser, state, 1) if fits else None
            if node:
                return node
        return None


def _block(form: BlockForm, parser: Parser, state: BlockState, above: int) -> _FormNode | None:
    """Ask a form about the line ``above`` the present one, and read what is inside it."""
    found = _ask(form, form.read, state.lines, state.index - above)
    if found is None:
        return None
    node = _FormNode(name=form.name, found=found)
    if found.inside:
        source = state.source.collect()
        lines = []
        for index in range(*found.inside):
            line = state.lines[index]
            cut = _margin(line, found.margin)
            lines.append(line[cut:])
            source.add(index, cut, line[cut:])
        node.children = parser.parse_blocks("".join(lines), parent_state=state, source=source.map())
        node.inner = state.source.position_between(*found.inside)
    state.advance(found.end - state.index)
    return node


def _margin(line: str, width: int) -> int:
    """Count the characters that make up a margin: blanks, or a tab in place of the last ones."""
    blanks = len(line) - len(line.lstrip(" "))
    return blanks + 1 if blanks < width and line.startswith("\t", blanks) else min(blanks, width)


class _Image(rules.Image):
    """Keeps the parts of the caption, which wenmode only keeps as plain text."""

    def parse(
        self, parser: Parser, text: str, candidate: rules.InlineCandidate, state: BlockState
    ) -> tuple[nodes.Node | None, int]:
        node, end = super().parse(parser, text, candidate, state)
        start = candidate.start + 2
        close = pairs(text).get(start - 1)
        if not isinstance(node, nodes.Image) or close is None:
            return node, end
        source = parser.inline_source(text, state, start, close)
        children = parser.parse_inlines(text[start:close], state, source=source)
        return _Picture(url=node.url, title=node.title, children=children), end


@dataclass
class _Picture(nodes.Parent):
    url: str = ""
    title: str | None = None
    type: str = "image"


@lru_cache(maxsize=8)
def _engine(forms: tuple[Form, ...]) -> Parser:
    blocks = [form for form in forms if isinstance(form, BlockForm)]
    inlines = [form for form in forms if isinstance(form, InlineForm)]
    changed = [
        rules.Strikethrough(allow_single_tilde=False),
        rules.RawHtml(comment_style="commonmark"),
        rules.HtmlBlock(),
        _Blocks(blocks),
        _Image(),
    ]
    return Parser(
        create_preset(
            github(),
            prepend=[_Under(blocks)],
            replace=changed,
            append=[_Inline(form, number) for number, form in enumerate(inlines)],
        ),
        positions=True,
    )


# From wenmode's nodes to ours --------------------------------------------------------------------


@cache
def _attribute_names(kind: type[nodes.Node]) -> tuple[str, ...]:
    ours = {"type", "data", "position", "children", "value", "spread", "align"}
    return tuple(f.name for f in fields(kind) if f.name not in ours and not f.name.startswith("_"))


def _convert(theirs: nodes.Node, text: str, places: Sequence[int]) -> Node:
    start, end = _extent(theirs, text)
    children = [_convert(child, text, places) for child in getattr(theirs, "children", ())]
    node = Node(theirs.type, places[start], places[end], children)
    if children:
        node.start = min(node.start, children[0].start)
        node.end = max(node.end, children[-1].end)
    if isinstance(theirs, _FormNode):
        return _fill(node, theirs, places)
    node.value = getattr(theirs, "value", "")
    for name in _attribute_names(type(theirs)):
        value = getattr(theirs, name)
        if value is not None:
            node.attributes[name] = str(value).lower() if isinstance(value, bool) else str(value)
    node.reads = _READS.get(node.type)
    if children:
        node.inside = children[0].start, children[-1].end
    _settle(node, text[start:end])
    return node


def _extent(theirs: nodes.Node, text: str) -> tuple[int, int]:
    """Return where a node stands, without the blanks and line ends around a block."""
    start, end = (theirs.position.start, theirs.position.end) if theirs.position else (0, 0)
    start, end = min(start, len(text)), min(end, len(text))
    if isinstance(theirs, nodes.Code) and not _is_fenced(theirs, text, start):
        end = start  # in a list item, wenmode's own end of indented code is too far
        for _ in theirs.value.splitlines():
            end = text.find("\n", end) + 1 or len(text)
        while start and text[start - 1] == " ":
            start -= 1
    if theirs.block or isinstance(theirs, _FormNode):
        source = text[start:end]
        end = start + len(source.rstrip())
        if not isinstance(theirs, nodes.Code):  # code may begin with the blanks that make it code
            start = end - len(source.strip())
    return start, end


def _is_fenced(code: nodes.Code, text: str, start: int) -> bool:
    """Tell whether the line above the code belongs to it, and not only looks like a fence."""
    end = text.find("\n", start)
    first = text[start : end if end >= 0 else None].strip()
    return first[:3] in ("```", "~~~") and first != code.value.partition("\n")[0].strip()


def _settle(node: Node, source: str) -> None:
    """Add what the type alone does not say."""
    if node.type == "image":
        node.apart = True
    elif node.type == "html" and re.match(r"<br\b", node.value, re.IGNORECASE):
        node.reads = " "
    elif node.type == "link" and not source.startswith("["):  # a bare address
        node.reads, node.children = OBJECT, []
    elif "checked" in node.attributes:  # wenmode leaves the indentation out of this text's end
        first, *others = node.children[0].children
        first.end = others[0].start if others else node.children[0].end


def _fill(node: Node, theirs: _FormNode, places: Sequence[int]) -> Node:
    found = theirs.found
    node.type, node.value, node.apart = theirs.name, found.value, found.apart
    node.attributes = {str(key): str(value) for key, value in found.attributes.items()}
    if theirs.inner:
        last = len(places) - 1
        node.inside = places[min(theirs.inner.start, last)], places[min(theirs.inner.end, last)]
    unsaid = "" if found.apart else None if found.inside else OBJECT
    node.reads = unsaid if found.reads is None else found.reads
    return node
