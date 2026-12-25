"""Read Pandoc-style Markdown as a syntax tree, and change it without touching anything else."""

from .changes import Change
from .comments import Comment
from .errors import MarkdownError, SettingsError
from .markdown import Markdown, Section
from .passages import Passage
from .plugins import SYNTAXES, Registry
from .rule import RULES, Finding, Rule, check
from .syntax import BlockForm, Found, InlineForm, pattern
from .tree import OBJECT, Node
from .words import Hit

__all__ = [
    "OBJECT",
    "RULES",
    "SYNTAXES",
    "BlockForm",
    "Change",
    "Comment",
    "Finding",
    "Found",
    "Hit",
    "InlineForm",
    "Markdown",
    "MarkdownError",
    "Node",
    "Passage",
    "Registry",
    "Rule",
    "Section",
    "SettingsError",
    "check",
    "pattern",
]
