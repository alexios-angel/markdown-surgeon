"""Search and replace in the words a reader sees."""

import pytest

from markdown_surgeon import OBJECT, Markdown, MarkdownError, SettingsError
from markdown_surgeon.reading import Reading, first_difference


@pytest.mark.parametrize(
    ("source", "pattern", "new", "wanted"),
    [
        ("the *big* boat", "big boat", "big ship", "the *big* ship"),
        ("the *big* boat", "big boat", "ship", "the *ship*"),
        ("the *big* boat", "big ", "", "the boat"),
        ("see [the pier](pier.md)", "the pier", "the quay", "see [the quay](pier.md)"),
        (
            "see [the pier](pier.md) now",
            "see the pier",
            "at the pier",
            "at [the pier](pier.md) now",
        ),
        ("tide\nturns", "tide turns", "wind drops", "wind\ndrops"),
        ("- the tide\n  turns", "tide turns", "wind drops", "- the wind\n  drops"),
        ("> the tide\n> turns", "tide turns", "wind drops", "> the wind\n> drops"),
        ("tide\\\nturns", "tide turns", "wind drops", "wind\\\ndrops"),
        (r"it costs \$5 now", r"\$5", "$6", r"it costs \$6 now"),
        ("AT&amp;T", "&", "+", "AT+T"),
        ("AT&none; T", "&none;", "+", "AT+ T"),
        ("Two[^a]\n\n[^a]: Two words.", "Two", "Three", "Three[^a]\n\n[^a]: Three words."),
        ("Tide ^[A high tide.]", "high", "low", "Tide ^[A low tide.]"),
        ("Title\n=====\n", "Title", "Name", "Name\n=====\n"),
    ],
)
def test_markup_stays_around_the_words(source, pattern, new, wanted):
    doc = Markdown(source)
    assert doc.replace(pattern, new) >= 1
    assert doc.text == wanted


@pytest.mark.parametrize(
    "source",
    [
        "`tide` and ``a tide``",
        "    tide\n",
        "\ttide\n",
        "x\n\n\t# tide\n",
        "x\r\r\ttide\r",
        " \ttide\n",
        "```\ntide\n```\n",
        "$tide$ and $$tide = 1$$ hold",
        "$$\ntide\n$$\n",
        "[x](tide.md) ![](tide.png)",
        "<https://example.org/tide> https://example.org/tide",
        "[x][tide]\n\n[tide]: x.md\n",
        "# x {#tide .tide}\n\n[x]{.tide}\n\n::: tide\nx\n:::\n",
        '[Which tide?]{.comment-start id="1"}x[]{.comment-end id="1"}',
        "[tide]{.deletion}",
        "x <!-- tide -->",
        "@tide says [see @tide, p. 3]",
        "---\ntitle: The tide\n---\n",
        r"\begin{tide}" "\nx\n" r"\end{tide}",
        r"\textbf{tide}",
        "-----  ----\ntide   one\n-----  ----\n",
    ],
)
def test_what_is_no_text_is_never_changed(source):
    doc = Markdown(source)
    assert doc.replace("tide", "moon") == 0
    assert doc.text == source


@pytest.mark.parametrize(
    "above",
    [
        "1.   Open the gate.",
        "10.  a",
        "100. a",
        "  1. a",
        "1)   a",
        "a.   a",
        "  a. a",
        "#.   a",
        "(10) a",
        "1. a\n10.  b",
        "i.  a\nii.  b",
        "a.   a\n\n    b",
        ": a",
        "T1\nT2\n\n: a",
        "T1\nT2\n: a",
        "Term\n\n\n: a",
        "Term\n\n  :   a",
        "# H\n\n: a",
        "- a\n\n: b",
        "a. a\n\n: b",
        "> a\n\n: b",
        "---\n\n: a",
        "***\n\n: a",
        "```\nx\n\n```\n\n: a",
        "~~~\nx\n\n~~~\n\n: a",
        "::: x\na\n\n:::\n\n: a",
        "<!--\nx\n\n-->\n\n: a",
        "\\begin{x}\na\n\n\\end{x}\n\n: a",
        "---\na: b\n\n...\n\n: a",
        "x\n\n___\n\n: a",
        "<div>\n\n: a",
        "| a\n\n: a",
        "text\na. a",
        "  a.\ta",
    ],
)
@pytest.mark.parametrize("indent", ["    ", "\t"])
def test_code_below_an_item_or_a_colon_is_never_changed(above, indent):
    doc = Markdown(f"{above}\n\n{indent}make tide\n{indent}# tide\n")
    assert doc.replace("tide", "moon") == 0


