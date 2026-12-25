"""Comments and tracked changes, in Pandoc's notation."""

import getpass

import pytest

from markdown_surgeon import Markdown, MarkdownError

WHEN = "2030-01-02T10:00:00Z"
WHO = f'author="Ada" date="{WHEN}"'
IN, OUT = f"{{.insertion {WHO}}}", f"{{.deletion {WHO}}}"
END_IN, END_OUT = f"[]{{.paragraph-insertion {WHO}}}", f"[]{{.paragraph-deletion {WHO}}}"


def add(doc, text, at):
    return doc.add_comment(text, at=at, author="Ada", date=WHEN)


def test_a_comment_stands_around_its_words():
    doc = Markdown("It grew by 4%.")
    assert add(doc, "Says who?", "grew by 4%") == "1"
    assert doc.text == (
        f'It [Says who?]{{.comment-start id="1" {WHO}}}grew by 4%[]{{.comment-end id="1"}}.'
    )
    (comment,) = doc.comments
    assert (comment.author, comment.date, comment.line) == ("Ada", WHEN, 1)
    assert (comment.text, comment.about) == ("Says who?", "grew by 4%")


@pytest.mark.parametrize(
    ("source", "at", "around"),
    [
        ("the *big* boat", "big boat", "*big* boat"),
        ("the *big boat*", "boat", "boat"),
        ("see [the pier](a.md){.x}", "the pier", "[the pier](a.md){.x}"),
        ("it costs \\$5 now", "$5", "\\$5"),
        ("high\ntide", "high tide", "high\ntide"),
        ("# The pier {#p}", "pier", "pier"),
        ("| pier |\n|---|\n", "pier", "pier"),
    ],
)
def test_a_comment_goes_around_the_markup(source, at, around):
    doc = Markdown(source)
    add(doc, "2*3*4 | [x](y) `z`", at)
    assert f'}}{around}[]{{.comment-end id="1"}}' in doc.text
    (comment,) = doc.comments
    assert (comment.text, comment.about) == ("2*3*4 | [x](y) `z`", at)
    doc.edit_comment("1", "Other *words*.")
    assert [each.text for each in doc.comments] == ["Other *words*."]
    doc.remove_comments("1")
    assert doc.text == source


@pytest.mark.parametrize(
    "source",
    [
        '[Is this\nright?]{.comment-start id="1"}It[]{.comment-end id="1"} is.',
        '[Is [this](a.md) right?]{.comment-start id="1"}It[]{.comment-end id="1"} is.',
        '[Is this right?]{.comment-start comment-id="1"}It[]{.comment-end comment-id="1"} is.',
    ],
)
def test_comments_that_others_wrote_are_read(source):
    assert [(each.id, each.about) for each in Markdown(source).comments] == [("1", "It")]


def test_a_comment_over_two_paragraphs():
    doc = Markdown('[Both.]{.comment-start id="7"}One.\n\nTwo[]{.comment-end id="7"} three.')
    assert [each.about for each in doc.comments] == ["One.\nTwo"]
    assert add(doc, "This.", "three") == "8"


@pytest.mark.parametrize(
    ("at", "why"),
    [
        ("pier", "'pier' is not in the text"),
        ("tide", "'tide' stands in 2 places (lines 1, 3): give more words"),
    ],
)
def test_the_words_of_a_comment_stand_in_one_place(at, why):
    with pytest.raises(MarkdownError) as error:
        add(Markdown("The tide.\n\nA tide."), "x", at)
    assert str(error.value) == why


def test_a_comment_that_is_not_there():
    with pytest.raises(MarkdownError, match="there is no comment '3'; the comments are: none"):
        Markdown("x").remove_comments("3")


def test_who_signs(monkeypatch):
    monkeypatch.setattr(getpass, "getuser", lambda: "keeper")
    doc, signed = Markdown("one two"), Markdown("one two", author="Ada")
    doc.add_comment("x", at="one")
    signed.add_comment("x", at="one")
    signed.add_comment("x", at="two", author="Grace")
    assert [each.author for each in doc.comments + signed.comments] == ["keeper", "Ada", "Grace"]


# Tracked changes ----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("source", "pattern", "new", "wanted"),
    [
        ("a big boat", "big", "huge", f"a [big]{OUT}[huge]{IN} boat"),
        ("a big boat", "big ", "", f"a [big ]{OUT}boat"),
        ("a boat", "boat", "boat sank", f"a boat[ sank]{IN}"),
        ("high\ntide", "high tide", "low ebb", f"[high]{OUT}[low]{IN}\n[tide]{OUT}[ebb]{IN}"),
    ],
)
def test_a_tracked_replacement(source, pattern, new, wanted):
    doc = Markdown(source)
    with doc.tracking(author="Ada", date=WHEN):
        doc.replace(pattern, new)
    assert doc.text == wanted
    doc.reject()
    assert doc.text == source


