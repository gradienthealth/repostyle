"""RS085: a package directory holding more direct modules than its limit."""

from __future__ import annotations

from collections.abc import Iterator
from functools import lru_cache
from pathlib import Path

from repostyle._shared import (
    find_config_file,
    matches_config_glob,
    positive_int,
    relative_to_pyproject,
    repostyle_table,
    string_list,
)
from repostyle.rules._violation import RS_PACKAGE_MODULE_COUNT, Violation

_PACKAGE_MODULE_LIMIT_KEY = "package-module-limit"
_DEFAULT_PACKAGE_MODULE_LIMIT = 30


def check_package_module_count(path: Path) -> Iterator[Violation]:
    """Warns when a module's directory holds too many direct modules.

    The directory's direct `.py` modules are counted whether or not their
    source decodes, leaving out `__init__.py`, modules an `exclude` glob
    matches, file symlinks, and the modules of its subdirectories. A directory
    without `__init__.py`, such as `tests/`, counts the same way. The limit is
    `package-module-limit` (default 30) in the config file above the directory.
    Over the limit, each counted module gets one finding at its first line; a
    directory that cannot be listed gives none. A wide flat package hides its
    structure; subpackages grouped by concept make the boundaries visible and
    enforceable with import contracts.
    """
    if path.suffix != ".py" or path.name == "__init__.py" or path.is_symlink():
        return
    directory = path.parent
    config = find_config_file(directory)
    table = repostyle_table(config)
    limit = positive_int(
        table, _PACKAGE_MODULE_LIMIT_KEY, _DEFAULT_PACKAGE_MODULE_LIMIT
    )
    excludes = string_list(table, "exclude")
    try:
        mtime_ns = directory.stat().st_mtime_ns
        count = _module_count(directory, mtime_ns, config, excludes)
    except OSError:
        return
    if count <= limit:
        return
    name = relative_to_pyproject(directory, config)
    yield Violation(
        1,
        1,
        RS_PACKAGE_MODULE_COUNT,
        f"package '{name}' has {count} modules (limit {limit}); "
        + "group them into subpackages by concept",
    )


@lru_cache(maxsize=256)
def _module_count(
    directory: Path,
    _mtime_ns: int,
    config: Path | None,
    excludes: tuple[str, ...],
) -> int:
    """Counts the direct modules of `directory` that RS085 limits.

    `_mtime_ns` only keys the cache: adding or removing an entry changes the
    directory's modification time. A coarse filesystem timestamp or a restored
    modification time can still reuse an old count within one long-lived
    process.

    Raises:
        OSError: When the directory cannot be listed.
    """
    exclude_table = {"exclude": excludes}
    return sum(
        1
        for sibling in directory.iterdir()
        if sibling.suffix == ".py"
        and sibling.name != "__init__.py"
        and sibling.is_file()
        and not sibling.is_symlink()
        and not matches_config_glob(sibling, config, exclude_table, "exclude")
    )
