"""What the parser makes of Pandoc's Markdown."""

import random
import sys

import pytest

from markdown_surgeon import Markdown, MarkdownError, Node, SettingsError


def test_a_formula_with_words_behind_it_ends_where_it_ends():
    doc = Markdown("$$x = 1$$ holds at noon.\n\nLater.")
    assert [each.words[1:] for each in doc.passages] == [" holds at noon.", "ater."]


def test_a_formula_over_lines_with_words_behind_it_is_part_of_the_paragraph():
    doc = Markdown("$$\nx = 1\n$$ holds.\n")
    assert [each.words[1:] for each in doc.passages] == [" holds."]
    assert Markdown("$$\nx = 1\n$$\n").passages == []


def test_a_shorter_fence_does_not_end_a_code_block_in_a_div():
    (div,) = Markdown("::: a\n````\n```\n:::\n````\nx\n:::\n").root.children
    assert [node.type for node in div.children] == ["code", "paragraph"]


def test_colons_in_a_code_block_do_not_close_a_div():
    source = "::: note\n```\n:::\n```\n\nInside.\n:::\n\nOutside.\n"
    div, outside = Markdown(source).root.children
    assert [node.type for node in div.children] == ["code", "paragraph"]
    assert outside.type == "paragraph"


def test_a_heading_in_a_quote_is_no_section():
    doc = Markdown("# A\n\n> # B\n\ntext\n")
    assert [each.title for each in doc.sections] == ["A"]


def test_every_node_lies_inside_its_parent(page):
    doc = Markdown(page)
    for node in doc.root.walk():
        assert 0 <= node.start <= node.end <= len(page)
        at = node.start
        for child in node.children:
            assert at <= child.start
            assert child.end <= node.end
            at = child.end


@pytest.mark.parametrize(
    "source",
    [
        "- a\n\tthe *tide* turns\n",
        "- a\r\tthe *tide* turns\r",
        "1. a\n\n\tthe *tide* turns\n",
        "> - a\n>\t  the *tide* turns\n",
        "-\ta\n  \tthe *tide* turns\n",
    ],
)
def test_words_behind_a_tab_are_found_where_they_stand(source):
    doc = Markdown(source)
    (hit,) = doc.search("tide")
    assert source[hit.start : hit.end] == "tide"
    doc.replace("tide", "moon")
    assert doc.text == source.replace("tide", "moon")


def test_code_in_a_list_item_ends_where_it_ends():
    source = "-     code\n\n  tide\n\n```\nx\n```\n"
    first, second = Markdown(source).root.walk("code")
    assert source[first.start : first.end] == "     code"
    assert source[second.start : second.end] == "```\nx\n```"


def test_random_texts_give_a_sound_tree_and_an_exact_undo():
    pieces = [
        "tide",
        "*tide*",
        "\n",
        "\n\n",
        "\n\t",
        "  ",
        "- ",
        "> ",
        "1. ",
        "=\n",
        "`d`",
        "~~~\n",
    ]
    pieces += ["\r\n", ": ", "# ", "$x$", "| ", "[", "](a)", "{.x}", "^[", "]", "::: a\n", "\\"]
    choose = random.Random(1)
    for _ in range(1500):
        source = "".join(choose.choice(pieces) for _ in range(choose.randint(1, 10)))
        doc = Markdown(source)
        assert all(0 <= node.start <= node.end <= len(source) for node in doc.root.walk())
        try:
            with doc.tracking(author="Ada"):
                doc.replace("tide", "high water")
            doc.reject()
        except MarkdownError:
            continue  # a refusal is an answer too
        assert doc.text == source


def test_xpath_selects_nodes_and_values():
    doc = Markdown("# A {#a}\n\n## B\n\n[x](u.md) `c`\n")
    (node,) = doc.xpath("//heading[attributes/@id='a']")
    assert isinstance(node, Node)
    assert doc.text[node.start : node.end] == "# A {#a}"
    assert doc.xpath("//heading/@line") == ["1", "3"]
    assert doc.xpath("count(//link[@url='u.md'])") == [1.0]
    assert doc.xpath("//inlineCode[re:test(., '^c$')]")
    with pytest.raises(SettingsError, match="'//' is no XPath"):
        doc.xpath("//")


def test_xpath_copes_with_characters_that_xml_cannot_hold():
    assert Markdown("a\x01b `\x02` [c]{data-x='\x03' 1y=2}").xpath("//inlineCode")


def lines_run(job):
    """Count the lines of this package that run, which a busy computer does not change."""
    count = 0

    def trace(frame, event, _):
        nonlocal count
        if "markdown_surgeon" not in frame.f_code.co_filename:
            return None
        count += event == "line"
        return trace

    before = sys.gettrace()
    sys.settrace(trace)
    try:
        job()
    finally:
        sys.settrace(before)
    return count


def edit_everything(source):
    doc = Markdown(source, syntax=["pandoc"])
    doc.search("boats")
    assert doc.sections is not None
    with doc.tracking(author="Ada"):
        doc.replace("boats wait", "ships sail")
    assert doc.changes
    doc.reject()
    assert doc.text == source


@pytest.mark.parametrize(
    "piece", ["The *boats* wait \\* for `x`. ", "# Tides\n\nThe *boats* wait.\n\n- one\n\n"]
)
def test_the_work_grows_in_step_with_the_length(piece):
    edit_everything(piece)
    short, long = (lines_run(lambda n=n: edit_everything(piece * n)) for n in (50, 200))
    assert long < short * 4.5


@pytest.mark.slow
def test_a_long_paragraph_does_not_take_long():
    edit_everything("The *boats* wait \\* for `x`. " * 4000)  # 112 KB
