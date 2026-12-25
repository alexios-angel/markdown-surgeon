"""Commands that edit pages: replace, section."""

from __future__ import annotations

import sys
from argparse import Namespace

from .. import files
from ..errors import MarkdownError
from .shared import Commands, command, count, open_page, path, tell, words, write

_ACTIONS = {
    "replace": "put new text in place of a section, heading included",
    "replace-body": "put new text in place of all below a heading",
    "insert-before": "put new text in front of a section",
    "insert-after": "put new text behind a section and its subsections",
    "append": "put new text at the end of a section, before its first subsection",
}
"""The actions that take new text. Section has a method for each, with this name."""


def add(commands: Commands) -> None:
    """Add these commands."""
    about = "replace words as a reader sees them; the markup around them stays"
    parser = command(commands, "replace", _replace, about, "dry-run")
    parser.add_argument("pattern", metavar="PATTERN", help="a regular expression")
    parser.add_argument("new", metavar="NEW", help=r"plain words; \1 is the first group")
    parser.add_argument("files", nargs="+", type=path, metavar="FILE")
    parser.add_argument("--fixed", action="store_true", help="PATTERN and NEW are plain words")

    section = commands.add_parser(
        "section", help="edit by section", description="Edit by section."
    ).add_subparsers(required=True, metavar="ACTION")
    for name, about in _ACTIONS.items():
        parser = command(section, name, _with_text, about, "dry-run")
        parser.set_defaults(action=name.replace("-", "_"))
        _add_place(parser)
        parser.add_argument(
            "--with",
            dest="source",
            type=path,
            metavar="FILE",
            help="read the new text from this file, not from standard input",
        )
    _add_place(command(section, "delete", _delete, "take a section out", "dry-run"))
    parser = command(section, "move", _move, "move a section", "dry-run")
    _add_place(parser)
    where = parser.add_mutually_exclusive_group(required=True)
    where.add_argument(
        "--before", type=words, metavar="OTHER", help="the section to put it in front of"
    )
    where.add_argument("--after", type=words, metavar="OTHER", help="the section to put it behind")


def _add_place(parser: Commands) -> None:
    parser.add_argument("file", type=path, metavar="FILE")
    parser.add_argument("section", metavar="SECTION", help="a title, 'Results > Limits' or a line")


def _replace(args: Namespace) -> int:
    pages, found, total = [], 0, 0
    for file in args.files:
        doc = open_page(file)
        try:
            found += len(doc.search(args.pattern, fixed=args.fixed))
            total += doc.replace(args.pattern, args.new, fixed=args.fixed)
        except MarkdownError as error:
            raise type(error)(f"{file}: {error}") from error
        pages.append((file, doc))
    write(pages, dry_run=args.dry_run)
    tell(count(total, "replacement") if found else "nothing found")
    return 0 if found else 1


def _with_text(args: Namespace) -> int:
    data = (
        args.source.read_bytes() if args.source else (sys.stdin.buffer.read() if sys.stdin else b"")
    )
    _, text = files.decode(data, str(args.source or "the standard input"))
    doc = open_page(args.file)
    getattr(doc.section(args.section), args.action)(text)
    write([(args.file, doc)], dry_run=args.dry_run)
    return 0


def _delete(args: Namespace) -> int:
    doc = open_page(args.file)
    doc.section(args.section).delete()
    write([(args.file, doc)], dry_run=args.dry_run)
    return 0


def _move(args: Namespace) -> int:
    doc = open_page(args.file)
    section, before = doc.section(args.section), doc.text
    if args.before is not None:
        section.move_before(doc.section(args.before))
    else:
        section.move_after(doc.section(args.after))
    if doc.text == before:
        tell("nothing changed: the section stands there already")
    write([(args.file, doc)], dry_run=args.dry_run)
    return 0
