"""Finding a section, and every edit of one."""

import pytest

from markdown_surgeon import Markdown, MarkdownError

SOURCE = """\
# Tides

Intro.

## Results {#r}

One.

### Limits

Two.

## Method

::: {.box}
### Note

Inside.
:::

Three.

Last
====

End.
"""


@pytest.fixture
def doc():
    return Markdown(SOURCE)


def test_the_outline(doc):
    assert [(each.line, each.depth, " > ".join(each.path)) for each in doc.sections] == [
        (1, 1, "Tides"),
        (5, 2, "Tides > Results"),
        (9, 3, "Tides > Results > Limits"),
        (13, 2, "Tides > Method"),
        (16, 3, "Tides > Method > Note"),
        (23, 1, "Last"),
    ]


@pytest.mark.parametrize("name", ["Limits", "limits", "Results > Limits", "10", "tides>results"])
def test_a_section_has_several_names(doc, name):
    if ">" in name and " > " not in name:
        with pytest.raises(MarkdownError, match="there is no section"):
            doc.section(name)
    else:
        assert doc.section(name).text == "### Limits\n\nTwo."


@pytest.mark.parametrize(
    ("name", "why"),
    [
        ("Metod", "there is no section 'Metod': is it 'Method'?"),
        ("999", "line 999 is in no section"),
        ("Twice", "'Twice' names 2 sections: A > Twice (line 3), B > Twice (line 7)"),
    ],
)
def test_a_name_that_does_not_fit_gets_help(name, why):
    source = SOURCE if name != "Twice" else "# A\n\n## Twice\n\n# B\n\n## Twice\n"
    with pytest.raises(MarkdownError) as error:
        Markdown(source).section(name)
    assert str(error.value).startswith(why)


@pytest.mark.parametrize(
    ("name", "action", "old", "new"),
    [
        ("Results", "append", "One.\n", "One.\n\nNEW\n"),
        ("Results", "insert_before", "## Results", "NEW\n\n## Results"),
        ("Results", "insert_after", "Two.\n", "Two.\n\nNEW\n"),
        ("Limits", "replace", "### Limits\n\nTwo.\n", "NEW\n"),
        ("Results", "replace_body", "One.\n\n### Limits\n\nTwo.\n", "NEW\n"),
        ("Last", "replace_body", "End.\n", "NEW\n"),
        ("Note", "append", "Inside.\n", "Inside.\n\nNEW\n"),
        ("Last", "append", "End.\n", "End.\n\nNEW\n"),
    ],
)
def test_new_text_goes_in_and_all_else_stays(doc, name, action, old, new):
    getattr(doc.section(name), action)("\nNEW\n\n")
    assert SOURCE.count(old) == 1
    assert doc.text == SOURCE.replace(old, new)


def test_a_section_goes(doc):
    doc.section("Results").delete()
    assert doc.text == SOURCE.replace("## Results {#r}\n\nOne.\n\n### Limits\n\nTwo.\n\n", "")
    doc.section("Last").delete()
    assert doc.text.endswith("Three.\n")


def test_a_section_moves_with_its_subsections(doc):
    doc.section("Results").move_after(doc.section("Method"))
    assert [each.title for each in doc.sections] == [
        "Tides", "Method", "Note", "Results", "Limits", "Last",
    ]  # fmt: skip
    with pytest.raises(MarkdownError, match="'Results' cannot move into itself"):
        doc.section("Results").move_before(doc.section("Limits"))


def test_a_section_follows_its_heading(doc):
    limits, method = doc.section("Limits"), doc.section("Method")
    limits.append("More.")
    method.append("More.")
    assert (method.line, method.depth, method.title) == (15, 2, "Method")
    method.delete()
    with pytest.raises(MarkdownError, match="the section 'Tides > Method' is gone"):
        method.append("Even more.")


@pytest.mark.parametrize("new", ["```\nopen", "::: x\nopen", "<!-- open", "$$\nx\n\n~~~"])
def test_an_open_block_is_refused(doc, new):
    with pytest.raises(MarkdownError, match="leaves a block open"):
        doc.section("Results").append(new)
    assert doc.text == SOURCE


def test_a_line_that_only_looks_like_the_end_of_a_block_stays_apart():
    doc = Markdown("# A\n\ntext\n\n:::\n# B\n")
    doc.section("B").insert_before("NEW")
    assert doc.text == "# A\n\ntext\n\n:::\n\nNEW\n\n# B\n"
    doc = Markdown("x\n\n:::\ntide\n---\n")  # a heading over two lines
    doc.section("3").insert_before("NEW")
    assert doc.text == "x\n\nNEW\n\n:::\ntide\n---\n"


def test_no_text_is_refused(doc):
    with pytest.raises(MarkdownError, match="the new text is empty"):
        doc.section("Results").append(" \n\n")


def test_a_section_edit_cannot_be_tracked(doc):
    with doc.tracking(author="Ada"), pytest.raises(MarkdownError, match="cannot be tracked"):
        doc.section("Results").delete()
    assert doc.text == SOURCE


