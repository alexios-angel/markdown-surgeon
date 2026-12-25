"""Commands that look at pages: outline, show, search, xpath, check."""

from __future__ import annotations

from argparse import Namespace
from dataclasses import asdict
from pathlib import Path
from typing import Any

from ..markdown import Markdown
from ..rule import check
from ..settings import near
from ..tree import Node
from .shared import Commands, command, count, open_page, path, show, tell


def add(commands: Commands) -> None:
    """Add these commands."""
    parser = command(commands, "outline", _outline, "list the headings", "json")
    parser.add_argument("files", nargs="+", type=path, metavar="FILE")

    parser = command(commands, "show", _show, "print the source of one section", "json")
    parser.add_argument("file", type=path, metavar="FILE")
    parser.add_argument("section", metavar="SECTION", help="a title, 'Results > Limits' or a line")

    about = "find words as a reader sees them, whatever markup stands between them"
    parser = command(commands, "search", _search, about, "json")
    parser.add_argument("pattern", metavar="PATTERN", help="a regular expression")
    parser.add_argument("files", nargs="+", type=path, metavar="FILE")
    parser.add_argument("--fixed", action="store_true", help="PATTERN is plain words")

    parser = command(commands, "xpath", _xpath, "select parts of the syntax tree", "json")
    parser.add_argument("path", metavar="PATH", help="an XPath such as //heading[@depth='2']")
    parser.add_argument("files", nargs="+", type=path, metavar="FILE")

    parser = command(commands, "check", _check, "run the rules", "json")
    parser.add_argument("files", nargs="+", type=path, metavar="FILE")


def _outline(args: Namespace) -> int:
    rows = [
        {"file": file, "line": each.line, "depth": each.depth, "path": each.path}
        for file in args.files
        for each in open_page(file).sections
    ]
    show(
        rows,
        lambda row: f"{_at(row)} {'#' * row['depth']} {' > '.join(row['path'])}",
        args.json,
    )
    return 0


def _show(args: Namespace) -> int:
    each = open_page(args.file).section(args.section)
    row = {"file": args.file, "line": each.line, "depth": each.depth, "path": each.path}
    show([{**row, "text": each.text}], lambda row: row["text"], args.json)
    return 0


def _search(args: Namespace) -> int:
    rows = [
        {"file": file, **asdict(hit)}
        for file in args.files
        for hit in open_page(file).search(args.pattern, fixed=args.fixed)
    ]
    show(rows, lambda row: f"{_at(row)} {_around(row)}", args.json)
    if not rows:
        tell("nothing found")
    return 0 if rows else 1


def _around(row: dict[str, Any]) -> str:
    """Return the words found with some of those on both sides."""
    words, first, last = row["passage"], row["at"], row["at"] + len(row["words"])
    start, end = max(0, first - 40), last + 40
    before, after = "..." if start else "", "..." if end < len(words) else ""
    return f"{before}{words[start:end]}{after}"


def _xpath(args: Namespace) -> int:
    rows = []
    for file in args.files:
        doc = open_page(file)
        rows += [_selected(file, doc, each) for each in doc.xpath(args.path)]
    show(rows, lambda row: f"{_at(row)} {row['text']}", args.json)
    return 0


def _selected(file: Path, doc: Markdown, found: Node | str | float | bool) -> dict[str, Any]:
    if not isinstance(found, Node):
        return {"file": file, "text": found}
    source = doc.text[found.start : found.end]
    named = {"type": found.type, "attributes": found.attributes}
    return {"file": file, "line": doc.line(found.start), **named, "text": source}


def _at(row: dict[str, Any]) -> str:
    return f"{row['file']}:{row['line']}:" if "line" in row else f"{row['file']}:"


def _check(args: Namespace) -> int:
    rows = [
        {"file": file, **asdict(finding)}
        for file in args.files
        for finding in check(open_page(file), near(file).rules)
    ]
    show(
        rows,
        lambda row: f"{_at(row)} {row['severity']}: {row['message']} [{row['rule']}]",
        args.json,
    )
    errors = sum(row["severity"] == "error" for row in rows)
    tell(f"{count(errors, 'error')}, {count(len(rows) - errors, 'warning')}")
    return 1 if errors else 0
