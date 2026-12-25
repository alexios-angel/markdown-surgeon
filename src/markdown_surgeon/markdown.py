"""One Markdown document: read it, look at it, change it, save it."""

from __future__ import annotations

import getpass
import re
import warnings
from collections import Counter
from collections.abc import Generator, Iterable
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

from . import changes, comments, files, sections, xpath
from .changes import Change
from .comments import Comment
from .errors import MarkdownError, SettingsError
from .parser import parse
from .passages import Passage
from .plugins import SYNTAXES
from .reading import Reading
from .rewrite import rewrite
from .syntax import BlockForm, Form, InlineForm
from .tree import Node
from .words import Hit, compile_pattern, reword, search


class Markdown:
    """A Markdown text whose every edit leaves all other bytes alone.

    An edit that cannot be written correctly raises MarkdownError and changes nothing.
    """

    def __init__(
        self,
        text: str,
        *,
        syntax: Iterable[str | Iterable[Form]] = ("pandoc",),
        author: str | None = None,
    ) -> None:
        """Read a text. ``syntax`` names plug-ins, or holds lists of forms.

        ``author`` signs comments and changes that name nobody. The default is the system's name
        for the user.
        """
        self.path: Path | None = None
        self.author = author
        self.syntax = tuple(syntax)
        self._mark = b""
        self._tracked: tuple[str, str] | None = None
        self._reading = Reading(text, [form for each in self.syntax for form in _forms(each)])

    @classmethod
    def read(
        cls,
        path: str | Path,
        *,
        syntax: Iterable[str | Iterable[Form]] = ("pandoc",),
        author: str | None = None,
    ) -> Markdown:
        """Read a UTF-8 file."""
        mark, text = files.read(Path(path))
        doc = cls(text, syntax=syntax, author=author)
        doc.path, doc._mark = Path(path), mark
        return doc

    def save(self, path: str | Path | None = None) -> None:
        """Write the text to its file, or to another one."""
        target = Path(path) if path else self.path
        if target is None:
            raise MarkdownError("this text was not read from a file: say where to save it")
        files.write(target, self.to_bytes())

    def to_bytes(self) -> bytes:
        """Return what ``save`` writes."""
        try:
            return self._mark + self.text.encode("utf-8")
        except UnicodeEncodeError as error:
            raise MarkdownError(f"the text cannot be written as UTF-8: {error}") from error

    # Looking at it

    @property
    def text(self) -> str:
        """The source as it is now."""
        return self._reading.text

    @property
    def root(self) -> Node:
        """The syntax tree of the present text. An edit does not change it but makes a new one."""
        return self._reading.root

    @property
    def passages(self) -> list[Passage]:
        """The words of each paragraph, heading, table cell, caption and note, in reading order."""
        return self._reading.passages

    def line(self, offset: int) -> int:
        """Return the number of the line that holds an offset, such as a node's ``start``."""
        return self._reading.line(offset)

    def search(self, pattern: str, *, fixed: bool = False) -> list[Hit]:
        """Find a regular expression in the words a reader sees. ``fixed``: plain words."""
        return list(search(self._reading, compile_pattern(pattern, fixed=fixed)))

    def xpath(self, path: str) -> list[Node | str | float | bool]:
        """Return what an XPath selects in the syntax tree, such as ``//heading[@depth='2']``."""
        return xpath.select(self._reading, path)

    @property
    def sections(self) -> list[Section]:
        """Every section in reading order."""
        places = sections.outline(self._reading)
        seen: Counter[tuple[str, ...]] = Counter()
        found = []
        for place in places:
            found.append(Section(self, place.path, seen[place.path]))
            seen[place.path] += 1
        return found

    def section(self, name: str) -> Section:
        """Return a section by its title, by titles (``Results > Limits``) or by a line number."""
        place = sections.find(self._reading, name)
        same = [p for p in sections.outline(self._reading) if p.path == place.path]
        return Section(self, place.path, same.index(place))

    # Changing the words

    def replace(self, pattern: str, new: str, *, fixed: bool = False) -> int:
        r"""Replace what a regular expression finds, and return how many matches changed.

        ``new`` is plain words, with ``\1`` for a group unless ``fixed``. Words that stay keep
        their markup, and new ones take the markup of the first word that goes.
        """
        compiled = compile_pattern(pattern, fixed=fixed)
        found, count = reword(
            self._reading, compiled, lambda match: new if fixed else _filled(match, new)
        )
        self._reading = rewrite(self._reading, found, self._tracked)
        return count

    @contextmanager
    def tracking(self, *, author: str | None = None, date: str | None = None) -> Generator[None]:
        """Record each ``replace`` inside the ``with`` block as a tracked change."""
        before = self._tracked
        self._tracked = changes.marks(self._signature(author), date or _now())
        try:
            yield
        finally:
            self._tracked = before

    @property
    def changes(self) -> list[Change]:
        """The tracked changes in reading order."""
        return changes.listed(self._reading)

    def accept(self, *numbers: int) -> None:
        """Make tracked changes final: all of them, or those with these numbers."""
        self._reading = changes.resolve(self._reading, numbers or None, accept=True)

    def reject(self, *numbers: int) -> None:
        """Undo tracked changes: all of them, or those with these numbers."""
        self._reading = changes.resolve(self._reading, numbers or None, accept=False)

    # Comments

    @property
    def comments(self) -> list[Comment]:
        """The comments in reading order."""
        return comments.listed(self._reading)

    def add_comment(
        self, text: str, *, at: str, author: str | None = None, date: str | None = None
    ) -> str:
        """Comment on the words ``at``, which stand in one place only. Return the comment's id."""
        signed = self._signature(author), date or _now()
        self._reading, key = comments.add(self._reading, text, at, *signed)
        return key

    def edit_comment(self, key: str, text: str) -> None:
        """Give the comment with this id another text."""
        self._reading = comments.edit(self._reading, key, text)

    def remove_comments(self, *keys: str) -> None:
        """Take out the comments with these ids. The words they are about stay."""
        self._reading = comments.remove(self._reading, keys)

    def _signature(self, author: str | None) -> str:
        try:
            return author or self.author or getpass.getuser()
        except (OSError, KeyError, ImportError) as error:
            raise MarkdownError("the system has no name for the user: name the author") from error


