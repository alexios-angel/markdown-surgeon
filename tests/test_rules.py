"""The contract of a rule, and what each rule that ships with the package finds."""

from dataclasses import dataclass
from typing import Any

import pytest

from markdown_surgeon import RULES, Finding, Markdown, Rule, SettingsError, check


def findings(source, name, settings=None, path=None):
    doc = Markdown(source)
    doc.path = path
    off = {each: False for each in RULES.names() if each != name}
    return [(each.line, each.message) for each in check(doc, {**off, name: settings or {}})]


def test_every_rule_keeps_the_contract(page):
    assert RULES.names() == ["citations", "length", "links", "unclosed"]
    for name in RULES.names():
        kind = RULES.get(name)
        assert issubclass(kind, Rule)
        doc = Markdown(page)
        found = list(kind().check(doc))
        assert doc.text == page
        for finding in found:
            assert 1 <= finding.line <= page.count("\n") + 1
            assert finding.message
            assert "\n" not in finding.message
            assert finding.severity in ("error", "warning")


def test_a_rule_of_ones_own():
    @dataclass(frozen=True)
    class Shouting(Rule):
        mark: str = "!"

        def check(self, doc):
            for hit in doc.search(self.mark, fixed=True):
                yield Finding(hit.line, f"{self.mark!r} shouts")

    RULES.register("shouting", Shouting)
    try:
        assert findings("One.\n\nTwo!", "shouting") == [(3, "'!' shouts")]
        assert findings("One?", "shouting", {"mark": "?"}) == [(1, "'?' shouts")]
        with pytest.raises(SettingsError, match="'marks' is not known: the keys are mark"):
            findings("One!", "shouting", {"marks": "?"})
        with pytest.raises(SettingsError, match="'mark' must be of type str"):
            findings("One!", "shouting", {"mark": 1})
        assert check(Markdown("One!"), {"shouting": False}) == []
    finally:
        RULES.unregister("shouting")
    assert "shouting" not in RULES.names()


def test_a_rule_that_fails_or_is_missing_does_not_stop_the_others():
    class Broken(Rule):
        def check(self, doc):
            raise KeyError("no tide")

    RULES.register("broken", Broken)
    try:
        found = check(Markdown("```\nopen"), {"nowhere": {}})
    finally:
        RULES.unregister("broken")
    assert [(each.rule, each.message.partition(":")[0]) for each in found] == [
        ("broken", "the rule failed"),
        ("nowhere", "there is no rule 'nowhere'"),
        ("unclosed", "this code block is never closed"),
    ]


class NeedsMore(Rule):
    def __init__(self, more):
        pass

    def check(self, doc):
        return []


class Abstract(Rule):
    pass


class NoFindings(Rule):
    def check(self, doc):
        return ["not a finding"]


class NoLine(Rule):
    def check(self, doc):
        nowhere: Any = "nowhere"
        return [Finding(nowhere, "x")]


@pytest.mark.parametrize(
    "plugin", [NeedsMore, Abstract, NoFindings, NoLine, "no rule at all", None, int]
)
def test_whatever_a_plug_in_is_the_others_still_run(plugin):
    RULES.register("strange", plugin)
    try:
        found = check(Markdown("```\nopen"))
    finally:
        RULES.unregister("strange")
    assert [each.rule for each in found] == ["strange", "unclosed"]
    assert found[0].message.startswith("the rule failed: ")


def test_length():
    source = "# Two words\n\nIt's well-known - `code` $x$ counts.[^1]\n\n[^1]: A note.\n"
    assert findings(source, "length") == []
    assert findings(source, "length", {"min": 7, "max": 7}) == []
    assert findings(source, "length", {"min": 9}) == [(1, "the word count is 7: the least is 9")]
    assert findings(source, "length", {"max": 6}) == [(1, "the word count is 7: the most is 6")]


