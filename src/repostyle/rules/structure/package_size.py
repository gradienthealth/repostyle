"""RS085: a package directory holding more direct modules than its limit."""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from pathlib import Path

from repostyle._shared import (
    find_config_file,
    matches_config_glob,
    positive_int,
    relative_to_pyproject,
    repostyle_table,
)
from repostyle.rules._violation import RS_PACKAGE_MODULE_COUNT, Violation

_PACKAGE_MODULE_LIMIT_KEY = "package-module-limit"
_DEFAULT_PACKAGE_MODULE_LIMIT = 30


def check_package_module_count(
    files: Sequence[tuple[Path, str]],
) -> Iterator[tuple[Path, Violation]]:
    """Warns on each module of a directory holding too many direct modules.

    A directory's direct `.py` modules are counted, leaving out `__init__.py`,
    modules an `exclude` glob matches, and the modules of its subdirectories. A
    directory without `__init__.py`, such as `tests/`, counts the same way.
    When the count exceeds `package-module-limit` (default 30), every module in
    the directory is reported at its first line, so a change that touches or
    adds one of them sees the finding. A wide flat package hides its structure;
    subpackages grouped by concept make the boundaries visible and enforceable
    with import contracts.
    """
    for directory, modules in _modules_by_directory(files).items():
        config = find_config_file(modules[0])
        limit = positive_int(
            repostyle_table(config),
            _PACKAGE_MODULE_LIMIT_KEY,
            _DEFAULT_PACKAGE_MODULE_LIMIT,
        )
        if len(modules) <= limit:
            continue
        name = relative_to_pyproject(directory, config)
        message = (
            f"package '{name}' has {len(modules)} modules (limit {limit}); "
            + "group them into subpackages by concept"
        )
        for module in modules:
            yield module, Violation(1, 1, RS_PACKAGE_MODULE_COUNT, message)


def _modules_by_directory(
    files: Sequence[tuple[Path, str]],
) -> dict[Path, list[Path]]:
    """Groups the counted Python modules by their parent directory."""
    grouped: dict[Path, list[Path]] = {}
    for path, _ in files:
        if (
            path.suffix == ".py"
            and path.name != "__init__.py"
            and not _is_excluded(path)
        ):
            grouped.setdefault(path.parent, []).append(path)
    return grouped


def _is_excluded(path: Path) -> bool:
    """Reports whether a `[tool.repostyle] exclude` glob matches `path`."""
    config = find_config_file(path)
    return matches_config_glob(path, config, repostyle_table(config), "exclude")
