"""Select parts of the syntax tree with XPath."""

from __future__ import annotations

import re
from functools import lru_cache
from typing import Any

from lxml import etree  # ty: ignore[missing-module-member]  # compiled, without types

from .errors import SettingsError
from .reading import Reading
from .tree import Node

_NAMESPACES = {"re": "http://exslt.org/regular-expressions"}


def select(reading: Reading, path: str) -> list[Node | str | float | bool]:
    """Return what an XPath selects: nodes, or the strings, numbers or truth values it works out.

    An element is named by its node's type, and has its attributes and its ``line``.
    """
    root, nodes = _document(reading)
    try:
        found = root.xpath(path, namespaces=_NAMESPACES, smart_strings=False)
    except etree.XPathError as error:
        raise SettingsError(f"{path!r} is no XPath: {error}") from error
    results = found if isinstance(found, list) else [found]
    return [nodes[each] if isinstance(each, etree._Element) else each for each in results]


@lru_cache(maxsize=4)
def _document(reading: Reading) -> tuple[Any, dict[Any, Node]]:
    nodes: dict[Any, Node] = {}
    top = _element(reading, reading.root, None, nodes)
    return top.getroottree(), nodes


def _element(reading: Reading, node: Node, parent: Any, nodes: dict[Any, Node]) -> Any:
    name = _name(node.type)
    element = etree.Element(name) if parent is None else etree.SubElement(parent, name)
    for key, value in node.attributes.items():
        element.set(_name(key), _text(value))
    element.set("line", str(reading.line(node.start)))
    element.text = _text(node.value) or None
    nodes[element] = node
    for child in node.children:
        _element(reading, child, element, nodes)
    return element


def _name(words: str) -> str:
    return re.sub(r"^(?=[\d.-])|[^\w.-]", "_", words)


def _text(words: str) -> str:
    """Replace the characters that XML cannot hold."""
    return re.sub(r"[^\t\n\r\x20-\ud7ff\ue000-\ufffd\U00010000-\U0010ffff]", "\ufffd", words)
