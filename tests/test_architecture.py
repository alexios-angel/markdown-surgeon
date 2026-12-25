"""The layers are as docs/architecture.md draws them."""

import ast
import re
from pathlib import Path

ROOT = Path(__file__).parent.parent
SOURCE = ROOT / "src" / "markdown_surgeon"
LAYERS = re.findall(
    r"^\| `(\w+)` \|", (ROOT / "docs" / "architecture.md").read_text(encoding="utf-8"), re.MULTILINE
)
MODULES = {
    path: ".".join(path.relative_to(SOURCE).with_suffix("").parts)
    for path in SOURCE.rglob("*.py")
    if path != SOURCE / "__init__.py"
}


def imports(path):
    """Yield every module that a file imports; those of this package without its name."""
    package = path.relative_to(SOURCE).parts[:-1]
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            yield from (alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0:
            yield node.module or ""
        elif isinstance(node, ast.ImportFrom):
            above = package[: len(package) - node.level + 1]
            if node.module:
                yield ".".join(["", *above, node.module])
            else:
                yield from (".".join(["", *above, alias.name]) for alias in node.names)


def test_the_page_lists_every_module():
    assert sorted(LAYERS) == sorted({name.split(".")[0] for name in MODULES.values()})


def test_a_module_imports_only_from_layers_above_it():
    for path, name in MODULES.items():
        layer = name.split(".")[0]
        for other in imports(path):
            if other.startswith("."):
                used = other.split(".")[1]
                assert used == layer or LAYERS.index(used) < LAYERS.index(layer), (name, other)


def test_a_foreign_parser_stays_in_one_module():
    for foreign, home in {"wenmode": "parser", "lxml": "xpath"}.items():
        users = [
            name
            for path, name in MODULES.items()
            if any(each.split(".")[0] == foreign for each in imports(path))
        ]
        assert users == [home]


def test_no_module_is_too_long():
    for path in MODULES:
        assert path.read_text(encoding="utf-8").count("\n") <= 400
