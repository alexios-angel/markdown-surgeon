"""What several commands need: open a page, show results, write changes or only show them."""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections.abc import Callable, Iterable, Sequence
from difflib import unified_diff
from pathlib import Path
from typing import Any

from .. import files
from ..markdown import Markdown
from ..settings import near

Commands = Any
"""What ``ArgumentParser.add_subparsers`` returns. argparse keeps its class to itself."""
Job = Callable[[argparse.Namespace], int]
"""What a command does. It returns the exit code."""


def command(commands: Commands, name: str, job: Job, about: str, *options: str) -> Any:
    """Add a subcommand. ``options`` are the common ones: ``json``, ``dry-run``, ``author``."""
    parser = commands.add_parser(name, help=about, description=f"{about[0].upper()}{about[1:]}.")
    parser.set_defaults(job=job)
    if "json" in options:
        parser.add_argument("--json", action="store_true", help="print JSON")
    if "dry-run" in options:
        parser.add_argument(
            "--dry-run", action="store_true", help="show what would change, and change nothing"
        )
    if "author" in options:
        parser.add_argument(
            "--author", type=words, help="who signs it, in place of the one in the settings"
        )
    return parser


def words(argument: str) -> str:
    """Take an argument that may not be empty."""
    if not argument:
        raise argparse.ArgumentTypeError("it is empty")
    return argument


def path(argument: str) -> Path:
    """Take the name of a file, which may not be empty: that would be the present folder."""
    return Path(words(argument))


def open_page(file: Path) -> Markdown:
    """Read a file with the settings of its project."""
    settings = near(file)
    return Markdown.read(file, syntax=settings.syntax, author=settings.author or None)


def show(
    rows: Iterable[dict[str, Any]], line: Callable[[dict[str, Any]], str], as_json: bool
) -> None:
    """Print each result on a line of its own, or all of them as a JSON list."""
    if as_json:
        print(json.dumps(list(rows), ensure_ascii=False, indent=2, default=str))
    else:
        for row in rows:
            print(line(row))


def write(pages: Sequence[tuple[Path, Markdown]], *, dry_run: bool) -> None:
    """Save every page that changed, or print the changes as a diff."""
    for file, doc in pages:
        before = files.read(file)[1]
        if doc.text == before:
            continue
        if not dry_run:
            doc.save()
            continue
        name = file.as_posix()
        for line in unified_diff(_lines(before), _lines(doc.text), name, name):
            end = "" if line.endswith("\n") else "\n\\ No newline at end of file\n"
            print(line, end=end)


def _lines(text: str) -> list[str]:
    return re.findall(r"[^\n]*\n|[^\n]+", text)


def tell(message: str) -> None:
    """Say on standard error what was done."""
    print(message, file=sys.stderr)


def count(number: int, thing: str) -> str:
    """Return ``1 comment`` or ``2 comments``."""
    return f"{number} {thing}{'' if number == 1 else 's'}"
