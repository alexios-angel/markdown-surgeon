"""The pictures of a page, and the picture files that nothing seems to use."""

from __future__ import annotations

import codecs
import html
import os
import re
import unicodedata
from collections.abc import Iterable
from io import BytesIO
from math import ceil
from pathlib import Path
from urllib.parse import unquote

from .errors import MarkdownError
from .markdown import Markdown
from .targets import targets

_FOLDERS = ("images", "media", "{}_files")
"""Where pictures are kept beside a page. ``{}`` is the page's name."""
_SKIPPED = {".git", ".venv", "node_modules"}
"""Folders with other people's files, which nobody links to."""
_SIGNATURE = re.compile(
    rb"""\x89PNG\r\n | \xff\xd8\xff | GIF8[79]a | BM.{4}\0{4} | RIFF.{4}WEBP
    | II\*\0 | MM\0\* | .{4}ftypavif | (?:\xef\xbb\xbf)?\s*(?:<\?xml.*?|<!--.*?)?<svg\b""",
    re.DOTALL | re.VERBOSE,
)


def used(doc: Markdown) -> list[tuple[int, str, Path | None]]:
    """Return the line, the address and the file of each picture; no file for a web address."""
    return [(each.line, each.url, each.file(doc)) for each in targets(doc) if each.picture]


def unused(pages: Iterable[Markdown]) -> tuple[list[Path], list[str], set[Path]]:
    """Return the picture files beside these pages that nothing seems to use, and how it looked.

    That is: where it looked, and the files and folders there that could not be read.

    The files are those in ``images``, ``media`` and ``<page>_files`` beside each page, and in the
    folders below the page whose pictures it shows. One counts as used when any file of the project
    holds its name in some spelling. The project is the nearest folder above with a ``.git`` or a
    ``pyproject.toml``. Without one it is the page's folder and the files right above it.

    This is a guess: a program can put a name together, and a page can lie outside of the project.
    """
    folders: set[Path] = set()
    projects: dict[Path, bool] = {}
    linked: set[Path] = set()
    for page in pages:
        if page.path is None:
            continue
        home = page.path.resolve().parent
        shown = {path.resolve() for _, _, path in used(page) if path}
        linked |= shown
        folders.update(home / name.format(page.path.stem) for name in _FOLDERS)
        folders.update(path.parent for path in shown if path.is_relative_to(home))
        project = _project(home)
        projects[project or home] = project is not None
    unread: set[Path] = set()
    files = {file for each in folders if each.is_dir() for file in _files(each, unread, 1)}
    left = {file for file in files - linked if not file.is_symlink() and is_picture(file)}
    for project, is_whole in projects.items():
        near = [] if is_whole else _files(project.parent, unread, 1)
        left -= _named(left, [*_files(project, unread), *near], unread)
    above = {True: "", False: " and the files right above it"}
    searched = [f"{path.as_posix()}{above[whole]}" for path, whole in projects.items()]
    return sorted(left), searched, unread


def is_picture(path: Path) -> bool:
    """Tell from the first bytes of a file whether it is a picture."""
    try:
        if not path.is_file():
            return False
        with path.open("rb") as file:
            return bool(_SIGNATURE.match(file.read(1024)))
    except OSError:  # it may not be read
        return False


def _project(folder: Path) -> Path | None:
    for each in (folder, *folder.parents):
        if (each / ".git").exists() or (each / "pyproject.toml").exists():
            return each
    return None


def _files(folder: Path, unread: set[Path], depth: int = 0) -> list[Path]:
    """Return the files in a folder and below it, hidden ones too. ``depth`` 1: not below it."""
    found: list[Path] = []
    walk = os.walk(folder, onerror=lambda error: unread.add(Path(error.filename)))
    for at, (path, below, names) in enumerate(walk, 1):
        below[:] = [] if at == depth else [name for name in below if name not in _SKIPPED]
        found += [Path(path, name) for name in names]
    return found


def _named(pictures: set[Path], files: list[Path], unread: set[Path]) -> set[Path]:
    """Return the pictures whose name, or a link's that leads to one, stands in some file."""
    names = {path: [path] for path in pictures}
    for file in files if pictures else ():
        if file.is_symlink() and file.resolve() in names:
            names[file.resolve()].append(file)
    left = {path: _spelled(each) for path, each in names.items()}
    for file in files if pictures else ():
        if not left:
            break
        try:
            text = "" if is_picture(file) and file.suffix.lower() != ".svg" else _text(file)
        except OSError:
            unread.add(file)
            continue
        left = {path: name for path, name in left.items() if not name.search(text)}
    return pictures - left.keys()


def _spelled(paths: list[Path]) -> re.Pattern[str]:
    """Return a pattern for the file names, and for ``{map}`` and ``images/map`` without ending."""
    each = [
        rf"(?<![\w.-]){re.escape(_plain(path.name))}(?!\.?[\w-])"
        rf"|(?<=[/{{(\"'=]){re.escape(_plain(path.stem))}(?!\.?[\w-])"
        for path in paths
    ]
    return re.compile("|".join(each), re.IGNORECASE)


def _text(file: Path) -> str:
    """Return a file as it is, and once more with the spellings of web and Markdown undone."""
    data = file.read_bytes() if file.is_file() else b""
    is_wide = data.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE))
    text = data.decode("utf-16" if is_wide else "utf-8", "replace").replace("\0", "")
    undone = unquote(html.unescape(re.sub(r"\\(?=[!-/:-@\[-`{-~])", "", text)))
    return _plain(f"{text}\n{undone}")


def _plain(words: str) -> str:
    """Return one spelling for letters like ``ö``, which can be one character or two."""
    return unicodedata.normalize("NFC", words)


# A sheet with all of them -------------------------------------------------------------------------

_CELL, _ROOM, _COLUMNS = 240, 20, 4


def sheet(paths: Iterable[Path], kind: str) -> bytes:
    """Return one picture that shows many small ones, each above its file name.

    ``kind`` is the ending of the file to write, such as ``.jpg``. A picture that Pillow cannot
    read, such as an SVG drawing, leaves its place empty.
    """
    try:
        from PIL import Image, ImageDraw  # an optional dependency
    except ImportError as error:
        why = "a sheet needs Pillow: install markdown-surgeon with its extra 'pictures'"
        raise MarkdownError(why) from error
    formats = Image.registered_extensions()
    if kind.lower() not in formats:
        raise MarkdownError(f"Pillow writes no {kind or 'nameless'} files: take .jpg or .png")
    shown = list(paths)
    if not shown:
        raise MarkdownError("there is no picture to put on the sheet")
    size = (_CELL * _COLUMNS, (_CELL + _ROOM) * ceil(len(shown) / _COLUMNS))
    page = Image.new("RGB", size, "white")
    draw = ImageDraw.Draw(page)
    for index, path in enumerate(shown):
        left, top = _CELL * (index % _COLUMNS), (_CELL + _ROOM) * (index // _COLUMNS)
        try:
            with Image.open(path) as picture:
                picture.thumbnail((_CELL - 8, _CELL - 8))
                page.paste(picture.convert("RGB"), (left + 4, top + 4))
        except OSError:
            pass
        draw.text((left + 4, top + _CELL), path.name, fill="black")
    data = BytesIO()
    page.save(data, formats[kind.lower()])
    return data.getvalue()
