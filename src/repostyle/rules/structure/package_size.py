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

    A directory's direct `.py` modules are counted whether or not their source
    decodes, leaving out `__init__.py`, modules an `exclude` glob matches, file
    symlinks, and the modules of its subdirectories. A directory without
    `__init__.py`, such as `tests/`, counts the same way. The limit is
    `package-module-limit` (default 30) in the config file above the directory.
    Over the limit, every counted module is reported at its first line. A wide
    flat package hides its structure; subpackages grouped by concept make the
    boundaries visible and enforceable with import contracts.
    """
    directories = {path.parent for path, _ in files if path.suffix == ".py"}
    for directory in sorted(directories):
        config = find_config_file(directory)
        limit = positive_int(
            repostyle_table(config),
            _PACKAGE_MODULE_LIMIT_KEY,
            _DEFAULT_PACKAGE_MODULE_LIMIT,
        )
        modules = _counted_modules(directory, config)
        if len(modules) <= limit:
            continue
        name = relative_to_pyproject(directory, config)
        message = (
            f"package '{name}' has {len(modules)} modules (limit {limit}); "
            + "group them into subpackages by concept"
        )
        for module in modules:
            yield module, Violation(1, 1, RS_PACKAGE_MODULE_COUNT, message)


def _counted_modules(directory: Path, config: Path | None) -> tuple[Path, ...]:
    """Returns the direct modules of `directory` that count toward its limit.

    A module counts whether or not its source decodes. `__init__.py`, a module
    an `exclude` glob matches, and a symlink to a file elsewhere do not count.
    """
    table = repostyle_table(config)
    return tuple(
        sorted(
            path
            for path in directory.iterdir()
            if path.suffix == ".py"
            and path.name != "__init__.py"
            and path.is_file()
            and not path.is_symlink()
            and not matches_config_glob(path, config, table, "exclude")
        )
    )
