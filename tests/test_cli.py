"""The command as its user sees it."""

import json
import os
import subprocess
import sys
from importlib.metadata import version

import pytest

from markdown_surgeon import RULES, Rule

PAGE = """\
# Tides

The *boats* leave at noon; we utilise tide tables.

![m](images/a.png)

## Limits

It grew by 4% in spring.
"""
PNG = b"\x89PNG\r\n\x1a\nnot really"


@pytest.fixture
def file(tmp_path):
    path = tmp_path / "page.md"
    path.write_bytes(PAGE.encode())
    (tmp_path / "images").mkdir()
    for name in ("a.png", "spare one.png"):
        (tmp_path / "images" / name).write_bytes(PNG)
    return path


def test_looking(run, file):
    assert run("outline", "page.md")[:2] == (
        0,
        "page.md:1: # Tides\npage.md:7: ## Tides > Limits\n",
    )
    assert run("show", "page.md", "limits")[1] == "## Limits\n\nIt grew by 4% in spring.\n"
    assert run("search", "boats leave", "page.md")[:2] == (
        0,
        "page.md:3: The boats leave at noon; we utilise tide tables.\n",
    )
    assert run("search", "noon.", "page.md", "--fixed") == (1, "", "nothing found\n")
    assert run("xpath", "//emphasis", "page.md")[1] == "page.md:3: *boats*\n"
    assert run("xpath", "count(//heading)", "page.md")[1] == "page.md: 2.0\n"
    assert file.read_text(encoding="utf-8") == PAGE


@pytest.mark.parametrize(
    "command",
    [
        ("outline", "page.md"),
        ("show", "page.md", "Limits"),
        ("search", "noon", "page.md"),
        ("xpath", "//heading", "page.md"),
        ("comments", "page.md"),
        ("changes", "page.md"),
        ("pictures", "page.md"),
        ("check", "page.md"),
    ],
)
def test_every_command_that_shows_something_can_print_json(run, file, command):
    run("comment", "add", "page.md", "Who?", "--at", "4%", "--author", "Ada")
    run("track", "page.md", "utilise", "use", "--author", "Ada")
    code, out, _ = run(*command, "--json")
    rows = json.loads(out)
    assert code == 0
    assert all(row["file"] == "page.md" for row in rows if row.get("state") != "seems unused")
    assert bool(rows) == (command[0] != "check")


@pytest.mark.parametrize(
    "command",
    [
        ("replace", "boats", "ships", "page.md"),
        ("section", "append", "page.md", "Limits"),
        ("section", "delete", "page.md", "Limits"),
        ("section", "move", "page.md", "Limits", "--before", "Tides"),
        ("comment", "add", "page.md", "Who?", "--at", "4%"),
        ("comment", "edit", "page.md", "1", "Which?"),
        ("comment", "remove", "page.md", "--all"),
        ("track", "page.md", "tide", "moon"),
        ("accept", "page.md"),
        ("reject", "page.md", "1"),
    ],
)
def test_every_command_that_changes_something_can_only_show_it(run, file, command):
    run("comment", "add", "page.md", "Who?", "--at", "spring", "--author", "Ada")
    run("track", "page.md", "utilise", "use", "--author", "Ada")
    before = file.read_bytes()
    code, out, _ = run(*command, "--dry-run", stdin=b"New.")
    assert code == 0
    assert out.startswith("--- page.md\n+++ page.md\n@@ ")
    assert file.read_bytes() == before
    code, out, _ = run(*command, stdin=b"New.")
    assert (code, out) == (0, "")
    assert file.read_bytes() != before


def test_a_diff_says_when_the_last_line_has_no_end(run, tmp_path):
    (tmp_path / "x.md").write_bytes(b"one")
    out = run("replace", "one", "two", "x.md", "--dry-run")[1]
    end = "\\ No newline at end of file\n"
    assert out == f"--- x.md\n+++ x.md\n@@ -1 +1 @@\n-one\n{end}+two\n{end}"


def test_a_file_without_a_change_is_not_written(run, file):
    file.chmod(0o400)
    assert run("replace", "moon", "sun", "page.md") == (1, "", "nothing found\n")
    assert run("replace", "noon", "noon", "page.md") == (0, "", "0 replacements\n")
    code, _, err = run("replace", "tide", "moon", "page.md")
    if code:  # the superuser may write to it all the same
        assert err == "markdown-surgeon: page.md is read-only: allow writing to it first\n"


