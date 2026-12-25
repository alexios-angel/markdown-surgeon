"""Write plain words as Markdown, with a backslash wherever they would be read as something else."""

from __future__ import annotations

import re

_MARKUP = re.compile(
    r"""[\\`\[\]]
    | (?<!\s)[*$^~] | [*$^~](?!\s)          # plain between two blanks, as in 5 * 3
    | (?<!\w)_ | _(?!\w)                    # plain inside a word
    | <(?=[A-Za-z/!?]) | &(?=\#?\w+;)       # a tag, an entity
    | (?<!\w)@(?=[\w{])                     # a citation
    | \{(?=\s*(?:[}\#.=-]|\w[\w:.-]*=))     # attributes
    """,
    re.VERBOSE,
)

_BLOCK = re.compile(
    r"""(?=\#{1,6}(?:\s|$) | [-+:|](?:\s|$) | > | :::)            # the backslash goes in front
    | \(?(?:[a-z\#]|[A-Z](?=\))|@[\w-]*|[ivxlcdm]+|[IVXLCDM]{2,}|\d{1,9})(?=[.)](?:\s|$))
    """,
    re.VERBOSE,
)


def escape(words: str, *, begins_block: bool = False, in_table: bool = False) -> str:
    """Return Markdown that reads as exactly these words.

    ``begins_block``: they stand where ``#``, ``-`` or ``1.`` would begin a heading or a list.
    ``in_table``: they stand in a table, where ``|`` ends the cell.
    """
    written = _MARKUP.sub(r"\\\g<0>", words)
    mark = _BLOCK.match(written) if begins_block else None
    if mark:
        written = f"{mark[0]}\\{written[mark.end() :]}"
    return written.replace("|", r"\|") if in_table else written
