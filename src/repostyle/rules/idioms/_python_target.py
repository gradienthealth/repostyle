"""Reads the lowest Python version a `pyproject.toml` targets."""

import re
import tomllib
from pathlib import Path
from typing import Final

from repostyle._config_files import cache_by_file, read_toml_text
from repostyle._config_values import is_str_mapping

_DEFERRED_ANNOTATIONS_MINOR: Final = 14
_RUFF_TARGET: Final = re.compile(r"py3(\d+)")
_LOWER_BOUND: Final = re.compile(r"(?:>=|~=|==|>)\s*3\.(\d+)")


def has_deferred_annotations(path: Path) -> bool:
    """Reports whether the project at `path` targets Python 3.14 or later.

    Python 3.14 evaluates annotations lazily (PEP 649). The target is the
    lowest Python 3 minor version the nearest `pyproject.toml` above `path`
    declares: ruff's `target-version` wins when set; otherwise the highest
    lower bound in `requires-python` (`>=`, `>`, `~=`, or `==`) counts. A
    project that declares neither has no known target and answers `False`.
    """
    start = path.resolve()
    minor = _target_minor_from(start if start.is_dir() else start.parent)
    return minor is not None and minor >= _DEFERRED_ANNOTATIONS_MINOR


def _target_minor_from(directory: Path) -> int | None:
    """Returns the target minor version for the nearest `pyproject.toml`."""
    for candidate in (directory, *directory.parents):
        pyproject = candidate / "pyproject.toml"
        if pyproject.is_file():
            return _read_target_minor(pyproject)
    return None


@cache_by_file
def _read_target_minor(pyproject: Path) -> int | None:
    """Returns the target minor version one `pyproject.toml` declares.

    A file that cannot be read, decoded, or parsed declares none.
    """
    try:
        data = read_toml_text(pyproject)
    except OSError:
        return None
    except (UnicodeDecodeError, tomllib.TOMLDecodeError):
        return None
    tool = data.get("tool")
    ruff = tool.get("ruff") if is_str_mapping(tool) else None
    target = ruff.get("target-version") if is_str_mapping(ruff) else None
    if isinstance(target, str) and (match := _RUFF_TARGET.fullmatch(target)):
        return int(match.group(1))
    project = data.get("project")
    requires = project.get("requires-python") if is_str_mapping(project) else None
    if not isinstance(requires, str):
        return None
    bounds = [int(minor) for minor in _LOWER_BOUND.findall(requires)]
    return max(bounds) if bounds else None
