# Adding your own

Two things can be added: a **rule**, which finds something in a document, and a **syntax**, which
teaches the parser a form it does not know. The ones that ship with the package are found in the
same way as yours.

## A rule

A rule is a frozen dataclass. Its fields are its settings, each with a default. `check` gets the
document and yields findings.

```python
from collections.abc import Iterator
from dataclasses import dataclass

from markdown_surgeon import Finding, Markdown, Rule


@dataclass(frozen=True)
class HeadingDepth(Rule):
    """Headings are not too deep."""

    deepest: int = 3

    def check(self, doc: Markdown) -> Iterator[Finding]:
        """Find headings below the deepest level."""
        for section in doc.sections:
            if section.depth > self.deepest:
                yield Finding(section.line, f"{section.title!r} is on level {section.depth}")
```

Use it from Python. `register` also puts a rule in place of the one with the same name, and
`unregister` takes it back.

```python
from markdown_surgeon import RULES, check

RULES.register("heading-depth", HeadingDepth)
doc = Markdown("# Tides\n\n#### Moon\n")
for finding in check(doc, {"heading-depth": {"deepest": 2}}):
    print(finding.line, finding.message, finding.rule)
```

```text
3 'Moon' is on level 4 heading-depth
```

What a rule may rely on:

- `doc.root.walk("link", "image")` yields nodes of these types, `doc.passages` holds the words of each
  paragraph, `doc.sections` the headings, and `doc.line(node.start)` turns a place into a line.
- The settings are checked before `check` runs: an unknown name or a value of another type than the
  default is reported to the user.
- A finding is an `error`, which makes the command end with 1, or a `warning`, which does not:
  `Finding(line, message, "warning")`.
- An exception becomes a finding that names the rule. The other rules still run.
- A rule must not change the document.

## A syntax

A syntax is a list of forms. Most forms inside a line need one regular expression:

```python
from markdown_surgeon import InlineForm, Markdown, pattern

WIKI_LINKS = [
    InlineForm(
        "wikiLink",  # the type of the node
        "[",  # the character it starts with
        pattern(r"\[\[(?P<url>[^\]|]+)(\|(?P<words>[^\]]+))?\]\]"),
    )
]

doc = Markdown("See [[pier|the pier]] and [[tide]].", syntax=["pandoc", WIKI_LINKS])
doc.replace("pier", "quay")
print(doc.text)
print(doc.xpath("//wikiLink/@url"))
```

```text
See [[pier|the quay]] and [[tide]].
['pier', 'tide']
```

The group `words` is Markdown again, so it can be searched and edited. The group `value` is text that
is no Markdown. Every other named group becomes an attribute of the node. Without `words`, no edit
touches the form.

A form of whole lines, or one that a regular expression cannot read, has a function of its own. It
returns `Found`, or `None` when this is not its form:

```python
from collections.abc import Sequence

from markdown_surgeon import BlockForm, Found


def banner(lines: Sequence[str], start: int) -> Found | None:
    """Read ``!!! Words`` on a line of its own."""
    words = lines[start].strip().removeprefix("!!!").strip()
    return Found(start + 1, value=words) if words else None


BANNERS = [BlockForm("banner", "!!!", banner)]

doc = Markdown("!!! Mind the tide\n\nText.\n", syntax=["pandoc", BANNERS])
print(doc.xpath("//banner/text()"))
```

```text
['Mind the tide']
```

- The forms are asked in the order of the list, and the first one that fits is taken. A form that
  comes before `"pandoc"` can take a mark away from Pandoc.
- For a block, `start`, `end` and `inside` count lines. For a form inside a line they count characters.
- `Found.reads` says what a reader sees there, when that is not the words inside: `""` for nothing.
- A form that raises is named in a warning, and the text reads as if the form were not there.

`SYNTAXES.register("wiki-links", WIKI_LINKS)` gives it a name for `syntax=["pandoc", "wiki-links"]`.

## As a package

The command finds plug-ins in installed packages through entry points. A package of your own is a
folder with two files:

```
my-package/
  pyproject.toml
  src/my_package/__init__.py
```

This is the whole `pyproject.toml`:

```toml
[project]
name = "my-package"
version = "0.1.0"
requires-python = ">=3.11"
dependencies = ["markdown-surgeon"]

[project.entry-points."markdown_surgeon.rules"]
heading-depth = "my_package:HeadingDepth"

[project.entry-points."markdown_surgeon.syntax"]
wiki-links = "my_package:WIKI_LINKS"

[build-system]
requires = ["uv_build>=0.12,<0.13"]
build-backend = "uv_build"
```

`src/my_package/__init__.py` holds the code from above: the class `HeadingDepth` and the list
`WIKI_LINKS`, each with its imports. Then install the command together with your package, from the
folder in which both lie:

```sh
uv tool install ./markdown-surgeon --with ./my-package
```

Add `--reinstall` after you have changed your package.

Every installed rule runs. A syntax is used when the project of the document names it:

```toml
[tool.markdown-surgeon]
syntax = ["pandoc", "wiki-links"]

[tool.markdown-surgeon.rules]
heading-depth = { deepest = 2 }
```

A plug-in that is missing or cannot be loaded is named in one line, and everything else goes on.

## Hold it to the contract

`tests/test_rules.py` and `tests/test_syntax.py` hold what ships here and the examples of this page
to the contract. The heart of it, for a syntax of your own:

```python
source = "Text [[tide]] text.\n"
doc = Markdown(source, syntax=["pandoc", WIKI_LINKS])
doc.replace("nothing like this", "x")
assert doc.text == source
```
