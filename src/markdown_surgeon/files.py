"""Read a Markdown file and write it back, with nothing changed that nobody asked for."""

from __future__ import annotations

import codecs
import os
import secrets
import shutil
from pathlib import Path

from .errors import MarkdownError

_OTHER_MARKS = (codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)


def read(path: Path) -> tuple[bytes, str]:
    """Return the file's byte-order mark, or no bytes, and its text with every line end as it is."""
    return decode(path.read_bytes(), str(path))


def decode(data: bytes, name: str) -> tuple[bytes, str]:
    """Do the same for bytes. ``name`` is what an error calls them."""
    mark = codecs.BOM_UTF8 if data.startswith(codecs.BOM_UTF8) else b""
    try:
        if data.startswith(_OTHER_MARKS):
            raise ValueError("UTF-16")
        return mark, data[len(mark) :].decode("utf-8")
    except ValueError as error:
        raise MarkdownError(f"{name} is not UTF-8 text: save it as UTF-8 first") from error


def write(path: Path, data: bytes) -> None:
    """Write a whole file beside the old one and move it over the old one, whose mode stays."""
    target = path.resolve()
    if target.exists() and not os.access(target, os.W_OK):
        raise MarkdownError(f"{path} is read-only: allow writing to it first")
    beside = target.with_name(f".{secrets.token_hex(8)}.tmp")
    try:
        with beside.open("xb") as file:
            file.write(data)
        if target.exists():
            shutil.copymode(target, beside)
        beside.replace(target)
    except OSError as error:
        raise MarkdownError(f"{path} cannot be written: {error.strerror}") from error
    finally:
        beside.unlink(missing_ok=True)
