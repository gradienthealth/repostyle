"""Standard-library imports guarded by `TYPE_CHECKING` on deferred annotations.

RS083 flags a module-level `if TYPE_CHECKING:` block that imports only from the
standard library in a project targeting Python 3.14 or later. Annotations are
evaluated lazily there (PEP 649), so a name used only in annotations needs no
guard, and the block only adds indentation for readers to skip.
"""

from __future__ import annotations

import ast
import builtins
import re
from collections import Counter
from collections.abc import Iterator
from pathlib import Path
from typing import Final

from repostyle._shared import EMPTY_LINES, parse_python
from repostyle.rules._python_target import target_minor
from repostyle.rules._violation import RS_STDLIB_TYPE_CHECKING_IMPORT, Violation

_DEFERRED_ANNOTATIONS_MINOR: Final = 14
_TYPING_MODULES: Final = frozenset({"typing", "typing_extensions"})
# Standard modules present on every supported Python and platform, whose
# members import everywhere and which act on nothing when imported. Hoisting an
# import of any other module could fail at runtime on some platform or version,
# so the rule leaves those guards alone.
_PORTABLE_MODULES: Final = frozenset(
    {
        "abc",
        "argparse",
        "collections",
        "collections.abc",
        "contextlib",
        "dataclasses",
        "datetime",
        "decimal",
        "enum",
        "fractions",
        "functools",
        "io",
        "ipaddress",
        "itertools",
        "json",
        "logging",
        "numbers",
        "pathlib",
        "re",
        "string",
        "types",
        "typing",
        "uuid",
        "zoneinfo",
    }
)
_BUILTIN_NAMES: Final = frozenset(dir(builtins))
_FIXABLE_HEADER: Final = re.compile(r"if (?:typing\.)?TYPE_CHECKING:[ ]*\r?\n?")
_PHYSICAL_LINE: Final = re.compile(r"[^\r\n]*(?:\r\n|\r|\n)|[^\r\n]+$")


def check_stdlib_type_checking_import(path: Path, source: str) -> Iterator[Violation]:
    """Flags `TYPE_CHECKING` blocks that import only portable standard modules.

    Reports a module-level `if TYPE_CHECKING:` or `if typing.TYPE_CHECKING:`
    block with no `else` branch whose body holds only absolute imports from a
    fixed set of standard modules that import on every supported platform and
    version, such as `collections.abc`, `pathlib`, and `datetime`. The flag
    must be `TYPE_CHECKING` imported from `typing` or `typing_extensions`, and
    each name the flag and the imports bind must be bound nowhere else in the
    module, so hoisting the imports changes no binding. Runs only when the
    nearest `pyproject.toml` targets Python 3.14 or later, through ruff's
    `target-version` or the lower bound of `requires-python`. A module with a
    wildcard import is skipped, since its bindings are unknown.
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

    Replaces the `if TYPE_CHECKING:` line and its suite with the suite
    dedented, keeping comments inside it. Rewrites only a block whose header is
    exactly `if TYPE_CHECKING:` or `if typing.TYPE_CHECKING:` on its own line
    and whose suite is indented with spaces; any other block, and a block whose
    line is in `skip_lines`, is left for a person. The `TYPE_CHECKING` import
    may become unused; ruff's F401 fix removes it.
    """
    lines = _PHYSICAL_LINE.findall(source)
    for block in reversed(_stdlib_blocks(path, source)):
        if block.lineno in skip_lines:
            continue
        end = _suite_end(lines, block)
        indent = " " * block.body[0].col_offset
        suite = lines[block.lineno : end]
        if not _FIXABLE_HEADER.fullmatch(lines[block.lineno - 1]) or any(
            line.strip() and not line.startswith(indent) for line in suite
        ):
            continue
        lines[block.lineno - 1 : end] = [line.removeprefix(indent) for line in suite]
    return "".join(lines)


