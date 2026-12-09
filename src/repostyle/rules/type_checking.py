"""Standard-library imports guarded by `TYPE_CHECKING` on deferred annotations.

RS083 flags a module-level `if TYPE_CHECKING:` block that imports only from the
standard library in a project targeting Python 3.14 or later. Annotations are
evaluated lazily there (PEP 649), so the guard saves no import that matters and
only adds a block for readers to skip.
"""

from __future__ import annotations

import ast
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Final

from repostyle._shared import EMPTY_LINES, parse_python
from repostyle.rules._python_target import target_minor
from repostyle.rules._violation import RS_STDLIB_TYPE_CHECKING_IMPORT, Violation

_DEFERRED_ANNOTATIONS_MINOR: Final = 14


def check_stdlib_type_checking_import(path: Path, source: str) -> Iterator[Violation]:
    """Flags `TYPE_CHECKING` blocks that import only from the standard library.

    Reports a module-level `if TYPE_CHECKING:` or `if typing.TYPE_CHECKING:`
    block with no `else` branch whose body holds only absolute `import` and
    `from ... import` statements of standard-library modules, other than
    `__future__`. Runs only when the nearest `pyproject.toml` targets Python
    3.14 or later, through ruff's `target-version` or the lower bound of
    `requires-python`. A block that also imports a third-party or first-party
    module is left alone, since that guard may still avoid an import cycle or
    an import cost.
    """
    for block in _stdlib_blocks(path, source):
        yield Violation(
            block.lineno,
            block.col_offset + 1,
            RS_STDLIB_TYPE_CHECKING_IMPORT,
            "move these standard-library imports out of `if TYPE_CHECKING:`; "
            + "annotations are deferred on Python 3.14",
        )


def fix_stdlib_type_checking_import(
    path: Path, source: str, skip_lines: frozenset[int] = EMPTY_LINES
) -> str:
    """Hoists each flagged block's imports to module level.

    Replaces the `if TYPE_CHECKING:` line and its indented body with the body
    dedented, keeping comments inside the block. A block whose body starts on
    the `if` line, and a block whose line is in `skip_lines`, is left as is.
    The `TYPE_CHECKING` import may become unused; ruff's F401 fix removes it.
    """
    lines = source.splitlines(keepends=True)
    blocks = [
        block
        for block in _stdlib_blocks(path, source)
        if block.lineno not in skip_lines and block.body[0].lineno > block.lineno
    ]
    for block in reversed(blocks):
        end = block.end_lineno or block.lineno
        indent = block.body[0].col_offset
        body = [_dedent(line, indent) for line in lines[block.lineno : end]]
        lines[block.lineno - 1 : end] = body
    return "".join(lines)


def _dedent(line: str, indent: int) -> str:
    """Removes up to `indent` leading spaces from `line`."""
    stripped = line.lstrip(" ")
    removed = min(indent, len(line) - len(stripped))
    return line[removed:]


def _stdlib_blocks(path: Path, source: str) -> tuple[ast.If, ...]:
    """Returns the module-level guards that import only standard modules."""
    if path.suffix != ".py":
        return ()
    minor = target_minor(path)
    if minor is None or minor < _DEFERRED_ANNOTATIONS_MINOR:
        return ()
    tree = parse_python(path, source)
    if tree is None:
        return ()
    return tuple(
        stmt
        for stmt in tree.body
        if isinstance(stmt, ast.If)
        and _is_type_checking_test(stmt.test)
        and not stmt.orelse
        and all(_imports_only_stdlib(child) for child in stmt.body)
    )


def _imports_only_stdlib(stmt: ast.stmt) -> bool:
    """Reports whether `stmt` is an absolute import of standard modules."""
    if isinstance(stmt, ast.Import):
        return all(_is_stdlib(alias.name) for alias in stmt.names)
    if isinstance(stmt, ast.ImportFrom):
        return stmt.level == 0 and stmt.module is not None and _is_stdlib(stmt.module)
    return False


def _is_stdlib(module: str) -> bool:
    """Reports whether `module` belongs to the standard library."""
    top = module.partition(".")[0]
    return top != "__future__" and top in sys.stdlib_module_names


def _is_type_checking_test(test: ast.expr) -> bool:
    """Reports whether `test` reads a `TYPE_CHECKING` flag."""
    if isinstance(test, ast.Name):
        return test.id == "TYPE_CHECKING"
    return isinstance(test, ast.Attribute) and test.attr == "TYPE_CHECKING"
