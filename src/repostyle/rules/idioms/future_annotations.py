"""The `annotations` future import in projects whose annotations are deferred.

RS087 flags `from __future__ import annotations` in a project targeting Python
3.14 or later, where annotations are already evaluated lazily (PEP 649).
"""

import ast
from collections.abc import Iterator
from pathlib import Path

from repostyle._python_source import parse_python
from repostyle.rules._violation import RS_FUTURE_ANNOTATIONS_IMPORT, Violation
from repostyle.rules.idioms._python_target import has_deferred_annotations


def check_future_annotations_import(path: Path, source: str) -> Iterator[Violation]:
    """Flags `from __future__ import annotations` on Python 3.14 targets.

    Python 3.14 evaluates annotations lazily (PEP 649), so a forward reference
    in an annotation no longer needs the future import, and PEP 749 plans to
    deprecate it. The import still stores every annotation as a string, so
    reading a function's `__annotations__` directly gives strings under the
    import and evaluated objects without it. Reports the `annotations` name of
    each module-level absolute `__future__` import, whether it is aliased or
    imported beside other features; a relative import of a sibling module named
    `__future__` is not a future statement. Runs only on `.py` files when the
    nearest `pyproject.toml` targets Python 3.14 or later, through ruff's
    `target-version` or the lower bound of `requires-python`; a project with no
    known target is skipped.
    """
    tree = parse_python(path, source)
    if tree is None:
        return
    names = [
        alias
        for stmt in tree.body
        if isinstance(stmt, ast.ImportFrom)
        and stmt.level == 0
        and stmt.module == "__future__"
        for alias in stmt.names
        if alias.name == "annotations"
    ]
    if not names or not has_deferred_annotations(path):
        return
    for alias in names:
        yield Violation(
            alias.lineno,
            alias.col_offset + 1,
            RS_FUTURE_ANNOTATIONS_IMPORT,
            "remove the `annotations` future import; Python 3.14 "
            + "defers annotations without it",
        )
