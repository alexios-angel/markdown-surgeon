"""The command for pictures."""

from __future__ import annotations

from argparse import Namespace
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from .. import files
from ..errors import MarkdownError
from ..pictures import sheet, unused, used
from .shared import Commands, command, count, open_page, path, show, tell


def add(commands: Commands) -> None:
    """Add this command."""
    about = "list the pictures of pages, and the files beside them that seem unused"
    parser = command(commands, "pictures", _pictures, about, "json")
    parser.add_argument("files", nargs="+", type=path, metavar="FILE")
    parser.add_argument(
        "--sheet", type=path, metavar="OUT.jpg", help="write a new picture that shows them all"
    )


def _pictures(args: Namespace) -> int:
    pages = [(file, open_page(file)) for file in args.files]
    rows: list[dict[str, Any]] = [
        {"file": file, "line": line, "picture": url, "state": _state(where)}
        for file, page in pages
        for line, url, where in used(page)
    ]
    spare, searched, unread = unused(page for _, page in pages)
    rows += [
        {"file": None, "line": None, "picture": _near(each), "state": "seems unused"}
        for each in spare
    ]
    if args.sheet:
        shown = [each for _, page in pages for *_, each in used(page) if each and each.is_file()]
        _write_sheet(args.sheet, dict.fromkeys(each.resolve() for each in [*shown, *spare]))
    show(rows, _line, args.json)
    seem = "seems" if len(spare) == 1 else "seem"
    tell(f"searched {', '.join(searched)}: {count(len(spare), 'file')} {seem} unused")
    if spare and unread:
        tell(
            f"{len(unread)} of the files and folders there could not be read: the list is less sure"
        )
    if spare:
        tell("this is a guess: look for yourself before you delete one")
    return 0


def _write_sheet(target: Path, shown: Iterable[Path]) -> None:
    if target.exists() or target.is_symlink():
        raise MarkdownError(f"{target} is there already: choose another name")
    files.write(target, sheet(shown, target.suffix))


def _near(file: Path) -> str:
    here = Path.cwd()
    return (file.relative_to(here) if file.is_relative_to(here) else file).as_posix()


def _state(file: Path | None) -> str:
    if file is None:
        return "elsewhere"
    return "there" if file.is_file() else "missing"


def _line(row: dict[str, Any]) -> str:
    if row["file"] is None:
        return f"{row['picture']}: seems unused"
    return f"{row['file']}:{row['line']}: {row['picture']}: {row['state']}"