class Section:
    """A heading and all below it. It follows its heading while the document changes."""

    def __init__(self, doc: Markdown, path: tuple[str, ...], number: int) -> None:
        self._doc, self.path, self._number = doc, path, number

    @property
    def _place(self) -> sections.Place:
        same = [p for p in sections.outline(self._doc._reading) if p.path == self.path]
        if self._number >= len(same):
            raise MarkdownError(f"the section {' > '.join(self.path)!r} is gone")
        return same[self._number]

    @property
    def title(self) -> str:
        """The words of its heading."""
        return self.path[-1]

    @property
    def depth(self) -> int:
        """The depth of its heading, from 1 to 6."""
        return self._place.depth

    @property
    def line(self) -> int:
        """The line of its heading."""
        return self._place.line

    @property
    def text(self) -> str:
        """Its source, without the blank lines at the end."""
        place = self._place
        return self._doc.text[place.start : place.end].rstrip()

    def replace(self, text: str) -> None:
        """Put new text in its place, heading included."""
        self._edit(sections.replace(self._doc._reading, self._place, text))

    def replace_body(self, text: str) -> None:
        """Put new text in place of all below its heading, subsections included."""
        self._edit(sections.replace_body(self._doc._reading, self._place, text))

    def insert_before(self, text: str) -> None:
        """Put new text in front of its heading."""
        self._edit(sections.insert_before(self._doc._reading, self._place, text))

    def insert_after(self, text: str) -> None:
        """Put new text behind it and all its subsections."""
        self._edit(sections.insert_after(self._doc._reading, self._place, text))

    def append(self, text: str) -> None:
        """Put new text at the end of its own text, before its first subsection."""
        self._edit(sections.append(self._doc._reading, self._place, text))

    def delete(self) -> None:
        """Take it out, subsections included."""
        self._edit(sections.delete(self._doc._reading, self._place))

    def move_before(self, other: Section) -> None:
        """Move it in front of another section."""
        self._edit(sections.move(self._doc._reading, self._place, other._place, before=True))

    def move_after(self, other: Section) -> None:
        """Move it behind another section and all its subsections."""
        self._edit(sections.move(self._doc._reading, self._place, other._place, before=False))

    def _edit(self, reading: Reading) -> None:
        if self._doc._tracked:
            raise MarkdownError(
                "the edit of a section cannot be tracked, because Pandoc marks changes inside "
                "paragraphs: make it outside of tracking()"
            )
        self._doc._reading = reading


def _filled(match: re.Match[str], new: str) -> str:
    try:
        return match.expand(new)
    except (re.error, IndexError) as error:
        raise SettingsError(f"{new!r} cannot be filled in: {error}") from error


def _forms(syntax: str | Iterable[Form]) -> Iterable[Form]:
    if not isinstance(syntax, str):
        return syntax
    try:
        forms = tuple(SYNTAXES.get(syntax))
        if not all(isinstance(form, InlineForm | BlockForm) for form in forms):
            raise TypeError("it is no list of forms")
        parse("", forms)
    except MarkdownError as error:
        warnings.warn(f"{error}; going on without it", stacklevel=4)
        return ()
    except Exception as error:  # whatever is wrong with a foreign plug-in
        why = f"the syntax {syntax!r} cannot be used: {error!r}"
        warnings.warn(f"{why}; going on without it", stacklevel=4)
        return ()
    return forms


def _now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
