"""Finds a repository's repostyle config file and reads its settings.

The settings live in a `repostyle.toml` at its top level, or under
`[tool.repostyle]` in a `pyproject.toml`, so a repository with no Python
packaging -- a Java service, say -- configures the linter the same way.

Each file read is cached on the file's path, keeping only the value for its
current stat, so an edit misses the cache from any caller.
"""

from __future__ import annotations

import functools
import inspect
import os
import tomllib
from collections.abc import Callable, Iterator, Mapping
from pathlib import Path
from typing import Final

from repostyle._config_values import is_str_mapping
from repostyle._scan import scan_cached

type _Stamp = tuple[int, int, int, int, int]
"""A file's device, inode, change time, modification time, and size."""


def cache_by_file[**P, R](function: Callable[P, R]) -> Callable[P, R]:
    """Caches `function` on its arguments, rechecking its leading path's stat.

    The first argument names the file the result derives from. Each argument
    tuple keeps one entry, replaced when that file's stat changes, so an edit,
    a replacement, a permission change, or a creation or deletion misses the
    cache while the cache holds one value per file. Arguments may be passed by
    position or keyword. A call that raises stores nothing and raises again on
    the next lookup.
    """
    return _FileCache(function)


class _FileCache[**P, R]:
    """Keeps the latest stamp and value per argument tuple of a function."""

    def __init__(self, function: Callable[P, R]) -> None:
        self._function = function
        self._signature = inspect.signature(function)
        self._entries: dict[tuple[object, ...], tuple[_Stamp | None, R]] = {}
        _ = functools.update_wrapper(self, function)

    def __call__(self, *args: P.args, **kwargs: P.kwargs) -> R:
        """Returns the cached value while the file is unchanged."""
        bound = self._signature.bind(*args, **kwargs)
        bound.apply_defaults()
        key = tuple(bound.arguments.values())
        stamp = _file_stamp(key[0])
        entry = self._entries.get(key)
        if entry is not None and entry[0] == stamp:
            return entry[1]
        value = self._function(*args, **kwargs)
        self._entries[key] = (stamp, value)
        return value


def _file_stamp(path: object) -> _Stamp | None:
    """Returns the stat fields that change with `path`, or `None` if absent."""
    if not isinstance(path, Path):
        return None
    try:
        status = os.stat(path)
    except OSError:
        return None
    return (
        status.st_dev,
        status.st_ino,
        status.st_ctime_ns,
        status.st_mtime_ns,
        status.st_size,
    )


def find_config_file(start: Path) -> Path | None:
    """Walks up from `start` to the nearest repostyle config file.

    The file is a `repostyle.toml` or a `pyproject.toml`, and its directory is
    the repository root that baselines and package-wide scans are relative to.
    A directory holding both files answers with `repostyle.toml`, the file that
    exists only to configure this linter. Within a scan the answer for a start
    directory is reused, since the files on disk do not change during one; each
    new scan looks again, so a config file that appears between scans is found.
    """
    return _nearest_config_file(_start_directory(start))


def find_project_config(start: Path) -> Path | None:
    """Walks up from `start` to the config file of the project holding it.

    A project's config file holds repostyle settings: a `repostyle.toml`, or a
    `pyproject.toml` with a `[tool.repostyle]` table. A monorepo member whose
    `pyproject.toml` lacks that table stays part of the project above it.

    Returns:
        The config file, or `None` when no config file above `start` holds
        settings.

    Raises:
        ValueError: When a `pyproject.toml` on the way up cannot be read or
            parsed, since whether it bounds a project cannot be told.
    """
    return next(
        (
            config
            for directory in _directories_up(start)
            if (config := _project_config_in(directory)) is not None
        ),
        None,
    )


def is_project_root(directory: Path) -> bool:
    """Reports whether `directory` holds a config file with repostyle settings.

    Such a directory roots a project of its own.

    Raises:
        ValueError: When its `pyproject.toml` cannot be read or parsed.
    """
    return _project_config_in(directory) is not None


def _project_config_in(directory: Path) -> Path | None:
    """Returns the config file in `directory` that holds repostyle settings."""
    return next(
        (
            config
            for config in _config_files_in(directory)
            if config.name == "repostyle.toml" or config_table(config) is not None
        ),
        None,
    )


