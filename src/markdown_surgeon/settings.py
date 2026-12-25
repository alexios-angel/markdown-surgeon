"""The settings of a project: ``[tool.markdown-surgeon]`` in its ``pyproject.toml``."""

from __future__ import annotations

import tomllib
from dataclasses import dataclass, field, fields
from pathlib import Path
from typing import Any

from .errors import SettingsError


@dataclass(frozen=True)
class Settings:
    """What a project says about its documents."""

    author: str = ""
    syntax: list[str] = field(default_factory=lambda: ["pandoc"])
    rules: dict[str, Any] = field(default_factory=dict)
    """For each rule a table with its settings, or false to switch it off."""


def near(path: Path) -> Settings:
    """Return the settings in the nearest ``pyproject.toml`` above a file that has some."""
    for folder in path.resolve().parents:
        file = folder / "pyproject.toml"
        if not file.is_file():
            continue
        try:
            table = tomllib.loads(file.read_text(encoding="utf-8")).get("tool", {})
        except ValueError as error:
            raise SettingsError(f"{file} is no TOML: {error}") from error
        if "markdown-surgeon" in table:
            where = f"{file}, [tool.markdown-surgeon]"
            return Settings(**checked(table["markdown-surgeon"], Settings, where))
    return Settings()


def checked(table: Any, kind: type[Any], where: str) -> dict[str, Any]:
    """Return a table whose keys are fields of a dataclass and whose values are of their types.

    SettingsError names the key that is wrong and the known ones.
    """
    if not isinstance(table, dict):
        raise SettingsError(f"{where}: this must be a table")
    known = {each.name: each for each in fields(kind)}
    example = kind()
    for key, value in table.items():
        if key not in known:
            raise SettingsError(
                f"{where}: {key!r} is not known: the keys are {', '.join(known) or 'none'}"
            )
        wanted = type(getattr(example, key))
        if type(value) is not wanted:
            raise SettingsError(f"{where}: {key!r} must be of type {wanted.__name__}")
    return table
