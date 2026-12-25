"""The contract of a syntax plug-in, and how plug-ins are found."""

from importlib.metadata import EntryPoint
from typing import Any

import pytest

from markdown_surgeon import (
    RULES,
    SYNTAXES,
    BlockForm,
    Found,
    InlineForm,
    Markdown,
    MarkdownError,
    pattern,
    plugins,
)

WIKI = (
    InlineForm("wikiLink", "[", pattern(r"\[\[(?P<url>[^\]|]+)(\|(?P<words>[^\]]+))?\]\]")),
    BlockForm(
        "banner", "!!!", lambda lines, start: Found(start + 1, value=lines[start][3:].strip())
    ),
)


@pytest.mark.parametrize("syntax", [("pandoc",), (WIKI,), ("pandoc", WIKI)])
def test_every_form_keeps_the_contract(page, syntax):
    source = f"{page}\n\n!!! Look\n\n[[tide|boats]] and [[pier]]\n"
    doc = Markdown(source, syntax=syntax)
    for form in SYNTAXES.get("pandoc") if syntax == ("pandoc",) else WIKI:
        assert isinstance(form, InlineForm | BlockForm)
        for at in range(len(source)) if isinstance(form, InlineForm) else ():
            found = form.read(source, at) if source[at] == form.opener else None
            assert found is None or at < found.end <= len(source)
    assert "".join(doc.text) == source
    doc.replace("zzz", "")
    assert doc.text == source


def test_a_form_of_ones_own():
    doc = Markdown(
        "!!! Mind the tide\nSee [[tide]] and [[pier|the pier]].\n", syntax=["pandoc", WIKI]
    )
    assert doc.xpath("//wikiLink/@url") == ["tide", "pier"]
    assert [node.value for node in doc.root.walk("banner")] == ["Mind the tide"]
    assert doc.replace("tide|pier", "x") == 1
    assert doc.text == "!!! Mind the tide\nSee [[tide]] and [[pier|the x]].\n"


def test_without_pandocs_forms_its_marks_are_plain_words():
    assert Markdown("$x$ [y]{.z}", syntax=()).search(r"\$x\$ \[y\]")


def test_a_form_that_fails_is_named_and_the_others_still_read():
    def broken(text, start):
        raise IndexError("no tide")

    doc = Markdown("^x^ [y]{.z}", syntax=[[InlineForm("bad", "^", broken)], "pandoc"])
    with pytest.warns(UserWarning, match="the syntax form 'bad' failed"):
        assert doc.xpath("//span/@class") == ["z"]


def test_a_form_that_ends_outside_of_the_text_is_named():
    endless = InlineForm("endless", "^", lambda text, start: Found(len(text) + 1))
    with pytest.warns(UserWarning, match="the syntax form 'endless' failed: .*it ends at 4"):
        assert Markdown("^x^", syntax=[[endless]]).passages


def test_a_missing_plug_in_is_named_and_the_others_still_read():
    with pytest.warns(UserWarning, match="there is no syntax 'nowhere': the known ones are pandoc"):
        doc = Markdown("[y]{.z}", syntax=["nowhere", "pandoc"])
    assert doc.xpath("//span/@class") == ["z"]


def test_an_installed_plug_in_that_cannot_be_loaded_is_named(monkeypatch):
    broken = EntryPoint("wiki", "no_such_module:FORMS", SYNTAXES.group)
    monkeypatch.setattr(plugins, "entry_points", lambda **_: [broken])
    with pytest.raises(
        MarkdownError, match=r"the syntax 'wiki' \(no_such_module:FORMS\) cannot be"
    ):
        SYNTAXES.get("wiki")


def test_a_registered_plug_in_comes_before_an_installed_one():
    shipped = RULES.get("length")
    RULES.register("length", RULES.get("links"))
    try:
        assert RULES.get("length") is RULES.get("links")
    finally:
        RULES.unregister("length")
    assert RULES.get("length") is shipped


@pytest.mark.parametrize(
    "plugin", [None, 5, "text", [None], [BlockForm("bad", "(", lambda lines, start: None)]]
)
def test_a_named_plug_in_that_is_no_list_of_forms_is_left_out(plugin):
    SYNTAXES.register("strange", plugin)
    try:
        with pytest.warns(UserWarning, match="the syntax 'strange' cannot be used: .* without it"):
            doc = Markdown("[y]{.z}", syntax=["strange", "pandoc"])
    finally:
        SYNTAXES.unregister("strange")
    assert doc.xpath("//span/@class") == ["z"]


@pytest.mark.parametrize(
    "found",
    ["words", Found(1, inside=(0, 9)), Found(1, inside=(1, 0)), Found(0), Found(9)],
)
def test_a_block_form_that_finds_nonsense_is_named(found):
    form = BlockForm("bad", "!", lambda lines, start: found)
    with pytest.warns(UserWarning, match="the syntax form 'bad' failed"):
        assert [each.words for each in Markdown("! x", syntax=[[form]]).passages] == ["! x"]


def test_attributes_of_any_type_become_words():
    numbers: Any = {"at": 5}
    form = InlineForm("tide", "!", lambda text, start: Found(start + 1, attributes=numbers))
    assert Markdown("a !", syntax=[[form]]).xpath("//tide/@at") == ["5"]