def _stdlib_blocks(path: Path, source: str) -> tuple[ast.If, ...]:
    """Returns the module-level guards that import only portable modules."""
    if path.suffix != ".py":
        return ()
    minor = target_minor(path)
    if minor is None or minor < _DEFERRED_ANNOTATIONS_MINOR:
        return ()
    tree = parse_python(path, source)
    if tree is None:
        return ()
    bindings = _binding_counts(tree)
    if bindings["*"]:
        return ()
    flags = _type_checking_flags(tree, bindings)
    return tuple(
        stmt
        for stmt in tree.body
        if isinstance(stmt, ast.If)
        and _reads_flag(stmt.test, flags)
        and not stmt.orelse
        and all(_imports_portably(child, bindings) for child in stmt.body)
    )


def _binding_counts(tree: ast.Module) -> Counter[str]:
    """Counts every binding of every name anywhere in the module.

    Counts assignments, deletions, imports (`*` for a wildcard), definitions,
    and `global` or `nonlocal` declarations, in every scope, so a name counted
    once is bound by exactly one statement.
    """
    counts: Counter[str] = Counter()
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store | ast.Del):
            counts[node.id] += 1
        elif isinstance(node, ast.Import | ast.ImportFrom):
            counts.update(_alias_binding(alias) for alias in node.names)
        elif isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
            counts[node.name] += 1
        elif isinstance(node, ast.Global | ast.Nonlocal):
            counts.update(node.names)
    return counts


def _imports_portably(stmt: ast.stmt, bindings: Counter[str]) -> bool:
    """Reports whether `stmt` imports portable modules into unused names.

    A name is unused when nothing else in the module binds it and it is not a
    builtin, so the hoisted import shadows nothing.
    """
    if isinstance(stmt, ast.Import):
        modules = [alias.name for alias in stmt.names]
    elif isinstance(stmt, ast.ImportFrom) and stmt.level == 0 and stmt.module:
        modules = [stmt.module]
    else:
        return False
    names = [_alias_binding(alias) for alias in stmt.names]
    return (
        all(module in _PORTABLE_MODULES for module in modules)
        and all(bindings[name] == 1 for name in names)
        and _BUILTIN_NAMES.isdisjoint(names)
    )


def _alias_binding(alias: ast.alias) -> str:
    """Returns the name an import alias binds."""
    return alias.asname or alias.name.partition(".")[0]


def _reads_flag(test: ast.expr, flags: frozenset[str]) -> bool:
    """Reports whether `test` reads a module `TYPE_CHECKING` flag."""
    if isinstance(test, ast.Name):
        return test.id in flags
    return (
        isinstance(test, ast.Attribute)
        and isinstance(test.value, ast.Name)
        and f"{test.value.id}.{test.attr}" in flags
    )


def _suite_end(lines: list[str], block: ast.If) -> int:
    """Returns the line after a block's suite, trailing comments included.

    The AST ends the suite at its last statement. Comments indented at least to
    the suite that follow it, across blank lines, belong to it too, so they
    move with the imports instead of staying at their old depth.
    """
    end = block.end_lineno or block.lineno
    indent = " " * block.body[0].col_offset
    scan = end
    while scan < len(lines):
        line = lines[scan]
        if line.startswith(indent) and line.lstrip(" ").startswith("#"):
            end = scan = scan + 1
        elif not line.strip():
            scan += 1
        else:
            break
    return end


def _type_checking_flags(tree: ast.Module, bindings: Counter[str]) -> frozenset[str]:
    """Returns the spellings of a `typing.TYPE_CHECKING` the module binds once.

    The answer holds `TYPE_CHECKING` for an absolute `from typing import
    TYPE_CHECKING` and `typing.TYPE_CHECKING` for an `import typing`, either
    from `typing_extensions` too.
    """
    flags: set[str] = set()
    for stmt in tree.body:
        if isinstance(stmt, ast.ImportFrom) and stmt.level == 0:
            if stmt.module in _TYPING_MODULES:
                flags.update(
                    alias.name
                    for alias in stmt.names
                    if alias.name == "TYPE_CHECKING" and alias.asname is None
                )
        elif isinstance(stmt, ast.Import):
            flags.update(
                f"{alias.name}.TYPE_CHECKING"
                for alias in stmt.names
                if alias.name in _TYPING_MODULES and alias.asname is None
            )
    return frozenset(flag for flag in flags if bindings[flag.partition(".")[0]] == 1)