def test_a_replacement_writes_all_files_or_none(run, tmp_path):
    (tmp_path / "a.md").write_text("tide", encoding="utf-8")
    (tmp_path / "b.md").write_text("tide `x` y", encoding="utf-8")
    code, _, err = run("replace", "tide( . y)?", "moon", "a.md", "b.md")
    assert code == 1
    assert err.startswith("markdown-surgeon: b.md: line 1: 'tide ... y' cannot be changed")
    assert (tmp_path / "a.md").read_text(encoding="utf-8") == "tide"


def test_a_review(run, file):
    assert (
        run("comment", "add", "page.md", "Who?", "--at", "4%", "--author", "Ada")[2]
        == "comment 1\n"
    )
    assert run("comments", "page.md")[1] == "page.md:9: Ada: Who? (on '4%') [1]\n"
    assert run("track", "page.md", "utilise", "use", "--author", "Ada")[2] == "1 change\n"
    assert run("changes", "page.md")[1] == "page.md:3: Ada: 'utilise' -> 'use' [1]\n"
    assert run("reject", "page.md")[2] == "1 change\n"
    assert run("comment", "remove", "page.md", "1")[2] == "1 comment\n"
    assert file.read_text(encoding="utf-8") == PAGE


def test_new_text_comes_from_a_file_too(run, file, tmp_path):
    (tmp_path / "more.md").write_bytes(b"\xef\xbb\xbfMore.\r\n")
    assert run("section", "append", "page.md", "Limits", "--with", "more.md")[0] == 0
    assert file.read_text(encoding="utf-8") == PAGE + "\nMore.\n"


def test_check(run, tmp_path):
    (tmp_path / "page.md").write_text("Hill (2020)\n\n# References\n\n[x](#y)\n", encoding="utf-8")
    code, out, err = run("check", "page.md")
    assert (code, err) == (1, "1 error, 1 warning\n")
    assert out == (
        "page.md:1: warning: Hill (2020) has no entry under References [citations]\n"
        "page.md:5: error: this page has no heading or anchor #y [links]\n"
    )
    (tmp_path / "pyproject.toml").write_text(
        "[tool.markdown-surgeon.rules]\nlinks = false\n", encoding="utf-8"
    )
    assert run("check", "page.md")[0] == 0


@pytest.mark.parametrize(
    ("command", "code", "message"),
    [
        (("outline", "no.md"), 1, "no.md: No such file or directory"),
        (("outline", "bad.md"), 1, "bad.md is not UTF-8 text: save it as UTF-8 first"),
        (("show", "page.md", "Limit"), 1, "there is no section 'Limit': is it 'Limits'?"),
        (("track", "page.md", "moon", "x"), 1, "'moon' is not in the text"),
        (("track", "page.md", "ide", "x"), 1, "'ide' stands in 2 places (lines 1, 3): "
         "give more words, or --all"),
        (("comment", "remove", "page.md"), 2, "name the comments to remove, or give --all"),
        (("search", "(", "page.md"), 2, "'(' is no regular expression: missing ), "
         "unterminated subpattern at position 0"),
    ],
)  # fmt: skip
def test_a_failure_is_one_line(run, file, tmp_path, command, code, message):
    (tmp_path / "bad.md").write_bytes(b"\xff\xfeT\x00")
    assert run(*command) == (code, "", f"markdown-surgeon: {message}\n")


def test_wrong_usage(run):
    assert run()[0] == run("nonsense")[0] == run("section", "move", "a.md", "x")[0] == 2
    assert run("--version") == (0, f"markdown-surgeon {version('markdown-surgeon')}\n", "")


def test_a_missing_plug_in_is_told_once_and_the_rest_works(run, file, tmp_path):
    (tmp_path / "pyproject.toml").write_text(
        '[tool.markdown-surgeon]\nsyntax = ["nowhere", "pandoc"]\n', encoding="utf-8"
    )
    code, out, err = run("outline", "page.md", "page.md")
    assert (code, out.count("\n"), err.count("\n")) == (0, 4, 1)
    assert err.startswith("markdown-surgeon: there is no syntax 'nowhere'")


