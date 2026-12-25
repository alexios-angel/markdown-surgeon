# markdown-surgeon

Search, edit, comment on and check Pandoc Markdown by its structure. It sees the words as a reader
does, whatever markup stands between them, and changes nothing else in the file: not a line end, not
a blank.

```sh
markdown-surgeon replace 'big boats' 'big ships' report.md
```

```diff
-The *big* boats wait for [the tide](tide.md).
+The *big* ships wait for [the tide](tide.md).
```

Plain search and replace cannot find "big boats" there, because a star stands in between.

## Install

You need Python 3.11 or later and [uv](https://docs.astral.sh/uv/). Download this repository, and in its
folder run:

```sh
uv tool install .
```

`pip install .` works too. For `pictures --sheet`, which needs Pillow, install `".[pictures]"` instead.
For your own project, run `uv add PATH`, where `PATH` is this folder.

## Commands

| Command | What it does |
| --- | --- |
| `outline FILE...` | list the headings with line, level and path |
| `show FILE SECTION` | print the source of one section |
| `search PATTERN FILE...` | find words with a regular expression |
| `replace PATTERN NEW FILE...` | replace words; the markup around them stays |
| `xpath PATH FILE...` | select parts of the syntax tree |
| `section replace FILE SECTION` | put new text in place of a section, heading included |
| `section replace-body FILE SECTION` | put new text in place of all below the heading |
| `section insert-before FILE SECTION` | put new text in front of a section |
| `section insert-after FILE SECTION` | put new text behind a section and its subsections |
| `section append FILE SECTION` | put new text at the end of a section, before its first subsection |
| `section delete FILE SECTION` | take a section out, subsections included |
| `section move FILE SECTION` | move a section `--before` or `--after` another one |
| `comments FILE...` | list the comments |
| `comment add FILE TEXT` | comment on the words `--at WORDS` |
| `comment edit FILE ID TEXT` | give a comment another text |
| `comment remove FILE ID...` | take comments out, or `--all` |
| `changes FILE...` | list the tracked changes |
| `track FILE OLD NEW` | replace words as a tracked change |
| `accept FILE [NUMBER...]` | make tracked changes final, all or some |
| `reject FILE [NUMBER...]` | undo tracked changes, all or some |
| `pictures FILE...` | list the pictures, and the picture files that seem unused |
| `check FILE...` | run the rules |

| Option | Of | Meaning |
| --- | --- | --- |
| `--json` | every command that shows something | print JSON |
| `--dry-run` | every command that changes something | print the change as a diff, and write nothing |
| `--fixed` | `search`, `replace` | the pattern is plain words |
| `--with FILE` | `section` | read the new text from a file, not from standard input |
| `--before OTHER`, `--after OTHER` | `section move` | where the section goes |
| `--at WORDS` | `comment add` | the words that the comment is about; they stand in one place only |
| `--author NAME` | `comment add`, `track` | who signs it |
| `--all` | `track`, `comment remove` | every place, every comment |
| `--sheet OUT.jpg` | `pictures` | write one new picture that shows them all |

A **section** is named by its heading (`Limits`), by the headings above it too (`'Results > Limits'`),
or by the number of a line in it.

The exit code is 0 when all went well, 1 when something failed, `search` or `replace` found nothing, or
`check` found an error, and 2 for wrong usage.

### Comments and tracked changes

They are written in the notation that Pandoc exchanges with Word:

```markdown
It [Who says so?]{.comment-start id="1" author="Ada" date="2030-01-02T10:00:00Z"}grew by
4%[]{.comment-end id="1"} and [utilised]{.deletion author="Ada" date="2030-01-02T10:00:00Z"}[used]{.insertion
author="Ada" date="2030-01-02T10:00:00Z"} more.
```

`pandoc report.md -o report.docx` makes real Word comments and changes of them,
and `pandoc report.docx --track-changes=all -o report.md` brings them back.

### Rules

| Rule | What has to hold | Settings |
| --- | --- | --- |
| `length` | the number of words a reader sees, headings, tables and notes included | `min`, `max` |
| `links` | a linked file or picture exists, and `#name` leads to a heading or anchor, in this page or in another Markdown file | |
| `citations` | each `(Marsh, 2024)` has an entry under References, and each entry is cited | `heading` |
| `unclosed` | a code block and a `:::` block have their last line | |

`citations` compares the first author and the year. It knows `(see Marsh & Reed, 2024a, p. 4; Moss, n.d.)`,
`(Old, 1950, as cited in New, 2001)`, `Marsh (2024)` and names shortened in brackets like `[WHB]`. It
does not know numbered or footnote styles, years without a comma as in `(Marsh 2024)`, or entries
without a year in brackets, and it does not see a wrong second author. `Marsh (2024)` without an entry
is only a warning, because `the Paris Agreement (2015)` looks the same.

## Settings

In the nearest `pyproject.toml` above the file that has this table:

```toml
[tool.markdown-surgeon]
author = "Ada"          # who signs comments and changes; the default is your login name on this computer
syntax = ["pandoc"]     # the forms to read besides CommonMark, tables and notes

[tool.markdown-surgeon.rules]
length = { min = 300, max = 500 }
citations = { heading = "Sources" }
unclosed = false        # this switches a rule off
```

## From Python

```python
from markdown_surgeon import Markdown

doc = Markdown.read("report.md")  # or Markdown("# Title ...")
doc.replace(r"\bcolour\b", "color")
doc.section("Results").append("One more paragraph.")
doc.add_comment("Say where this is from.", at="grew by 4%", author="Ada")
with doc.tracking(author="Ada"):
    doc.replace("utilise", "use")
doc.save()
```

An edit that cannot be written correctly raises `MarkdownError`, says why, and changes nothing. The
library itself reads no settings: give it `author=` and `syntax=`.

```python
from markdown_surgeon import Markdown, check

doc = Markdown("# Tides\n\nHigh *tide* is at [noon](#moon).\n")
print([hit.line for hit in doc.search("high tide|High tide")])
print(doc.xpath("//link/@url"))
print([finding.message for finding in check(doc, {"length": {"min": 5}})])
```

```text
[3]
['#moon']
['this page has no heading or anchor #moon']
```

[docs/extending.md](docs/extending.md) shows how to add a rule, or a form such as `[[wiki links]]`.

## Good to know

- Files must be UTF-8.
- Code, formulas, addresses, raw HTML and TeX, attributes, comments and deleted words are never
  searched or changed.
- Tables drawn with dashes or plus signs are left alone, because another word would move their columns.
  Tables with `|` can be edited.
- An edit is refused where it cannot be right: words that go into code, or a change that would turn the
  text behind it into a list.
- A replacement is plain words. Its stars and brackets are escaped, so that they read as they are.
- The edit of a section cannot be tracked, because the notation marks words inside a paragraph.
- `@name` reads as one of Pandoc's citations, so a name written like that is not found.
- Whoever gets the file can read who signed a comment or a change. When you name nobody, that is your
  login name on this computer. Set `author` in the settings, or give `--author`.
- Another heading has another `#name`, so links to it break. `check` finds them.
  Of two headings with the same title, the first one gets the plain `#name`. After a move that can be
  the other one, and `check` cannot see it.
- The edit of a section is refused when it would change what a `[link][name]` or a note `[^name]` leads
  to, in another section or in one that you move.
- A command on a page of 20 KB takes well under a second. 1 MB took 3 seconds to
  read and 9 to change 7,000 words in it as tracked changes.
- Saving puts a new file in the place of the old one. A hard link to the old file keeps the old text.
- Pandoc and CommonMark can disagree about a list in a list, and there this program follows CommonMark.
  Below `* a`, a blank line and `10. tide` with two blanks in front, `tide` with six blanks in front is code for
  Pandoc and text for CommonMark, so it can be changed.
- `pictures` deletes nothing. What it calls unused is a guess: the name of the file stands in no file of
  the project, which is the nearest folder above with a `.git` or a `pyproject.toml`. Without a project
  it searches the page's folder, all below it, and the files right above it. It says where it searched
  and how many files it could not read. It passes over `.git`, `.venv` and `node_modules`.
- `pictures` looks at the pictures in `images`, `media` and `<page>_files` beside a page and in the
  folders below it that the page shows pictures from. The name without its ending counts too, behind a
  `/`, a bracket, a quote or `=`, as in `{map}` and `images/map`. A name that a program puts together
  is not found.
- To convert between formats, or to change a document by its tree and write it all anew, take
  [Pandoc](https://pandoc.org) and its filters. This program is for changes that leave the rest alone.

## Develop

[CONTRIBUTING.md](CONTRIBUTING.md) says how, and [docs/architecture.md](docs/architecture.md) how the
parts fit.

## License

[MIT](LICENSE)
