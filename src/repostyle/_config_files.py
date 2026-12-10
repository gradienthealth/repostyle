"""Finds a repository's repostyle config file and reads its settings.

The settings live in a `repostyle.toml` at its top level, or under
`[tool.repostyle]` in a `pyproject.toml`, so a repository with no Python
packaging -- a Java service, say -- configures the linter the same way.
"""

from __future__ import annotations

import tomllib
from collections.abc import Mapping
from functools import lru_cache
from pathlib import Path

from repostyle._config_values import is_str_mapping


def find_config_file(start: Path) -> Path | None:
    """Walks up from `start` to the nearest repostyle config file.

    The file is a `repostyle.toml` or a `pyproject.toml`, and its directory is
    the repository root that baselines and package-wide scans are relative to.
    """
    start = start.resolve()
    return _find_config_file_from(start if start.is_dir() else start.parent)


def find_project_config(start: Path) -> Path | None:
    """Walks up from `start` to the config file of the project holding it.

    A project's config file holds repostyle settings: a `repostyle.toml`, or a
    `pyproject.toml` with a `[tool.repostyle]` table. A monorepo member whose
    `pyproject.toml` lacks that table stays part of the project above it.

    Returns:
        The config file, or `None` when no config file above `start` holds
        settings.
    """
    start = start.resolve()
    return _find_project_config_from(start if start.is_dir() else start.parent)


def is_project_root(directory: Path) -> bool:
    """Reports whether `directory` holds a config file with repostyle settings.

    Such a directory roots a project of its own.
    """
    return _project_config(directory) is not None


@lru_cache(maxsize=128)
def _find_config_file_from(directory: Path) -> Path | None:
    """Walks up from `directory` to the nearest repostyle config file.

    A directory holding both files answers with `repostyle.toml`, the file that
    exists only to configure this linter.

    Caches on the directory rather than the file so a directory scan walks up
    once for all its files, not once per file across path expansion and every
    rule.
    """
    for candidate in (directory, *directory.parents):
        for name in _CONFIG_FILE_NAMES:
            config = candidate / name
            if config.is_file():
                return config
    return None


@lru_cache(maxsize=128)
def _find_project_config_from(directory: Path) -> Path | None:
    """Walks up from `directory` to the config file of its project."""
    for candidate in (directory, *directory.parents):
        config = _project_config(candidate)
        if config is not None:
            return config
    return None


def _project_config(directory: Path) -> Path | None:
    """Returns the config file in `directory` that holds repostyle settings."""
    config = directory / "repostyle.toml"
    if config.is_file():
        return config
    config = directory / "pyproject.toml"
    return config if config_table(config) is not None else None


_CONFIG_FILE_NAMES = ("repostyle.toml", "pyproject.toml")


@lru_cache(maxsize=128)
def repostyle_table(pyproject: Path | None) -> Mapping[str, object]:
    """Reads the repostyle settings from a config file, if any.

    A `repostyle.toml` holds them at its top level; a `pyproject.toml` holds
    them under `[tool.repostyle]`. A missing, unreadable, or settings-free file
    reads as an empty table.
    """
    table = config_table(pyproject)
    return dict(table) if table is not None else {}


def config_table(config: Path | None) -> Mapping[str, object] | None:
    """Returns the repostyle settings in a config file, or `None` for none."""
    if config is None:
        return None
    try:
        data = tomllib.loads(config.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError):
        return None
    if config.name == "repostyle.toml":
        return data
    tool = data.get("tool")
    if not is_str_mapping(tool):
        return None
    table = tool.get("repostyle")
    return table if is_str_mapping(table) else None