@pytest.mark.parametrize(
    ("source", "lines"),
    [
        ("```\nx\n```\n\n~~~~ py\n```\n~~~~\n\n    x\n", []),
        ("text\n\n```\nx\n", [3]),
        ("```\nx\n``", [1]),
        ("````\nx\n```\n", [1]),
        ("> ```\n> x\n> ```\n\n> ```\n> x\n", [5]),
        ("- ```\n  x\n  ```\n", []),
        ("::: a\nx\n:::\n", []),
        ("::: a\nx", [1]),
        ("::: a\n\n::: b\nx\n:::\n\ntext\n", [1]),
    ],
)
def test_unclosed(source, lines):
    assert [line for line, _ in findings(source, "unclosed")] == lines


def test_links(tmp_path):
    (tmp_path / "map one.png").touch()
    (tmp_path / "other.md").write_text('# The end\n\n# The end\n\n<a name="here"></a>\n')
    source = (
        "# Tide & time {#top}\n\n# 2. High & dry\n\n"
        "[a](#top) [b](#high-dry) [c](#2-high--dry) [d](#Top) [e](# 'x')\n\n"
        "![a](map%20one.png) ![b](map.png) <img src='gone.png'> [c](gone.txt?x=1)\n\n"
        "[a](other.md#the-end-1) [b](other.md#here) [c](other.md#there) [d](map%20one.png#x)\n\n"
        "[a](https://example.org/x#y) [b](mailto:ada@example.org) [c](/root.md) [d][r]\n\n"
        "[r]: gone.md\n"
    )
    assert findings(source, "links", path=tmp_path / "page.md") == [
        (5, "this page has no heading or anchor #Top"),
        (7, "the picture 'map.png' is not there"),
        (7, "the picture 'gone.png' is not there"),
        (7, "the file 'gone.txt?x=1' is not there"),
        (9, "other.md has no heading or anchor #there"),
        (11, "the file 'gone.md' is not there"),
    ]


ENTRIES = """

# References

Marsh, A. (2024). *Tides*.

Reed, B., & Moss, C. (2023). *Boats*.

World Harbour Board. (2021). *Report*.

van Dyk, H. (2019, May 2). *Sails*.
"""


@pytest.mark.parametrize(
    "citation",
    [
        "(Marsh, 2024)",
        "(see Marsh, 2024, pp. 3-4)",
        "(e.g., Reed & Moss, 2023; Marsh, 2024, 2024)",
        "(Reed and Moss, 2023) Marsh (2024, p. 4)",
        "As Reed et al. (2023) say",
        "Marsh\u2019s (2024) study",
        "In van Dyk (2019)",
        "(van Dyk, 2019)",
        "(World Harbour Board [WHB], 2021) and (WHB, 2021)",
        "(June, 2024) (opened in June, 2024) (2024) (note 3) the bell (2024)",
    ],
)
def test_citations_with_an_entry(citation):
    found = findings(citation + ENTRIES, "citations")
    assert [message for _, message in found if "no entry" in message] == []


def test_citations():
    source = (
        "One (Marsh, 2023).\n\nTwo\n(Old, 1950, as cited in Reed & Moss, 2023), Hill (2020)."
        + ENTRIES
    )
    assert findings(source, "citations") == [
        (1, "Marsh (2023) has no entry under References"),
        (4, "Old (1950) has no entry under References"),
        (4, "Hill (2020) has no entry under References"),
        (8, "Marsh, A. (2024) is cited nowhere"),
        (12, "World Harbour Board. (2021) is cited nowhere"),
        (14, "van Dyk, H. (2019) is cited nowhere"),
    ]


def test_the_list_of_references_has_a_name():
    source = "One (Marsh, 2024).\n\n# Sources\n\nMarsh, A. (2024). *Tides*.\n"
    assert findings(source, "citations", {"heading": "sources"}) == []
    assert findings(source, "citations") == [(1, "there is no section 'References' to look in")]
    assert findings("No citations.", "citations") == []


def test_a_narrative_citation_without_an_entry_is_only_a_warning():
    found = check(Markdown("Hill (2020) says so." + ENTRIES))
    assert found[0].severity == "warning"