def test_tracking_ends_when_an_error_does():
    doc = Markdown("a `b` c")
    with pytest.raises(MarkdownError), doc.tracking(author="Ada"):
        doc.replace("a . c", "x")
    doc.replace("a", "x")
    assert doc.text == "x `b` c"


@pytest.mark.parametrize(
    ("source", "accepted"),
    [
        ("Two **bo**ats sail.", "Two **ferries** sail."),
        ("Two bo*at*s sail.", "Two ferries sail."),
        ("Two [bo](a.md)ats sail.", "Two [ferries](a.md) sail."),
    ],
)
def test_one_replacement_across_markup_is_one_change(source, accepted):
    for settle, wanted in ((Markdown.accept, accepted), (Markdown.reject, source)):
        doc = Markdown(source)
        with doc.tracking(author="Ada", date=WHEN):
            doc.replace("boats", "ferries")
        assert [(each.old, each.new) for each in doc.changes] == [("boats", "ferries")]
        settle(doc, 1)
        assert doc.text == wanted


@pytest.mark.parametrize(
    "between", [" ", "\n\n", "x", "`x`", "![](a.png)", "\n\n- ", "[]{.paragraph-insertion}\n\n"]
)
def test_changes_with_something_between_them_are_two(between):
    changes = Markdown(f"[a]{OUT}{between}[b]{OUT}").changes
    assert [each.old for each in changes if each.old] == ["a", "b"]


def test_the_end_of_a_paragraph_is_a_change_of_its_own():
    changes = Markdown(f"a{END_IN}[b]{IN}\n\nc").changes
    assert [each.new for each in changes] == ["\N{PILCROW SIGN}", "b"]


def test_neighbours_by_two_people_are_two_changes():
    other = IN.replace("Ada", "Grace")
    changes = Markdown(f"a [big]{OUT}[huge]{other} boat").changes
    assert [(each.author, each.old, each.new) for each in changes] == [
        ("Ada", "big", ""),
        ("Grace", "", "huge"),
    ]


def test_a_change_over_a_line_end_is_listed_on_one_line():
    (change,) = Markdown(f"a[ high\ntide]{OUT} b").changes
    assert change.old == " high tide"


def test_changes_are_listed_and_settled_one_by_one():
    doc = Markdown(f"The [big]{OUT}[huge]{IN} boat[ sank]{IN}.")
    assert [(each.number, each.old, each.new) for each in doc.changes] == [
        (1, "big", "huge"),
        (2, "", " sank"),
    ]
    doc.accept(1)
    assert doc.text == f"The huge boat[ sank]{IN}."
    doc.reject(1)
    assert doc.text == "The huge boat."
    with pytest.raises(MarkdownError, match="there is no change 1: there are 0"):
        doc.accept(1)


@pytest.mark.parametrize(
    ("source", "accepted", "rejected"),
    [
        (f"One.\n\n[Two.]{IN}\n\nThree.\n", "One.\n\nTwo.\n\nThree.\n", "One.\n\nThree.\n"),
        (f"One.\n\n[Two.]{IN}\n", "One.\n\nTwo.\n", "One.\n"),
        (f"- a\n- [b]{IN}\n- c\n", "- a\n- b\n- c\n", "- a\n- c\n"),
        (f"> one\n>\n> [two]{IN}\n>\n> x\n", "> one\n>\n> two\n>\n> x\n", "> one\n>\n> x\n"),
        (f"a *[all]{OUT}* b", "a  b", "a *all* b"),
        (f"One{END_IN}\n\ntwo.\n", "One\n\ntwo.\n", "One two.\n"),
        (f"One{END_OUT}\n\ntwo.\n", "One two.\n", "One\n\ntwo.\n"),
        (f"[a [b]{OUT}[c]{IN} d]{IN} e", "a c d e", " e"),
        (f"| a | [b]{OUT} |\n|---|---|\n", "| a |  |\n|---|---|\n", "| a | b |\n|---|---|\n"),
    ],
)
def test_accept_and_reject(source, accepted, rejected):
    for settle, wanted in ((Markdown.accept, accepted), (Markdown.reject, rejected)):
        doc = Markdown(source)
        settle(doc)
        assert doc.text == wanted


def test_a_change_that_would_make_new_markup_is_refused():
    doc = Markdown(f"[The ]{OUT}- dash")
    with pytest.raises(MarkdownError, match="line 1: accepting this would change how"):
        doc.accept()
    doc.reject()
    assert doc.text == "The - dash"
