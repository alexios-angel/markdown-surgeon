"""``{#id .class key="value"}`` reads as Pandoc reads it."""

import json
import shutil
import subprocess

import pytest

from markdown_surgeon import attributes

CASES = {
    "{#pier .wide .tall depth=5}": {"id": "pier", "class": "wide tall", "depth": "5"},
    "{#a #b k=1 k=2}": {"id": "b", "k": "1"},
    "{.a.b}": {"class": "a.b"},
    "{-}": {"class": "unnumbered"},
    "{k='it is \"x\"'}": {"k": 'it is "x"'},
    r'{k="a \"b\" \\ c"}': {"k": 'a "b" \\ c'},
    '{k="a &amp; b"}': {"k": "a & b"},
    '{k="}"}': {"k": "}"},
    '{k="a\nb"}': {"k": "a b"},
    '{k=""}': {"k": ""},
    "{k=}": {"k": ""},
    "{ #a\n .b }": {"id": "a", "class": "b"},
    "{plain .c}": None,
    "{.1a}": None,
    "{k=1": None,
}


@pytest.mark.parametrize("source", CASES)
def test_reading(source):
    found = attributes.read(f"[x]{source} y", 3)
    assert found == (None if CASES[source] is None else (CASES[source], 3 + len(source)))


@pytest.mark.parametrize("value", ["it's", 'a "b"', "a \\ b", "a|b", "&amp;", "}", "", "é"])
def test_writing(value):
    named = {"id": "1", "class": "a b", "k": value}
    written = attributes.write(named)
    assert attributes.read(written, 0) == (named, len(written))


@pytest.mark.slow
@pytest.mark.skipif(not shutil.which("pandoc"), reason="needs Pandoc")
@pytest.mark.parametrize("source", CASES)
def test_pandoc_agrees(source):
    command = ["pandoc", "-f", "markdown", "-t", "json"]
    read = subprocess.run(
        command, input=f"[x]{source} y", capture_output=True, check=True, timeout=100, text=True
    )
    first = json.loads(read.stdout)["blocks"][0]["c"][0]
    wanted = CASES[source]
    if wanted is None:
        assert first["t"] != "Span"
        return
    name, classes, pairs = first["c"][0]
    pairs = dict(reversed(pairs))  # Pandoc keeps both, and looks the first one up
    theirs = {"id": name, "class": " ".join(classes), **pairs}
    assert {key: value for key, value in theirs.items() if value or key in wanted} == wanted
