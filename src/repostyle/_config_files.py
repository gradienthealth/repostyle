"""Finds a repository's repostyle config file and reads its settings.

The settings live in a `repostyle.toml` at its top level, or under
`[tool.repostyle]` in a `pyproject.toml`, so a repository with no Python
packaging -- a Java service, say -- configures the linter the same way.

Every lookup is cached on the file or directory it reads plus that entry's
modification time and size, so an edit misses the cache from any caller.
"""

from __future__ import annotations

import functools
import os
import tomllib
from collections.abc import Callable, Iterator, Mapping
from pathlib import Path
from typing import Final

from repostyle._config_values import is_str_mapping


def cache_by_file[F: Path | None, *Ts, R](
    function: Callable[[F, *Ts], R],
) -> Callable[[F, *Ts], R]:
    """Caches `function` on its leading path plus that path's stamp.

    A changed, created, or deleted file misses the cache, so a long-lived
    process sees an edit without being told. A call that raises caches nothing
    and raises again on the next lookup.
    """

    @functools.cache
    def stamped(path: F, _stamp: tuple[int, int] | None, /, *args: *Ts) -> R:
        return function(path, *args)

    @functools.wraps(function)
    def lookup(path: F, /, *args: *Ts) -> R:
        return stamped(path, _file_stamp(path), *args)

    return lookup


def _file_stamp(path: Path | None) -> tuple[int, int] | None:
    """Returns `(st_mtime_ns, st_size)` for `path`, or `None` when absent."""
    if path is None:
        return None
    try:
        status = os.stat(path)
    except OSError:
        return None
    return status.st_mtime_ns, status.st_size


def find_config_file(start: Path) -> Path | None:
    """Walks up from `start` to the nearest repostyle config file.

    The file is a `repostyle.toml` or a `pyproject.toml`, and its directory is
    the repository root that baselines and package-wide scans are relative to.
    A directory holding both files answers with `repostyle.toml`, the file that
    exists only to configure this linter.
    """
    return next(
        (
            present[0]
            for directory in _directories_up(start)
            if (present := _config_files_in(directory))
        ),
        None,
    )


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
        ValueError: When its `pyproject.toml` is not UTF-8.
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
    return None if config is None else _read_table(config)


_CONFIG_FILE_NAMES = ("repostyle.toml", "pyproject.toml")
_EMPTY_TABLE: Final[Mapping[str, object]] = {}


@cache_by_file
def _config_files_in(directory: Path) -> tuple[Path, ...]:
    """Returns the config files `directory` holds, `repostyle.toml` first.

    Keyed on the directory's own stamp, which changes when an entry is added or
    removed.
    """
    return tuple(
        directory / name for name in _CONFIG_FILE_NAMES if (directory / name).is_file()
    )


def _directories_up(start: Path) -> Iterator[Path]:
    """Yields the directory of `start` and each of its parents."""
    start = start.resolve()
    directory = start if start.is_dir() else start.parent
    yield directory
    yield from directory.parents


@cache_by_file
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
