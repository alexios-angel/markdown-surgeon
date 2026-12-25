"""Pandoc reads what this package writes. Run with ``uv run pytest -m slow``."""

import shutil
import subprocess

import pytest

from markdown_surgeon import Markdown
from markdown_surgeon.targets import anchors

pytestmark = [
    pytest.mark.slow,
    pytest.mark.skipif(not shutil.which("pandoc"), reason="needs Pandoc"),
]
WHEN = "2030-01-02T10:00:00Z"


def pandoc(data, *options):
    return subprocess.run(
        ["pandoc", *options], input=data, capture_output=True, check=True, timeout=100
    ).stdout


def through_word(source):
    word = pandoc(source.encode(), "-f", "markdown", "-t", "docx", "-o", "-")
    kind = "markdown-simple_tables-multiline_tables-grid_tables"  # with bars, which can be edited
    return pandoc(word, "-f", "docx", "-t", kind, "--track-changes=all").decode()


def test_comments_and_changes_go_to_word_and_back():
    doc = Markdown(
        "# Tide tables\n\nIt grew by 4% in *early spring*, as [the log](a.md) says.\n\n"
        "- The boats\n  leave at noon.\n\n| Pier | Depth |\n|---|---|\n| North | 5 m |\n"
    )
    for at, text in {
        "4%": 'Says "who"? \\ 2*3*4 [x]',
        "early spring": "When?",
        "North": "a | b",
    }.items():
        doc.add_comment(text, at=at, author="Ada & Co", date=WHEN)
    with doc.tracking(author='Grace "G"', date=WHEN):
        doc.replace("tables", "charts")
        doc.replace("boats leave", "ships sail")
        doc.replace(" says", "")
        doc.replace("5 m", "6*7 m")
    back = Markdown(through_word(doc.text))
    assert len(back.comments) == 3
    assert [each.old + ">" + each.new for each in back.changes] == [
        "tables>charts", " says>", "boats>ships", "leave>sail", "5>6*7",
    ]  # fmt: skip
    for ours, theirs in ((doc.comments, back.comments), (doc.changes, back.changes)):
        assert [(each.author, each.date) for each in ours] == [
            (each.author, each.date) for each in theirs
        ]
    assert [(c.text, c.about) for c in back.comments] == [(c.text, c.about) for c in doc.comments]


@pytest.mark.parametrize("settle", [Markdown.accept, Markdown.reject])
def test_a_settled_page_reads_as_pandoc_settles_it(settle):
    who = f'author="Ada" date="{WHEN}"'
    source = (
        f"The [big]{{.deletion {who}}}[huge]{{.insertion {who}}} boat.\n\n"
        f"[Gone.]{{.deletion {who}}}\n\nHalf[]{{.paragraph-insertion {who}}}\n\nand half.\n"
    )
    doc = Markdown(source)
    settle(doc)
    word = pandoc(source.encode(), "-f", "markdown", "-t", "docx", "-o", "-")
    settled = pandoc(word, "-f", "docx", "-t", "plain", f"--track-changes={settle.__name__}")
    ours = pandoc(doc.text.encode(), "-f", "markdown", "-t", "plain")
    assert ours.split() == settled.split()


@pytest.mark.parametrize("source", ["word", "a word here", "| word |\n|------|\n| x |\n", "# word"])
def test_new_words_read_as_themselves(source):
    for words in ("2*3*1", "1. x", "# x", "x_y_z _a_", "[b] <c>", "&amp;", "{#e}", "a|b", "$5 $6"):
        doc = Markdown(source)
        doc.replace("word", words, fixed=True)
        plain = pandoc(doc.text.encode(), "-f", "markdown", "-t", "plain", "--wrap=none").decode()
        assert words in plain


def test_pandoc_sees_the_same_ids():
    source = (
        "# Tide & time\n\n# 2. High, dry\n\n# Tide & time\n\n# *Low* `code`\n\n# 5\n\n# A {#b}\n"
    )
    html = pandoc(source.encode(), "-f", "markdown", "-t", "html").decode()
    theirs = anchors(Markdown(html))
    assert len(theirs) == 6
    assert theirs <= anchors(Markdown(source))
