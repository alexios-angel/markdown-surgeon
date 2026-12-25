"""The documents tell the truth: their examples run, and nothing is missing from them."""

import argparse
import os
import re
import shutil
import subprocess
import tomllib
from dataclasses import fields
from pathlib import Path

import pytest

import markdown_surgeon
from markdown_surgeon import RULES, SYNTAXES, Markdown, Node, check
from markdown_surgeon.cli import _parser
from markdown_surgeon.settings import Settings, checked

ROOT = Path(__file__).parent.parent
PAGES = [ROOT / "README.md", ROOT / "CONTRIBUTING.md", *sorted((ROOT / "docs").glob("*.md"))]


def blocks(page, *languages):
    """Return the language and the text of each code block."""
    nodes = Markdown.read(ROOT / page).root.walk("code")
    found = [(node.attributes.get("lang", ""), node.value) for node in nodes]
    return [each for each in found if not languages or each[0] in languages]


@pytest.mark.parametrize("page", ["README.md", "docs/extending.md"])
def test_the_examples_run(page, tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    report = tmp_path / "report.md"
    report.write_text("# Results\n\nWe utilise colour. It grew by 4%.\n", encoding="utf-8")
    names, printed = {"__name__": "example"}, ""
    try:
        for language, text in blocks(page, "python", "text"):
            if language == "text":
                assert printed == text
            else:
                exec(compile(text, page, "exec"), names)
                printed = capsys.readouterr().out
    finally:
        RULES.unregister("heading-depth")
    if page == "README.md":
        doc = Markdown.read(report)
        assert [each.about for each in doc.comments] == ["grew by 4%"]
        assert [(each.old, each.new) for each in doc.changes] == [("utilise", "use")]
        assert doc.search("color. It grew by 4%. One more paragraph|One more paragraph.")


@pytest.mark.slow
@pytest.mark.skipif(not shutil.which("uv"), reason="needs uv")
def test_the_example_package_builds_and_is_found(tmp_path):
    whole, settings = (text for _, text in blocks("docs/extending.md", "toml"))
    rule, _, wiki = (text for _, text in blocks("docs/extending.md", "python")[:3])
    package = tmp_path / "my-package"
    (package / "src" / "my_package").mkdir(parents=True)
    (package / "pyproject.toml").write_text(whole, encoding="utf-8")
    code = rule + wiki.partition("doc = ")[0]
    (package / "src" / "my_package" / "__init__.py").write_text(code, encoding="utf-8")
    (tmp_path / "pyproject.toml").write_text(settings, encoding="utf-8")
    (tmp_path / "x.md").write_text("# A\n\n#### B\n\n[[pier]]\n", encoding="utf-8")
    env = {
        **os.environ,
        "UV_TOOL_DIR": str(tmp_path / "tools"),
        "UV_TOOL_BIN_DIR": str(tmp_path / "bin"),
    }
    install = ["uv", "tool", "install", str(ROOT), "--with", str(package)]
    subprocess.run(install, env=env, check=True, capture_output=True, timeout=200)
    for command, wanted in {
        ("check",): "x.md:3: error: 'B' is on level 4 [heading-depth]\n",
        ("xpath", "//wikiLink/@url"): "x.md: pier\n",
    }.items():
        run = [tmp_path / "bin" / "markdown-surgeon", *command, "x.md"]
        done = subprocess.run(run, cwd=tmp_path, capture_output=True, timeout=60, check=False)
        assert done.stdout.decode() == wanted


def test_the_first_example(run, tmp_path):
    ((_, command),) = blocks("README.md", "sh")[:1]
    ((_, diff),) = blocks("README.md", "diff")
    old, new = diff.splitlines(keepends=True)
    (tmp_path / "report.md").write_text(old[1:], encoding="utf-8")
    assert command == "markdown-surgeon replace 'big boats' 'big ships' report.md\n"
    assert run("replace", "big boats", "big ships", "report.md")[0] == 0
    assert (tmp_path / "report.md").read_text(encoding="utf-8") == new[1:]


def test_the_notation_for_comments_and_changes():
    ((_, example),) = blocks("README.md", "markdown")
    doc = Markdown(example)
    assert [(each.author, each.about) for each in doc.comments] == [("Ada", "grew by 4%")]
    assert [(each.old, each.new) for each in doc.changes] == [("utilised", "used")]


def commands(parser, *names):
    """Yield the name and the parser of every subcommand."""
    groups = [each for each in parser._actions if isinstance(each, argparse._SubParsersAction)]
    if not groups:
        yield " ".join(names), parser
    for name, below in (item for group in groups for item in group.choices.items()):
        yield from commands(below, *names, name)


def cells(start):
    """Return the code in the first cell of each row below the heading cell ``start``."""
    doc = Markdown.read(ROOT / "README.md")
    for table in doc.root.walk("table"):
        head, *rows = table.children
        if head.children[0].plain == start:
            return [[part.value for part in row.children[0].walk("inlineCode")] for row in rows]
    raise AssertionError(start)


def test_every_command_is_in_the_readme():
    listed = [re.sub(r" [A-Z\[].*", "", cell[0]) for cell in cells("Command")]
    assert sorted(listed) == sorted(name for name, _ in commands(_parser()))


def test_every_option_is_in_the_readme():
    listed = {words.split()[0] for cell in cells("Option") for words in cell}
    real = {
        option
        for _, parser in commands(_parser())
        for action in parser._actions
        for option in action.option_strings
    }
    assert listed == real - {"-h", "--help"}


def test_every_command_has_the_option_to_print_json_or_to_change_nothing():
    for name, parser in commands(_parser()):
        options = {option for action in parser._actions for option in action.option_strings}
        assert options & {"--json", "--dry-run"}, name


def test_every_rule_and_its_settings_are_in_the_readme():
    assert [cell[0] for cell in cells("Rule")] == ["length", "links", "citations", "unclosed"]
    assert sorted(cell[0] for cell in cells("Rule")) == RULES.names()
    doc = Markdown.read(ROOT / "README.md")
    codes = {node.value for node in doc.root.walk("inlineCode") if isinstance(node, Node)}
    for name in RULES.names():
        assert {each.name for each in fields(RULES.get(name))} <= codes


def test_the_settings_in_the_documents_are_real():
    ((_, example),) = blocks("README.md", "toml")
    table = tomllib.loads(example)["tool"]["markdown-surgeon"]
    assert set(checked(table, Settings, "")) == {each.name for each in fields(Settings)}
    check(Markdown("x"), table["rules"])
    entry_points, settings = blocks("docs/extending.md", "toml")
    assert set(tomllib.loads(entry_points[1])["project"]["entry-points"]) == {
        RULES.group,
        SYNTAXES.group,
    }
    checked(tomllib.loads(settings[1])["tool"]["markdown-surgeon"], Settings, "")


def test_every_public_name_exists_and_has_words():
    for name in markdown_surgeon.__all__:
        thing = getattr(markdown_surgeon, name)
        assert name in ("OBJECT", "RULES", "SYNTAXES") or thing.__doc__


@pytest.mark.parametrize("page", PAGES, ids=lambda path: path.name)
def test_the_documents_keep_the_rules(page):
    settings = {"citations": False}  # the README shows some without entries
    assert check(Markdown.read(page), settings) == []
