"""What several test files use."""

import io
import sys

import pytest

from markdown_surgeon.cli import main


@pytest.fixture
def run(tmp_path, monkeypatch, capsys):
    """Run the command in an empty folder. Return its exit code, its output and its messages."""
    monkeypatch.chdir(tmp_path)

    def run_it(*args, stdin=b""):
        monkeypatch.setattr(sys, "stdin", io.TextIOWrapper(io.BytesIO(stdin)))
        try:
            code = main([str(arg) for arg in args])
        except SystemExit as error:  # argparse
            code = error.code
        captured = capsys.readouterr()
        return code, captured.out, captured.err

    return run_it


PAGES = {
    "plain": "# Tides\n\nThe boats wait for the harbour bell.\n",
    "windows": "# Tides\r\n\r\nThe *boats* wait\r\nfor the harbour bell.\r\n\r\n\r\n- one\r\n",
    "no last line end": "Two\tboats wait.  \nThe harbour  sleeps.\n\n\n\n    code\n\nboats",
    "blank lines at the end": "\n\n\nboats\n\n\n \n\t\n",
    "other letters": "# ზღვა\n\nგემი boats — 港の鐘 é e\u0301 🚢 boats.\n",
    "front matter": "---\ntitle: The boats\n---\n\nboats here\n",
    "lists": "1. boats\n2. [ ] more\n   boats\n\n* a\n\t* boats\n\n> quoted\n> boats\n",
    "table": "| a | boats |\n|:--|--:|\n| `boats` | x \\| boats |\n\n: The boats {#tbl}\n",
    "div": "::: {.note}\nboats\n\n```\n:::\nboats\n```\n:::\n",
    "marks": "**bo**ats, [boats](boats.md){.boats} &amp; $boats$ `boats` boats.\n\n"
    "boats\\\nboats[^1]\n\n[^1]: boats\n",
    "review": '[Which boats?]{.comment-start id="1" author="Ada" date="2030-01-02T10:00:00Z"}Two\n'
    'boats[]{.comment-end id="1"} and [boats]{.deletion author="Ada"}[ships]{.insertion}.\n',
    "html": "<div class='boats'>\nboats\n</div>\n\nThe boats <!-- boats --> <b>boats</b>\n",
}
"""Small documents with something in each that a careless edit would change."""


@pytest.fixture(params=PAGES.values(), ids=list(PAGES))
def page(request):
    """Return each small document in turn."""
    return request.param
