"""The command ``markdown-surgeon``."""

from __future__ import annotations

import argparse
import io
import os
import re
import sys
import warnings
from collections.abc import Sequence
from importlib.metadata import version

from .commands import edit, look, picture, review
from .errors import MarkdownError, SettingsError

_EXAMPLES = """\
examples:
  markdown-surgeon search 'tide tables?' report.md
  markdown-surgeon replace colour color report.md --dry-run
  markdown-surgeon section append report.md 'Results > Limits' --with more.md
  markdown-surgeon check *.md

exit codes: 0 done, 1 it failed or a check found something, 2 wrong usage
"""


def main(argv: Sequence[str] | None = None) -> int:
    """Run the command and return its exit code."""
    for stream in (sys.stdout, sys.stderr):
        if isinstance(stream, io.TextIOWrapper):  # the source, and names of files, as they are
            stream.reconfigure(encoding="utf-8", errors="surrogateescape", newline="")
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        code = _run(argv)
    for message in dict.fromkeys(str(warning.message) for warning in caught):
        _tell(message)
    return code


def _run(argv: Sequence[str] | None) -> int:
    try:
        try:
            args = _parser().parse_args(argv)
            _refuse_other_encodings(args)
            return args.job(args)
        finally:
            print(end="", flush=True)  # here, so that a failure to write is met below
    except BrokenPipeError:  # what reads the output has enough, as "head" does
        _drop_output()
        return 1
    except OSError as error:
        _tell(f"{error.filename}: {error.strerror}" if error.filename else error)
        if not error.filename:
            _drop_output()
        return 1
    except MarkdownError as error:
        _tell(error)
        return 2 if isinstance(error, SettingsError) else 1


def _drop_output() -> None:
    """Send what is still to be written nowhere, or Python would fail with it once more."""
    os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())


def _refuse_other_encodings(args: argparse.Namespace) -> None:
    """Refuse words with bytes that are not UTF-8. The name of a file may hold any."""
    for value in vars(args).values():
        for words in value if isinstance(value, list) else [value]:
            if isinstance(words, str) and re.search("[\ud800-\udfff]", words):
                raise SettingsError(f"the argument {words!r} is not UTF-8")


def _tell(message: object) -> None:
    print(f"markdown-surgeon: {message}", file=sys.stderr)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="markdown-surgeon",
        description="Search, edit, comment on and check Pandoc Markdown by its structure.",
        epilog=_EXAMPLES,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--version", action="version", version=f"%(prog)s {version('markdown-surgeon')}"
    )
    commands = parser.add_subparsers(required=True, metavar="COMMAND")
    for group in (look, edit, review, picture):
        group.add(commands)
    return parser
