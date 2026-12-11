"""Matches paths against the glob lists of a repostyle config table."""

from collections.abc import Mapping
from fnmatch import fnmatch
from pathlib import Path

from repostyle._config_files import find_config_file, repostyle_table
from repostyle._config_values import string_list
from repostyle._paths import relative_to_pyproject


def dir_matches_config_glob(
    directory: Path, pyproject: Path | None, table: Mapping[str, object], key: str
) -> bool:
    """Reports whether a directory's whole subtree is excluded under `key`.

    Matches the directory's relative POSIX form with a trailing slash appended,
    so a file-oriented glob like `*venv/*` prunes the `venv` directory itself
    before its files are walked, not merely each file once read.

    Returns:
        `True` when a glob under `key` matches `directory`, or `False` when no
        globs are configured.
    """
    globs = string_list(table, key)
    if not globs:
        return False
    relative = relative_to_pyproject(directory, pyproject).rstrip("/") + "/"
    return any(fnmatch(relative, glob) for glob in globs)


def is_excluded(path: Path) -> bool:
    """Reports whether `path` is excluded from scanning by its config table.

    Matches `path` against the `exclude` globs of its nearest config file, a
    `repostyle.toml` or a `pyproject.toml`. An `exclude` match drops the file
    from every rule, not just the RS033 filename rule that `filename-ignore`
    governs.
    """
    config_file = find_config_file(path)
    return matches_config_glob(
        path, config_file, repostyle_table(config_file), "exclude"
    )


def matches_config_glob(
    path: Path, pyproject: Path | None, table: Mapping[str, object], key: str
) -> bool:
    """Reports whether `path` matches any glob configured under `key`.

    Matches `path`, resolved to its POSIX form relative to `pyproject`, against
    each glob configured under `key`.

    Returns:
        `True` when a glob under `key` matches `path`, or `False` when no globs
        are configured.
    """
    globs = string_list(table, key)
    if not globs:
        return False
    relative = relative_to_pyproject(path, pyproject)
    return any(fnmatch(relative, glob) for glob in globs)