@pytest.mark.parametrize(
    ("above", "blanks"),
    [("a. a", 7), ("a.  a", 8), ("a.\ta", 8), ("(@) a", 8), ("T\n: a", 6), ("T\n\n:   a", 8)],
)
def test_code_inside_an_item_is_never_changed(above, blanks):
    for width, hits in ((4, 1), (blanks - 1, 1), (blanks, 0)):
        assert len(Markdown(f"{above}\n\n{' ' * width}tide\n").search("tide")) == hits


@pytest.mark.parametrize(
    "above",
    [
        "a.  a",
        "a.\ta",
        "(1) a",
        "(@)  a",
        "(@good) a",
        "iii.  a\niv. b",
        "**Term**\n\n: a",
        "Term\n: a",
        "Term\n:   a",
        "Term\n: a\n\n    b\n\n: c",
    ],
)
def test_words_below_an_item_can_be_changed(above):
    assert Markdown(f"{above}\n\n    # tide\n").replace("tide", "moon") == 1


@pytest.mark.parametrize(
    "words",
    [
        "2*3*1",
        "1. x",
        "# x",
        "+ y",
        "x_y_z _a_",
        "[b] <c>",
        "&amp;",
        "@d",
        "{#e}",
        "a|b",
        "$5 $6",
        "`",
    ],
)
@pytest.mark.parametrize("source", ["word", "| word |\n|---|\n", "# word", "- word\n  word"])
def test_new_words_read_as_themselves(source, words):
    doc = Markdown(source)
    kinds = [node.type for node in doc.root.walk() if node.type != "text"]
    doc.replace("word", words, fixed=True)
    assert {each.words for each in doc.passages} <= {words, f"{words} {words}"}
    assert [node.type for node in doc.root.walk() if node.type != "text"] == kinds


@pytest.mark.parametrize(
    ("source", "pattern", "new", "why"),
    [
        ("a `code` b", "a . b", "x", "line 1: 'a ... b' cannot be changed: code, math"),
        ("x\n\nThe - dash", "^The ", "", "line 3: 'The ' cannot be changed: the Markdown around"),
    ],
)
def test_an_edit_that_cannot_be_correct_is_refused(source, pattern, new, why):
    doc = Markdown(source)
    with pytest.raises(MarkdownError) as error:
        doc.replace(pattern, new)
    assert str(error.value).startswith(why)
    assert doc.text == source


def test_paragraphs_that_come_or_go_are_noticed():
    one, two = Reading("a"), Reading("a\n\nb")
    assert first_difference(two, one, {}) is two.passages[1]
    assert first_difference(one, two, {}) is one.passages[0]
    assert first_difference(two, Reading("a\n\n\n*b*"), {}) is None


def test_a_group_may_hold_code_as_long_as_it_stays():
    doc = Markdown("a `code` b")
    doc.replace("a (.) b", r"c \1 d")
    assert doc.text == "c `code` d"


def test_a_search_tells_where_the_words_stand():
    source = "# Tide\n\nHigh\n*tide* `x` turns.\n"
    (hit,) = Markdown(source).search("high tide", fixed=True) or Markdown(source).search(
        "High tide"
    )
    assert (hit.line, source[hit.start : hit.end], hit.at) == (3, "High\n*tide", 0)
    assert hit.passage == f"High tide {OBJECT} turns."


def test_fixed_means_plain_words():
    doc = Markdown("a.b axb")
    assert [hit.start for hit in doc.search("a.b", fixed=True)] == [0]
    doc.replace("a.b", r"\1", fixed=True)
    assert [each.words for each in doc.passages] == [r"\1 axb"]


@pytest.mark.parametrize("pattern", ["", "z*", "$", "(?<=t)", "tide|x?"])
def test_a_pattern_that_matches_nothing_is_refused(pattern):
    doc = Markdown("tide")
    with pytest.raises(SettingsError, match="matches a place without words"):
        doc.replace(pattern, "X")
    assert doc.text == "tide"


def test_a_wrong_pattern_is_named():
    with pytest.raises(SettingsError, match=r"'\(' is no regular expression"):
        Markdown("x").search("(")
    with pytest.raises(SettingsError, match="cannot be filled in: invalid group"):
        Markdown("x").replace("x", r"\2")