def test_settings(run, file, tmp_path):
    settings = tmp_path / "pyproject.toml"
    settings.write_text('[tool.markdown-surgeon]\nauthor = "Grace"\n', encoding="utf-8")
    run("comment", "add", "page.md", "Who?", "--at", "4%")
    assert "Grace: Who?" in run("comments", "page.md")[1]
    for wrong, why in {
        "autor = 'x'": "'autor' is not known: the keys are author, syntax, rules",
        "syntax = 'pandoc'": "'syntax' must be of type list",
        "rules = {length = {min = 'x'}}": "the settings of the rule 'length': 'min' must be",
        "rules = {length = true}": "the settings of the rule 'length': this must be a table",
        "=": "is no TOML",
    }.items():
        settings.write_text(f"[tool.markdown-surgeon]\n{wrong}\n", encoding="utf-8")
        code, _, err = run("check", "page.md")
        assert code == 2
        assert why in err
        assert err.count("\n") == 1


def test_a_project_without_settings_of_its_own_uses_those_above(run, file, tmp_path):
    inner = tmp_path / "docs"
    inner.mkdir()
    (inner / "x.md").write_text("tide", encoding="utf-8")
    (inner / "pyproject.toml").write_text("[project]\nname = 'x'\n", encoding="utf-8")
    (tmp_path / "pyproject.toml").write_text(
        "[tool.markdown-surgeon.rules.length]\nmin = 2\n", encoding="utf-8"
    )
    assert "the word count is 1: the least is 2" in run("check", "docs/x.md")[1]


# Pictures -----------------------------------------------------------------------------------------


def test_pictures(run, file, tmp_path):
    with file.open("a", encoding="utf-8") as page:
        page.write('<img src="gone.png"> ![](https://example.org/x.png)\n')
    (tmp_path / "images" / "notes.txt").write_text("not a picture", encoding="utf-8")
    assert run("pictures", "page.md")[1].splitlines() == [
        "page.md:5: images/a.png: there",
        "page.md:10: gone.png: missing",
        "page.md:10: https://example.org/x.png: elsewhere",
        "images/spare one.png: seems unused",
    ]


@pytest.mark.parametrize(
    ("name", "where", "text"),
    [
        ("my pic.png", "page.md", "![](images/my%20pic.png)"),
        ("größe.png", "other.md", "![](images/gr%C3%B6%C3%9Fe.png)"),
        ("größe.png", "other.md", "![](images/gro\u0308ße.png)"),
        ("under_score.png", "other.md", r"![](images/under\_score.png)"),
        ("a&b.png", "other.html", "<img src='images/a&amp;b.png'>"),
        ("shown.png", ".github/README.md", "![](../images/shown.png)"),
        ("shown.png", "docs/deep/x.css", "url(../../images/shown.png)"),
        ("shown.png", "x.tex", r"\includegraphics{images/shown}"),
        ("shown.png", "x.tex", r"\includegraphics[width=3cm]{shown}"),
        ("shown.png", "x.txt", "images\\\\shown.png"),
    ],
)
def test_a_picture_that_some_file_names_is_used(run, file, tmp_path, name, where, text):
    (tmp_path / "pyproject.toml").touch()
    (tmp_path / "images" / name).write_bytes(PNG)
    assert f"images/{name}: seems unused" in run("pictures", "page.md")[1]
    other = tmp_path / where
    other.parent.mkdir(parents=True, exist_ok=True)
    with other.open("a", encoding="utf-8") as page:
        page.write(f"\n{text}\n")
    lines = run("pictures", "page.md")[1].splitlines()
    assert [each for each in lines if "unused" in each] == ["images/spare one.png: seems unused"]


@pytest.mark.parametrize(("encoding", "name"), [("utf-16", "größe.png"), ("utf-16-le", "size.png")])
def test_a_page_in_another_encoding_counts(run, file, tmp_path, encoding, name):
    (tmp_path / "images" / name).write_bytes(PNG)
    assert f"images/{name}: seems unused" in run("pictures", "page.md")[1]
    (tmp_path / "x.html").write_bytes(f"<img src='images/{name}'>".encode(encoding))
    assert name not in run("pictures", "page.md")[1]


def test_a_link_to_a_picture_counts(run, file, tmp_path):
    (tmp_path / "logo.png").symlink_to(tmp_path / "images" / "spare one.png")
    assert "seems unused" in run("pictures", "page.md")[1]
    (tmp_path / "x.html").write_text("<img src='logo.png'>", encoding="utf-8")
    assert "seems unused" not in run("pictures", "page.md")[1]


