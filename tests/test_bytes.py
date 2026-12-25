"""No byte changes outside of an edit."""

from markdown_surgeon import Markdown, MarkdownError

WHEN = "2030-01-02T10:00:00Z"
MARK = b"\xef\xbb\xbf"


def test_a_replacement_changes_these_words_and_nothing_else(page):
    doc = Markdown(page)
    places = [(hit.start, hit.end) for hit in doc.search("boats")]
    assert places
    doc.replace("boats", "ferries")
    wanted, done = "", 0
    for start, end in places:
        assert page[start:end].replace("**", "") == "boats"
        wanted += page[done:start] + page[start:end].replace("boats", "ferries")
        wanted = wanted.replace("**bo**ats", "**ferries**")
        done = end
    assert doc.text == wanted + page[done:]


def test_a_rejected_change_leaves_no_trace(page):
    doc = Markdown(page)
    doc.accept()
    before = doc.text
    with doc.tracking(author="Ada", date=WHEN):
        doc.replace("boats", "ferries")
    assert doc.changes
    doc.reject()
    assert doc.text == before


def test_an_accepted_change_reads_like_a_replacement(page):
    tracked, plain = Markdown(page), Markdown(page)
    tracked.accept()
    plain.accept()
    with tracked.tracking(author="Ada", date=WHEN):
        tracked.replace("boats", "ferries")
    tracked.accept()
    plain.replace("boats", "ferries")
    assert [each.words for each in tracked.passages] == [each.words for each in plain.passages]


def test_a_removed_comment_leaves_no_trace(page):
    doc = Markdown(page.replace("boats", "ferry", 1) if "ferry" not in page else page)
    before = doc.text
    if len(doc.search("ferry")) == 1:
        key = doc.add_comment("Which *one*?", at="ferry", author="Ada", date=WHEN)
        assert [each.text for each in doc.comments if each.id == key] == ["Which *one*?"]
        doc.remove_comments(key)
    assert doc.text == before


def test_a_section_edit_adds_its_text_and_changes_nothing_else():
    before = "# A\r\n\r\n\r\n\r\ntext  "
    after = "\r\n\r\n\r\n# B\r\n\tcode\r\n\r\n# C\r\nend"
    doc = Markdown(before + after)
    doc.section("A").append("new\nlines\n\n")
    assert doc.text == f"{before}\r\n\r\nnew\r\nlines{after}"


def test_a_section_that_moves_there_and_back_leaves_no_trace():
    source = "Intro\n\n# A\n\none\n\n\n# B\n\ntwo\n\n# C\n\nthree"
    doc = Markdown(source)
    doc.section("B").move_before(doc.section("A"))
    assert [each.title for each in doc.sections] == ["B", "A", "C"]
    doc.section("B").move_before(doc.section("C"))
    assert doc.text.split() == source.split()
    assert doc.text.endswith("three")


def test_a_saved_file_keeps_its_mark_its_line_ends_and_its_mode(tmp_path):
    file = tmp_path / "page.md"
    file.write_bytes(MARK + b"# The boats\r\n\r\nboats\r")
    file.chmod(0o600)
    mode = file.stat().st_mode
    doc = Markdown.read(file)
    assert [each.title for each in doc.sections] == ["The boats"]
    doc.replace("boats", "ships")
    doc.save()
    assert file.read_bytes() == MARK + b"# The ships\r\n\r\nships\r"
    assert file.stat().st_mode == mode
    assert list(tmp_path.iterdir()) == [file]


def test_words_that_the_parser_misplaces_are_not_written_over_others():
    # wenmode is four characters off behind "===" in a quote that goes on without ">".
    source = "> a\nb\n===\n*tide* turns\n\nend\n"
    doc = Markdown(source)
    try:
        doc.replace("tide", "moon")
        assert doc.text == source.replace("tide", "moon")
    except MarkdownError:
        assert doc.text == source
