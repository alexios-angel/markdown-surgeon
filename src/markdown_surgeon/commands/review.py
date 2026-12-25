"""Commands for a review: comments, comment, changes, track, accept, reject."""

from __future__ import annotations

from argparse import Namespace
from dataclasses import asdict
from typing import Any

from ..errors import MarkdownError, SettingsError
from .shared import Commands, command, count, open_page, path, show, tell, words, write


def add(commands: Commands) -> None:
    """Add these commands."""
    parser = command(commands, "comments", _comments, "list the comments", "json")
    parser.add_argument("files", nargs="+", type=path, metavar="FILE")
    _add_comment(
        commands.add_parser(
            "comment", help="add, edit or remove a comment", description="Change the comments."
        ).add_subparsers(required=True, metavar="ACTION")
    )
    parser = command(commands, "changes", _changes, "list the tracked changes", "json")
    parser.add_argument("files", nargs="+", type=path, metavar="FILE")

    about = "replace words as a tracked change, for others to accept or reject"
    parser = command(commands, "track", _track, about, "author", "dry-run")
    parser.add_argument("file", type=path, metavar="FILE")
    parser.add_argument("old", metavar="OLD", help="plain words that stand in one place only")
    parser.add_argument("new", metavar="NEW", help="plain words, or '' to delete the old ones")
    parser.add_argument("--all", action="store_true", help="replace them in every place")

    for name, about in (("accept", "make tracked changes final"), ("reject", "undo them")):
        parser = command(commands, name, _resolve, about, "dry-run")
        parser.set_defaults(action=name)
        parser.add_argument("file", type=path, metavar="FILE")
        parser.add_argument(
            "numbers", nargs="*", type=int, metavar="NUMBER", help="as 'changes' shows it; all"
        )


def _add_comment(actions: Commands) -> None:
    about = "comment on words that stand in one place only"
    parser = command(actions, "add", _add, about, "author", "dry-run")
    parser.add_argument("file", type=path, metavar="FILE")
    parser.add_argument("text", metavar="TEXT")
    parser.add_argument(
        "--at", required=True, type=words, metavar="WORDS", help="the words it is about"
    )

    parser = command(actions, "edit", _edit, "give a comment another text", "dry-run")
    parser.add_argument("file", type=path, metavar="FILE")
    parser.add_argument("id", metavar="ID", help="as 'comments' shows it")
    parser.add_argument("text", metavar="TEXT")

    parser = command(actions, "remove", _remove, "take comments out", "dry-run")
    parser.add_argument("file", type=path, metavar="FILE")
    parser.add_argument("ids", nargs="*", metavar="ID", help="as 'comments' shows them")
    parser.add_argument("--all", action="store_true", help="take out every comment")


def _comments(args: Namespace) -> int:
    rows = [
        {"file": file, **asdict(each)} for file in args.files for each in open_page(file).comments
    ]
    show(
        rows,
        lambda row: f"{_signed(row)}: {row['text']} (on {row['about']!r}) [{row['id']}]",
        args.json,
    )
    return 0


def _changes(args: Namespace) -> int:
    rows = [
        {"file": file, **asdict(each)} for file in args.files for each in open_page(file).changes
    ]
    show(
        rows,
        lambda row: f"{_signed(row)}: {row['old']!r} -> {row['new']!r} [{row['number']}]",
        args.json,
    )
    return 0


def _signed(row: dict[str, Any]) -> str:
    return f"{row['file']}:{row['line']}: {row['author'] or 'nobody'}"


def _add(args: Namespace) -> int:
    doc = open_page(args.file)
    key = doc.add_comment(args.text, at=args.at, author=args.author)
    write([(args.file, doc)], dry_run=args.dry_run)
    tell(f"comment {key}")
    return 0


def _edit(args: Namespace) -> int:
    doc = open_page(args.file)
    doc.edit_comment(args.id, args.text)
    write([(args.file, doc)], dry_run=args.dry_run)
    return 0


def _remove(args: Namespace) -> int:
    if bool(args.ids) == args.all:
        raise SettingsError("name the comments to remove, or give --all")
    doc = open_page(args.file)
    ids = [each.id for each in doc.comments] if args.all else args.ids
    doc.remove_comments(*ids)
    write([(args.file, doc)], dry_run=args.dry_run)
    tell(count(len(ids), "comment"))
    return 0


def _track(args: Namespace) -> int:
    doc = open_page(args.file)
    places = doc.search(args.old, fixed=True)
    if not places:
        raise MarkdownError(f"{args.old!r} is not in the text")
    if len(places) > 1 and not args.all:
        lines = ", ".join(str(hit.line) for hit in places)
        raise MarkdownError(
            f"{args.old!r} stands in {len(places)} places (lines {lines}): "
            "give more words, or --all"
        )
    with doc.tracking(author=args.author):
        changed = doc.replace(args.old, args.new, fixed=True)
    write([(args.file, doc)], dry_run=args.dry_run)
    tell(count(changed, "change"))
    return 0


def _resolve(args: Namespace) -> int:
    doc = open_page(args.file)
    before = len(doc.changes)
    getattr(doc, args.action)(*args.numbers)
    write([(args.file, doc)], dry_run=args.dry_run)
    tell(count(before - len(doc.changes), "change"))
    return 0
