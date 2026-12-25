"""What Pandoc adds to Markdown, as a syntax plug-in: ``FORMS`` is the whole list."""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence

from . import attributes
from .brackets import pairs
from .syntax import BlockForm, Form, Found, InlineForm, pattern

# Inside a line ------------------------------------------------------------------------------------

_HIDDEN = {"comment-start", "deletion"}


def _span(text: str, start: int) -> Found | None:
    """``[words]{.class}``, which is how Pandoc writes comments and tracked changes too."""
    close = pairs(text).get(start)
    named = attributes.read(text, close + 1) if close else None
    if close is None or named is None:
        return None
    found, end = named
    hidden = close == start + 1 or _HIDDEN.intersection(found.get("class", "").split())
    return Found(end, (start + 1, close), found, reads="" if hidden else None)


def _note(text: str, start: int) -> Found | None:
    """``^[A note with its words in place.]``"""
    close = pairs(text).get(start + 1)
    return Found(close + 1, (start + 2, close), apart=True) if close else None


_REST = re.compile(r"\s*\Z")


def _attributes(text: str, start: int) -> Found | None:
    """``{#limits .wide}`` right behind a link, a picture or code, or at the end of a block."""
    raw = re.compile(r"\{=\w+\}").match(text, start)
    named = ({}, raw.end()) if raw else attributes.read(text, start)
    if named is None or start == 0:
        return None
    found, end = named
    if text[start - 1] not in ")]`" and not _REST.match(text, end):
        return None
    return Found(end, attributes=found, reads="")


_KEY = re.compile(r"(?<!\w)@(?:\{([^{}\s]+)\}|(\w(?:\w|[:.#$%&+?<>~/-](?=\w))*))")


def _citation(text: str, start: int) -> Found | None:
    """``@key``, alone or in ``[see @key, p. 5]``. It names an entry, so it is no word."""
    match = _KEY.match(text, start)
    return Found(match.end(), attributes={"key": match[1] or match[2]}) if match else None


_BRACES = r"\{(?:[^{}]|\{(?:[^{}]|\{[^{}]*\})*\})*\}"

_INLINE = (
    InlineForm("span", "[", _span),
    InlineForm("note", "^", _note),
    InlineForm("superscript", "^", pattern(r"\^(?P<words>(?:\\.|[^\s^\\])+)\^")),
    InlineForm("subscript", "~", pattern(r"(?<!~)~(?P<words>(?:\\.|[^\s~\\])+)~(?!~)")),
    InlineForm("math", "$", pattern(r"\$\$(?P<value>(?:\\.|[^\\$]|\$(?!\$))+)\$\$")),
    InlineForm("inlineMath", "$", pattern(r"\$(?!\s)(?P<value>(?:\\.|[^\\$])+)(?<!\s)\$(?!\d)")),
    InlineForm("tex", "\\", pattern(rf"(?P<value>\\[A-Za-z]+\*?(?:\[[^\]\n]*\]|{_BRACES})*)")),
    InlineForm("noBreakSpace", "\\", pattern(r"\\ ", reads="\u00a0")),
    InlineForm("citation", "@", _citation),
    InlineForm("attributes", "{", _attributes),
)

# Whole lines --------------------------------------------------------------------------------------


def _first(lines: Sequence[str], start: int, wanted: Callable[[str], object]) -> int:
    """Return the number of the first line from ``start`` on that is wanted, or of the end."""
    return next((at for at in range(start, len(lines)) if wanted(lines[at])), len(lines))


def _is_blank(line: str) -> bool:
    return not line.strip()


_FIELD = re.compile(r"\s*(?:#|[\"']?\w[^:]*:(?:\s|$))")


def _front_matter(lines: Sequence[str], start: int) -> Found | None:
    """YAML between ``---`` and ``---`` or ``...``, such as the title and the author."""
    if start + 1 == len(lines) or not _FIELD.match(lines[start + 1]):
        return None
    end = _first(lines, start + 1, lambda line: line.rstrip() in ("---", "..."))
    return Found(end + 1, value="".join(lines[start + 1 : end])) if end < len(lines) else None


_DIV = re.compile(r"\s*:{3,}\s*")
_CODE_FENCE = re.compile(r"\s*(`{3,}|~{3,})(.*)")


def _div(lines: Sequence[str], start: int) -> Found | None:
    """``::: {.note}`` or ``::: note`` down to its own ``:::``, or to the end if that is missing."""
    head = _DIV.sub("", lines[start], count=1)
    word = head.split()[0]
    found, behind = attributes.read(head, 0) or ({"class": word}, len(word))
    if head[behind:].strip(" \t\n:"):
        return None
    depth, fence = 1, ""
    for index in range(start + 1, len(lines)):
        code, colons = _CODE_FENCE.match(lines[index]), _DIV.match(lines[index])
        if fence:
            if code and code[1].startswith(fence) and not code[2].strip():
                fence = ""
        elif code:
            fence = code[1]
        elif colons:
            depth += 1 if lines[index][colons.end() :] else -1
        if depth == 0:
            return Found(index + 1, (start + 1, index), found)
    return Found(len(lines), (start + 1, len(lines)), found)


