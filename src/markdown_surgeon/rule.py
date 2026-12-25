"""The contract for a rule, and the check that runs the rules over a document."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass, replace
from typing import Any, Literal

from .errors import MarkdownError, SettingsError
from .markdown import Markdown
from .plugins import Registry
from .settings import checked


@dataclass(frozen=True)
class Finding:
    """What a rule has found: an ``error`` is broken, a ``warning`` only deserves a look."""

    line: int
    message: str
    severity: Literal["error", "warning"] = "error"
    rule: str = ""
    """The name of the rule. The check fills it in."""


@dataclass(frozen=True)
class Rule(ABC):
    """Something that has to hold for a document.

    A subclass is a frozen dataclass too. Its fields are the rule's settings, each with a default,
    and a value from a settings file must be of the same type as that default.
    """

    @abstractmethod
    def check(self, doc: Markdown) -> Iterable[Finding]:
        """Return what is wrong with the document, or nothing. It must not change the document.

        Whatever it raises becomes a finding that names the rule, and the other rules still run.
        """


RULES: Registry[type[Rule]] = Registry("rule", "markdown_surgeon.rules")
"""Every plug-in is a subclass of Rule."""


def check(doc: Markdown, settings: Mapping[str, Any] | None = None) -> list[Finding]:
    """Run every rule and return what they find, in the order of the lines.

    ``settings`` holds a table for each rule that needs one, or false to switch the rule off.
    SettingsError tells what is wrong with a table.
    """
    settings = settings or {}
    names = sorted({*RULES.names(), *settings})
    found = [
        finding
        for name in names
        if settings.get(name) is not False
        for finding in _run(doc, name, settings.get(name, {}))
    ]
    return sorted(found, key=lambda finding: finding.line)


def _run(doc: Markdown, name: str, table: Any) -> Iterator[Finding]:
    try:
        kind = RULES.get(name)
    except MarkdownError as error:
        yield Finding(1, str(error), rule=name)
        return
    try:
        rule = kind(**checked(table, kind, f"the settings of the rule {name!r}"))
        yield from (replace(each, rule=name, line=int(each.line)) for each in rule.check(doc))
    except SettingsError:
        raise
    except Exception as error:  # whatever the foreign rule raises
        yield Finding(1, f"the rule failed: {error!r}", rule=name)
