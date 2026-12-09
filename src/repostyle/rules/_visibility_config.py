"""Configuration readers for the package-wide visibility rules."""

from __future__ import annotations

import tomllib
from collections.abc import Mapping
from functools import lru_cache
from pathlib import Path

from repostyle._shared import (
    find_config_file,
    is_object_list,
    is_str_mapping,
    repostyle_table,
)


@lru_cache(maxsize=128)
def entry_point_names(anchor: Path) -> tuple[str, ...]:
    """Lists the functions `[project.scripts]` names as entry points.

    The table is read from the `pyproject.toml` in the config file's directory,
    whether repostyle's settings live in that file or in a `repostyle.toml`
    beside it.
    """
    config = find_config_file(anchor)
    if config is None:
        return ()
    pyproject = config.parent / "pyproject.toml"
    project = _load_pyproject(pyproject).get("project")
    if not is_str_mapping(project):
        return ()
    scripts = project.get("scripts")
    if not is_str_mapping(scripts):
        return ()
    return tuple(
        target.rsplit(":", 1)[1].split(".", 1)[0]
        for target in scripts.values()
        if isinstance(target, str) and ":" in target
    )


def public_decorators(anchor: Path) -> frozenset[str]:
    """Reads the `public-decorators` allowlist from the file's pyproject."""
    pyproject = find_config_file(anchor)
    if pyproject is None:
        return frozenset()
    return frozenset(_string_list(pyproject, "public-decorators"))


@lru_cache(maxsize=128)
def public_modules(pyproject: Path) -> tuple[str, ...]:
    """Reads the `public-modules` glob list from a pyproject file."""
    return _string_list(pyproject, "public-modules")


def public_names(anchor: Path | None) -> tuple[str, ...]:
    """Reads the `public-names` allowlist from the anchor's pyproject."""
    pyproject = find_config_file(anchor) if anchor is not None else None
    return _string_list(pyproject, "public-names") if pyproject is not None else ()


@lru_cache(maxsize=128)
def _load_pyproject(pyproject: Path) -> Mapping[str, object]:
    try:
        return tomllib.loads(pyproject.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError):
        return {}


@lru_cache(maxsize=128)
def _string_list(pyproject: Path, key: str) -> tuple[str, ...]:
    """Returns a configured list-of-strings setting, empty when it is unset."""
    value = repostyle_table(pyproject).get(key, [])
    return tuple(str(entry) for entry in value) if is_object_list(value) else ()