def test_a_like_name_does_not_count(run, file, tmp_path):
    words = "my spare one.png.txt, spare one.jpg, images/spare one.jpg, one.png, spare one"
    (tmp_path / "x.txt").write_text(words, encoding="utf-8")
    assert "images/spare one.png: seems unused" in run("pictures", "page.md")[1]


def test_the_list_is_called_a_guess_and_says_where_it_looked(run, file, tmp_path):
    _, _, err = run("pictures", "page.md")
    assert err == (
        f"searched {tmp_path.as_posix()} and the files right above it: 1 file seems unused\n"
        "this is a guess: look for yourself before you delete one\n"
    )
    (tmp_path / "pyproject.toml").touch()
    (tmp_path / "images" / "spare one.png").unlink()
    assert run("pictures", "page.md")[2] == f"searched {tmp_path.as_posix()}: 0 files seem unused\n"


def test_without_a_project_a_page_one_folder_up_counts(run, tmp_path):
    (tmp_path / "docs" / "images").mkdir(parents=True)
    (tmp_path / "docs" / "images" / "a.png").write_bytes(PNG)
    (tmp_path / "docs" / "page.md").write_text("x", encoding="utf-8")
    assert "seems unused" in run("pictures", "docs/page.md")[1]
    (tmp_path / "index.md").write_text("![](docs/images/a.png)", encoding="utf-8")
    assert run("pictures", "docs/page.md")[1] == ""


@pytest.mark.skipif(sys.platform == "win32", reason="Windows has other rights")
def test_a_file_that_may_not_be_read_does_not_stop_the_search(run, file, tmp_path):
    (tmp_path / "secret").write_bytes(b"x")
    (tmp_path / "secret").chmod(0)
    (tmp_path / "media").mkdir(mode=0)
    code, out, err = run("pictures", "page.md")
    assert code == 0
    assert "images/spare one.png: seems unused" in out
    assert "2 of the files and folders there could not be read: the list is less sure\n" in err


def test_a_sheet_without_pillow_says_what_to_install(run, file, monkeypatch):
    monkeypatch.setitem(sys.modules, "PIL", None)
    code, _, err = run("pictures", "page.md", "--sheet", "out.jpg")
    assert (code, err) == (
        1,
        "markdown-surgeon: a sheet needs Pillow: "
        "install markdown-surgeon with its extra 'pictures'\n",
    )


def test_no_command_deletes_a_file(run, file):
    code, _, err = run("pictures", "page.md", "--delete-unlinked")
    assert (code, "unrecognized arguments" in err) == (2, True)


def test_a_picture_that_a_page_above_shows_is_no_spare_one(run, tmp_path):
    (tmp_path / ".git").mkdir()
    (tmp_path / "docs" / "images").mkdir(parents=True)
    (tmp_path / "docs" / "images" / "a.png").write_bytes(PNG)
    (tmp_path / "docs" / "page.md").write_text("x", encoding="utf-8")
    (tmp_path / "README.md").write_text("![](docs/images/a.png)", encoding="utf-8")
    assert run("pictures", "docs/page.md")[1] == ""


def test_a_sheet_of_all_pictures(run, file, tmp_path):
    image = pytest.importorskip("PIL.Image")
    for name in ("a.png", "spare one.png"):
        image.new("RGB", (300, 200), "red").save(tmp_path / "images" / name)
    assert run("pictures", "page.md", "--sheet", "out.jpg")[0] == 0
    with image.open(tmp_path / "out.jpg") as sheet:
        assert (sheet.format, sheet.size) == ("JPEG", (960, 260))
        for x, wanted in ((100, [254, 0, 0]), (340, [254, 0, 0]), (700, [255, 255, 255])):
            assert list(sheet.crop((x, 50, x + 1, 51)).tobytes()) == pytest.approx(wanted, abs=3)
    before = (tmp_path / "out.jpg").read_bytes()
    for there in ("out.jpg", "page.md"):
        code, _, err = run("pictures", "page.md", "--sheet", there)
        assert (code, err) == (
            1,
            f"markdown-surgeon: {there} is there already: choose another name\n",
        )
    assert (tmp_path / "out.jpg").read_bytes() == before
    assert run("pictures", "page.md", "--sheet", "out.xyz")[::2] == (
        1,
        "markdown-surgeon: Pillow writes no .xyz files: take .jpg or .png\n",
    )


# Whatever comes in -------------------------------------------------------------------------------


