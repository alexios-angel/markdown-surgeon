"""Find plug-ins by name: those registered from Python, and those that installed packages bring."""

from __future__ import annotations

from collections.abc import Sequence
from importlib.metadata import entry_points
from typing import Generic, TypeVar

from .errors import MarkdownError
from .syntax import Form

T = TypeVar("T")


class Registry(Generic[T]):
    """The plug-ins of one kind. What ships with this package is found like all others."""

    def __init__(self, kind: str, group: str) -> None:
        self.kind = kind
        self.group = group
        """The entry point group in which a package names its plug-ins."""
        self._registered: dict[str, T] = {}

    def register(self, name: str, plugin: T) -> None:
        """Add a plug-in, or put it in place of the one with this name."""
        self._registered[name] = plugin

    def unregister(self, name: str) -> None:
        """Take a registered plug-in back. One that a package brings counts again."""
        self._registered.pop(name, None)

    def names(self) -> list[str]:
        """Return the names of all plug-ins, sorted."""
        installed = (entry.name for entry in entry_points(group=self.group))
        return sorted({*self._registered, *installed})

    def get(self, name: str) -> T:
        """Return a plug-in. MarkdownError says which one is missing or cannot be loaded."""
        if name in self._registered:
            return self._registered[name]
        for entry in entry_points(group=self.group, name=name):
            try:
                return entry.load()
            except Exception as error:  # whatever the foreign module raises
                raise MarkdownError(
                    f"the {self.kind} {name!r} ({entry.value}) cannot be loaded: {error!r}"
                ) from error
        known = ", ".join(self.names())
        raise MarkdownError(f"there is no {self.kind} {name!r}: the known ones are {known}")


SYNTAXES: Registry[Sequence[Form]] = Registry("syntax", "markdown_surgeon.syntax")
"""Every plug-in is a list of forms."""