def _math(lines: Sequence[str], start: int) -> Found | None:
    """A formula from ``$$`` to ``$$`` with no blank line in it and no words behind it."""
    for end in range(start, len(lines)):
        line = lines[end].strip()
        formula, close, behind = (line[2:] if end == start else line).partition("$$")
        if not line or behind:
            return None
        if close:
            above = "".join(lines[start:end]).strip()[2:]
            return Found(end + 1, value=(above + formula).strip())
    return None


def _tex(lines: Sequence[str], start: int) -> Found | None:
    r"""``\begin{name}`` down to ``\end{name}``."""
    name = lines[start].partition("{")[2].partition("}")[0]
    end = _first(lines, start, lambda line: f"\\end{{{name}}}" in line) + 1
    return Found(end, value="".join(lines[start:end])) if end <= len(lines) else None


_DASHES = r"-{2,}(?: +-{2,})*\s*$"
_COLUMNS = r"-{2,}(?: +-{2,})+\s*$"


def _drawn_table(lines: Sequence[str], start: int) -> Found | None:
    """A table drawn with dashes, blanks and plus signs. A changed word would move its columns."""
    first = lines[start].lstrip()
    if first.startswith("+"):
        end = _first(lines, start, lambda line: line.lstrip()[:1] not in ("+", "|"))
        return Found(end) if end > start + 2 else None
    end = _first(lines, start, _is_blank)
    if end < start + 3:
        return None
    if not re.match(_DASHES, first):  # the names of the columns, the dashes, and at least one row
        return Found(end)
    if not any(re.match(_COLUMNS, line.lstrip()) for line in lines[start:end]):
        return None
    for index in range(start + 2, len(lines)):
        last = index + 1 == len(lines) or _is_blank(lines[index + 1])
        if last and re.match(_DASHES, lines[index].lstrip()):
            return Found(index + 1)
    return None


_INDENT = r" {4}| {0,3}\t"
_ITEM = re.compile(
    r" {0,3}(?:(?P<colon>[:~])|(?P<example>\(?@[\w-]*[.)])"
    r"|\(?(?:#|[a-z]|[ivxlc]+|\d+)[.)]|\(?[A-Z]\)|[A-Z]\.(?=\s\s))(?: {1,4}(?=\S)|\s)"
)
_NO_TERM = re.compile(
    r"\s*(?:[-+*#>]\s|[<|]|--|:::|```|~~~|___|\.\.\.|\*{3}\s*$|\\(?:begin|end)\b)|" + _ITEM.pattern
)


def _continued(lines: Sequence[str], start: int) -> Found | None:
    """Indented lines that go on with an item CommonMark does not know: ``a.``, ``(@)``, ``:``.

    They are code, as in Pandoc, when the words of the item start further right than they do.
    """
    above = _outdented(lines, start)
    top = above
    while top > 0 and not _is_blank(lines[top - 1]):
        top -= 1
    items = [(at, _item(lines[at])) for at in range(max(top, 0), above + 1)]
    at, item = next(((at, item) for at, item in reversed(items) if item), (0, None))
    if not item or not (_has_term(lines, at) if item["colon"] else items[0][1]):
        return None
    margin = 4 if item["example"] else item.end()  # which four blanks always go on with
    if margin > 4:
        return None
    end = _first(lines, start, lambda line: not _belongs(line))
    return Found(end, (start, end), margin=margin)


def _belongs(line: str) -> bool:
    return _is_blank(line) or bool(re.match(_INDENT, line))


def _outdented(lines: Sequence[str], start: int) -> int:
    """Return the number of the last line above ``start`` that is not indented, or -1."""
    return next((at for at in range(start - 1, -1, -1) if not _belongs(lines[at])), -1)


def _item(line: str) -> re.Match[str] | None:
    """Return the mark at the start of an item and the blanks behind it."""
    return _ITEM.match(line.expandtabs(4))


def _has_term(lines: Sequence[str], at: int) -> bool:
    """Tell whether a definition stands below its term: a line of its own, right above it."""
    above = _outdented(lines, at)
    while above >= 0 and (item := _item(lines[above])) and item["colon"]:
        at, above = above, _outdented(lines, above)
    alone = above == 0 or _is_blank(lines[above - 1])
    return 0 <= above >= at - 2 and alone and not _NO_TERM.match(lines[above])


_BLOCK = (
    BlockForm("frontMatter", r"---\s*$", _front_matter),
    BlockForm("div", r":{3,}\s*[^\s:]", _div),
    BlockForm("math", r"\$\$(?!.*\$\$.*\S)", _math),
    BlockForm("tex", r"\\begin\{", _tex),
    BlockForm(
        "drawnTable",
        rf"\+[-=:+]+\+\s*$|{_DASHES}",
        _drawn_table,
        under=rf" *{_COLUMNS}| +{_DASHES}",
    ),
    BlockForm("continued", _INDENT, _continued),
)

FORMS: tuple[Form, ...] = (*_BLOCK, *_INLINE)