NESTED = "# A\n\na\n\n## A1\n\na1\n\n## A2\n\na2\n\n# B\n\nb\n"


@pytest.mark.parametrize(
    ("name", "side", "other"),
    [
        ("A2", "move_after", "A"),
        ("A2", "move_after", "A1"),
        ("A1", "move_before", "A2"),
        ("B", "move_after", "A"),
        ("B", "move_after", "A2"),
        ("A", "move_before", "B"),
    ],
)
def test_a_section_that_stands_there_already_stays(name, side, other):
    doc = Markdown(NESTED)
    getattr(doc.section(name), side)(doc.section(other))
    assert doc.text == NESTED


@pytest.mark.parametrize("side", ["move_before", "move_after"])
@pytest.mark.parametrize("other", ["A", "A1"])
def test_a_section_cannot_move_into_itself(side, other):
    doc = Markdown(NESTED)
    with pytest.raises(MarkdownError, match="'A' cannot move into itself"):
        getattr(doc.section("A"), side)(doc.section(other))


def test_every_move_keeps_every_word():
    names = ["A", "A1", "A2", "B"]
    for name, other in ((a, b) for a in names for b in names if a != b):
        for side in ("move_before", "move_after"):
            doc = Markdown(NESTED)
            if name == "A" and other != "B":
                continue
            getattr(doc.section(name), side)(doc.section(other))
            assert sorted(doc.text.split()) == sorted(NESTED.split())
            assert sorted(each.title for each in doc.sections) == names
            titles = [each.title for each in doc.sections]
            assert (titles.index(name) < titles.index(other)) == (side == "move_before") or (
                other == "A"
            )


SHARED = (
    "# A\n\nSee [the pier][r] and this.[^n]\n\n# B\n\nb\n\n[r]: pier.md\n\n# C\n\n[^n]: A note.\n"
)


@pytest.mark.parametrize(
    ("name", "edit"),
    [
        ("B", lambda section: section.delete()),
        ("C", lambda section: section.delete()),
        ("B", lambda section: section.replace("# New")),
        ("B", lambda section: section.replace_body("[r]: other.md")),
        ("A", lambda section: section.insert_before("[r]: other.md")),
    ],
)
def test_an_edit_that_changes_an_address_or_a_note_elsewhere_is_refused(name, edit):
    doc = Markdown(SHARED)
    with pytest.raises(
        MarkdownError, match=r"line 3 would then read differently: a \[name\], a note or"
    ):
        edit(doc.section(name))
    assert doc.text == SHARED


def test_an_edit_that_brings_the_address_along_is_fine():
    doc = Markdown(SHARED)
    doc.section("B").replace("# New\n\n[r]: pier.md")
    doc.section("C").move_before(doc.section("A"))
    doc.section("A").delete()
    assert [each.title for each in doc.sections] == ["C", "New"]


@pytest.mark.parametrize(
    "source",
    [
        "# A\n\n[r]: http://one\n\n# B\n\n[x][r]\n\n[r]: http://two\n",
        "# A\n\n[^n]: One.\n\n# B\n\nx[^n]\n\n[^n]: Two.\n",
        "# A\n\n[x][r]\n\n[r]: http://one\n\n# B\n\n[r]: http://two\n",
        "# A\n\nx[^n]\n\n[^n]: One.\n\n# B\n\n[^n]: Two.\n",
    ],
)
def test_a_move_that_gives_a_name_another_meaning_is_refused(source):
    doc = Markdown(source)
    with pytest.raises(MarkdownError, match="would then read differently"):
        doc.section("B").move_before(doc.section("A"))
    assert doc.text == source


@pytest.mark.parametrize("last", ["    code", "<div>\nx\n</div>", "```\nx\n```", "| a |\n|---|"])
def test_a_last_section_without_a_line_end_can_move(last):
    doc = Markdown(f"# A\n\na\n\n# B\n\n{last}")
    doc.section("B").move_before(doc.section("A"))
    assert doc.text == f"# B\n\n{last}\n\n# A\n\na"


def test_the_words_of_a_note_for_another_section_can_be_changed():
    doc = Markdown(SHARED)
    doc.section("C").replace_body("[^n]: A better note.")
    assert "[^n]: A better note.\n" in doc.text


def test_a_second_note_with_the_name_of_another_is_refused():
    doc = Markdown(SHARED)
    with pytest.raises(MarkdownError, match="line 3 would then read differently"):
        doc.section("B").append("[^n]: Another note.")


def test_new_text_that_gives_a_name_a_meaning_is_refused():
    doc = Markdown("# A\n\nSee [r].\n\n# B\n\nb\n")
    with pytest.raises(MarkdownError) as error:
        doc.section("B").append("[r]: pier.md")
    assert str(error.value) == (
        "line 3 would then read differently: "
        "a [name], a note or a line there would get another meaning"
    )
