# How the parts fit

The text itself is the document. Nothing is ever written from the tree: the tree only says where
things stand, and an edit is a list of "put this in place of `text[start:end]`". So every byte that
no edit names stays as it was.

```
text ──parser──> tree ──> passages ──> an edit ──> new text ──parser──> are the words as wanted?
      (syntax)  (nodes)   (the words                                    yes: this is the document now
                           a reader sees)                               no: refuse, and change nothing
```

The last step is the reason why an edit can be trusted. Each edit of words, comments or tracked
changes reads its own result again. When any paragraph then has other words than it should, the edit
is refused with the line and the reason. The edit of a section is held to the rest of the page: no node
outside of the section may change, for example because its address was defined in there.

## The words used here

- A **node** is one part of the tree, such as a heading or a link, with its place in the source.
- A **form** teaches the parser one more kind of node.
- A **passage** is what a reader sees of one paragraph, heading, table cell, caption or note, with
  the place in the source of each stretch of words.
- A **reading** is one text with its tree and its passages. It never changes. An edit makes a new one.
- A **rule** looks at a document and yields **findings**.

## The layers

A module imports only from modules above it in this table. `tests/test_architecture.py` reads the
table and checks that.

| Module | Job |
| --- | --- |
| `errors` | what the package raises |
| `files` | read and write a whole file |
| `tree` | the node |
| `syntax` | the contract of a form |
| `attributes` | `{#id .class key="value"}`, with a grammar |
| `brackets` | which bracket belongs to which |
| `parser` | text to tree. The only module that uses wenmode |
| `pandoc` | Pandoc's forms, as a plug-in |
| `passages` | tree to words |
| `reading` | a text, its tree, its passages, and the comparison after an edit |
| `escape` | write words so that they read as words |
| `rewrite` | new words into the source, tracked or not |
| `words` | search and replace |
| `comments` | comment spans |
| `changes` | insertion and deletion spans |
| `sections` | find, edit and move a section |
| `xpath` | select nodes. The only module that uses lxml |
| `plugins` | find plug-ins by name |
| `markdown` | the class `Markdown`, which holds the present reading |
| `settings` | `[tool.markdown-surgeon]` |
| `rule` | the contract of a rule, and the check |
| `targets` | where links lead, and what they can lead to |
| `rules` | the rules that ship with the package |
| `pictures` | used pictures, a guess at the unused ones, and the sheet |
| `commands` | the subcommands |
| `cli` | the command line itself |

Public is what `markdown_surgeon/__init__.py` lists, and nothing else.

## Why it is cut that way

- **wenmode in one module.** It is a young Markdown parser. It does the CommonMark part and could be
  replaced by writing another `parser.py`, because everything else only knows `Node`.
- **Pandoc's forms are a plug-in.** They come through the same door as anybody's, so that door has
  to be good enough.
- **Functions from reading to reading.** `comments`, `changes`, `sections` and `words` keep no state,
  so a failed edit has nothing to undo. Only `Markdown` remembers which reading is the present one.
- **The command holds no knowledge.** What a command does can be done from Python too.
