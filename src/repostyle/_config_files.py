"""Finds a repository's repostyle config file and reads its settings.

The settings live in a `repostyle.toml` at its top level, or under
`[tool.repostyle]` in a `pyproject.toml`, so a repository with no Python
packaging -- a Java service, say -- configures the linter the same way.

Lookups are remembered for one run, opened with `config_run`; outside a run
each call reads the files afresh.
"""

from __future__ import annotations

import tomllib
from collections.abc import Generator, Mapping
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
from typing import Final

from repostyle._config_values import is_str_mapping


@contextmanager
def config_run() -> Generator[None]:
    """Shares one memory of config files across everything a run looks up.

    The memory ends with the outermost block, so a later run reads edited files
    afresh; a block inside an open run joins it.
    """
    if _ACTIVE_RUN.get() is not None:
        yield
        return
    token = _ACTIVE_RUN.set(_ConfigLookups())
    try:
        yield
    finally:
        _ACTIVE_RUN.reset(token)


def find_config_file(start: Path) -> Path | None:
    """Walks up from `start` to the nearest repostyle config file.

    The file is a `repostyle.toml` or a `pyproject.toml`, and its directory is
    the repository root that baselines and package-wide scans are relative to.
    A directory holding both files answers with `repostyle.toml`, the file that
    exists only to configure this linter.
    """
    return _lookups().nearest(_directory_of(start))


def find_project_config(start: Path) -> Path | None:
    """Walks up from `start` to the config file of the project holding it.

    A project's config file holds repostyle settings: a `repostyle.toml`, or a
    `pyproject.toml` with a `[tool.repostyle]` table. A monorepo member whose
    `pyproject.toml` lacks that table stays part of the project above it.

    Returns:
        The config file, or `None` when no config file above `start` holds
        settings.

    Raises:
        ValueError: When a `pyproject.toml` on the way up is not UTF-8, since
            whether it bounds a project cannot be told.
    """
    return _lookups().project(_directory_of(start))


def is_project_root(directory: Path) -> bool:
    """Reports whether `directory` holds a config file with repostyle settings.

    Such a directory roots a project of its own.

    Raises:
        ValueError: When its `pyproject.toml` is not UTF-8.
    """
    return _lookups().project_config_in(directory) is not None


def repostyle_table(pyproject: Path | None) -> Mapping[str, object]:
    """Reads the repostyle settings from a config file, if any.

    A `repostyle.toml` holds them at its top level; a `pyproject.toml` holds
    them under `[tool.repostyle]`. A missing, unparsable, or settings-free file
    reads as an empty table.

    Raises:
        ValueError: When the file is not UTF-8.
    """
    table = config_table(pyproject)
    return table if table is not None else _EMPTY_TABLE


def config_table(config: Path | None) -> Mapping[str, object] | None:
    """Returns the repostyle settings in a config file, or `None` for none.

    Raises:
        ValueError: When the file is not UTF-8, so its settings cannot be read
            and silently ignoring them would lint with the wrong rules.
    """
    return None if config is None else _lookups().table(config)


class _ConfigLookups:
    """Remembers config files and their settings for one run."""

    def __init__(self) -> None:
        self._nearest: dict[Path, Path | None] = {}
        self._projects: dict[Path, Path | None] = {}
        self._tables: dict[Path, Mapping[str, object] | None] = {}

    def nearest(self, directory: Path) -> Path | None:
        """Returns the nearest config file at or above `directory`."""
        if directory not in self._nearest:
            found = next(
                (
                    directory / name
                    for name in _CONFIG_FILE_NAMES
                    if (directory / name).is_file()
                ),
                None,
            )
            if found is None and directory.parent != directory:
                found = self.nearest(directory.parent)
            self._nearest[directory] = found
        return self._nearest[directory]

    def project(self, directory: Path) -> Path | None:
        """Returns the project config file at or above `directory`."""
        if directory not in self._projects:
            found = self.project_config_in(directory)
            if found is None and directory.parent != directory:
                found = self.project(directory.parent)
            self._projects[directory] = found
        return self._projects[directory]

    def project_config_in(self, directory: Path) -> Path | None:
        """Returns the config file in `directory` that holds settings."""
        config = directory / "repostyle.toml"
        if config.is_file():
            return config
        config = directory / "pyproject.toml"
        return config if self.table(config) is not None else None

    def table(self, config: Path) -> Mapping[str, object] | None:
        """Returns the settings `config` holds, reading it once."""
        if config not in self._tables:
            self._tables[config] = _read_table(config)
        return self._tables[config]


_ACTIVE_RUN: Final[ContextVar[_ConfigLookups | None]] = ContextVar(
    "repostyle_config_run", default=None
)
_CONFIG_FILE_NAMES = ("repostyle.toml", "pyproject.toml")
_EMPTY_TABLE: Final[Mapping[str, object]] = {}


def _directory_of(start: Path) -> Path:
    start = start.resolve()
    return start if start.is_dir() else start.parent


def _lookups() -> _ConfigLookups:
    """Returns the active run's lookups, or fresh ones outside a run."""
    return _ACTIVE_RUN.get() or _ConfigLookups()


def _read_table(config: Path) -> Mapping[str, object] | None:
    """Reads the repostyle settings from `config`.

    Raises:
        ValueError: When the file is not UTF-8.
    """
    try:
        data = tomllib.loads(config.read_text(encoding="utf-8"))
    except UnicodeDecodeError:
        message = f"cannot read {config}: it is not valid UTF-8"
        raise ValueError(message) from None
    except (OSError, tomllib.TOMLDecodeError):
        return None
    if config.name == "repostyle.toml":
        return data
    tool = data.get("tool")
    if not is_str_mapping(tool):
        return None
    table = tool.get("repostyle")
    return table if is_str_mapping(table) else None