def repostyle_table(pyproject: Path | None) -> Mapping[str, object]:
    """Reads the repostyle settings from a config file, if any.

    A `repostyle.toml` holds them at its top level; a `pyproject.toml` holds
    them under `[tool.repostyle]`. A missing or settings-free file reads as an
    empty table.

    Raises:
        ValueError: When the file cannot be read or parsed.
    """
    table = config_table(pyproject)
    return table if table is not None else _EMPTY_TABLE


def config_table(config: Path | None) -> Mapping[str, object] | None:
    """Returns the repostyle settings in a config file, or `None` for none.

    Raises:
        ValueError: When the file cannot be read or parsed, since silently
            ignoring its settings would lint with the wrong rules.
    """
    return None if config is None else _read_table(config)


_CONFIG_FILE_NAMES = ("repostyle.toml", "pyproject.toml")
_EMPTY_TABLE: Final[Mapping[str, object]] = {}


@scan_cached
def _nearest_config_file(directory: Path) -> Path | None:
    """Returns the first config file in `directory` or a parent of it."""
    return next(
        (
            present[0]
            for candidate in (directory, *directory.parents)
            if (present := _config_files_in(candidate))
        ),
        None,
    )


def _config_files_in(directory: Path) -> tuple[Path, ...]:
    """Returns the config files `directory` holds, `repostyle.toml` first.

    A symlinked config counts only while its target exists.
    """
    return tuple(
        directory / name for name in _CONFIG_FILE_NAMES if (directory / name).is_file()
    )


def _directories_up(start: Path) -> Iterator[Path]:
    """Yields the directory of `start` and each of its parents."""
    directory = _start_directory(start)
    yield directory
    yield from directory.parents


def _read_table(config: Path) -> Mapping[str, object] | None:
    """Reads the repostyle settings from `config`.

    A file that is gone reads as no settings.

    Raises:
        ValueError: When the file exists but cannot be read, is not UTF-8, or
            is not valid TOML, so the run would otherwise lint with the wrong
            rules.
    """
    try:
        data = _read_toml(config)
    except FileNotFoundError:
        return None
    except UnicodeDecodeError:
        message = f"cannot read {config}: it is not valid UTF-8"
        raise ValueError(message) from None
    except OSError as error:
        message = f"cannot read {config}: {error.strerror}"
        raise ValueError(message) from None
    except tomllib.TOMLDecodeError as error:
        message = f"cannot parse {config}: {error}"
        raise ValueError(message) from None
    if config.name == "repostyle.toml":
        return data
    tool = data.get("tool")
    if not is_str_mapping(tool):
        return None
    table = tool.get("repostyle")
    return table if is_str_mapping(table) else None


def read_toml_text(path: Path) -> Mapping[str, object]:
    """Parses the TOML file at `path` as text read with universal newlines.

    A bare carriage return reads as a line break. A file the strict parse of
    the settings accepts reads the same here, so this shares that cached
    document and reads the file again only when the strict parse rejects it.
    That second read is not cached, so a caller reading a file more than once
    caches its own outcome.

    Raises:
        OSError: When the file is missing or cannot be read.
        UnicodeDecodeError: When the file is not UTF-8.
        tomllib.TOMLDecodeError: When the text is not valid TOML.
    """
    try:
        return _read_toml(path)
    except tomllib.TOMLDecodeError:
        return tomllib.loads(path.read_text(encoding="utf-8"))


@cache_by_file
def _read_toml(path: Path) -> Mapping[str, object]:
    """Parses the TOML file at `path`, cached until the file changes.

    The bytes are parsed as they are, so a bare carriage return line break is
    malformed. Every caller shares the parsed document, so none may change it.

    Raises:
        OSError: When the file is missing or cannot be read.
        UnicodeDecodeError: When the file is not UTF-8.
        tomllib.TOMLDecodeError: When the file is not valid TOML.
    """
    with path.open("rb") as file:
        return tomllib.load(file)


def _start_directory(start: Path) -> Path:
    """Returns `start` resolved, or its directory when it is not one.

    Within a scan the answer is cached by the absolute path, so a relative
    `start` given from two working directories resolves against each.
    """
    return _resolved_directory(start.absolute())


@scan_cached
def _resolved_directory(start: Path) -> Path:
    """Returns absolute `start` resolved, or its directory for a file."""
    resolved = start.resolve()
    return resolved if resolved.is_dir() else resolved.parent