def shell(*args, **options):
    """Run the real command."""
    command = [sys.executable, "-c", "import sys; from markdown_surgeon.cli import main; "
               "sys.exit(main())", *args]  # fmt: skip
    return subprocess.run(command, timeout=60, stderr=subprocess.PIPE, check=False, **options)


@pytest.mark.skipif(sys.platform == "win32", reason="Windows has no such pipes")
@pytest.mark.parametrize("command", [("--help",), ("outline", "long.md"), ("outline", "--help")])
def test_a_pipe_that_closes_early(tmp_path, command):
    (tmp_path / "long.md").write_text("# Tide\n\n" * 5000, encoding="utf-8")
    reading, writing = os.pipe()
    os.close(reading)
    done = shell(*command, cwd=tmp_path, stdout=writing)
    os.close(writing)
    assert (done.returncode, done.stderr) == (1, b"")


@pytest.mark.skipif(sys.platform != "linux", reason="only Linux takes any byte in a name")
def test_arguments_that_are_not_utf_8(tmp_path):
    name = b"caf\xe9.md"
    (tmp_path / os.fsdecode(name)).write_text("# Tide\n", encoding="utf-8")
    done = shell(b"outline", name, cwd=tmp_path, stdout=subprocess.PIPE)
    assert (done.stdout, done.returncode) == (name + b":1: # Tide\n", 0)
    for command in (("search", b"\xe9", name), ("replace", "Tide", b"\xe9", name)):
        done = shell(*command, cwd=tmp_path, stdout=subprocess.PIPE)
        assert done.returncode == 2
        assert done.stderr == b"markdown-surgeon: the argument '\\udce9' is not UTF-8\n"


def test_output_to_a_file_in_another_encoding(tmp_path):
    (tmp_path / "x.md").write_text("# \u6f6e\n", encoding="utf-8")
    env = {**os.environ, "PYTHONIOENCODING": "cp1252"}
    done = shell("outline", "x.md", cwd=tmp_path, env=env, stdout=subprocess.PIPE)
    assert (done.stdout, done.stderr) == ("x.md:1: # \u6f6e\n".encode(), b"")


@pytest.mark.parametrize(
    "command",
    [
        ("section", "move", "page.md", "Limits", "--before", ""),
        ("section", "move", "page.md", "Limits", "--after", ""),
        ("section", "append", "page.md", "Limits", "--with", ""),
        ("comment", "add", "page.md", "x", "--at", ""),
        ("comment", "add", "page.md", "x", "--at", "noon", "--author", ""),
        ("track", "page.md", "noon", "one", "--author", ""),
        ("pictures", "page.md", "--sheet", ""),
        ("outline", ""),
    ],
)
def test_an_empty_value_is_wrong_usage(run, file, command):
    code, out, err = run(*command)
    assert (code, out) == (2, "")
    assert "it is empty" in err
    assert file.read_text(encoding="utf-8") == PAGE


def test_empty_words(run, file):
    assert run("search", "", "page.md")[0] == 1
    assert run("replace", "", "X", "page.md")[0] == 2
    assert run("track", "page.md", "", "X")[2] == "markdown-surgeon: '' is not in the text\n"
    assert run("show", "page.md", "")[0] == 1
    assert file.read_text(encoding="utf-8") == PAGE


@pytest.mark.skipif(sys.platform == "win32", reason="Windows has other rights")
def test_a_folder_that_takes_no_files(run, file, tmp_path):
    tmp_path.chmod(0o500)
    try:
        code, _, err = run("replace", "noon", "one", "page.md")
    finally:
        tmp_path.chmod(0o700)
    if code:  # the superuser may write all the same
        assert err == "markdown-surgeon: page.md cannot be written: Permission denied\n"


def test_a_plug_in_that_raises_is_one_line(run, file):
    class Broken(Rule):
        def check(self, doc):
            raise RuntimeError("no tide")

    RULES.register("broken", Broken)
    try:
        code, out, _ = run("check", "page.md")
    finally:
        RULES.unregister("broken")
    assert (code, out) == (
        1,
        "page.md:1: error: the rule failed: RuntimeError('no tide') [broken]\n",
    )


def test_a_move_to_the_same_place_says_so(run, file):
    done = run("section", "move", "page.md", "Limits", "--after", "Tides")
    assert done == (0, "", "nothing changed: the section stands there already\n")
