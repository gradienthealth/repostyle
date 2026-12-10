"""Standard-library imports guarded by `TYPE_CHECKING` on deferred annotations.

RS083 flags a module-level `if TYPE_CHECKING:` block that imports only from the
standard library in a project targeting Python 3.14 or later. Annotations are
evaluated lazily there (PEP 649), so a name used only in annotations needs no
guard, and the block only adds indentation for readers to skip.
"""

from __future__ import annotations

import ast
import builtins
from collections import Counter
from collections.abc import Iterator
from pathlib import Path
from typing import Final

from repostyle._shared import parse_python, walk_tree
from repostyle.rules._violation import RS_STDLIB_TYPE_CHECKING_IMPORT, Violation
from repostyle.rules.idioms._python_target import target_minor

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
    }
)
_BUILTIN_NAMES: Final = frozenset(dir(builtins))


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
    spellings = _type_checking_spellings(tree)
    guards = [
        stmt
        for stmt in tree.body
        if isinstance(stmt, ast.If)
        and not stmt.orelse
        and _reads_flag(stmt.test, spellings)
    ]
    # Most modules have no guard, so the whole-module binding count runs only
    # once a candidate turns up.
    if not guards:
        return ()
    bindings = _binding_counts(tree)
    if bindings["*"]:
        return ()
    flags = frozenset(
        flag for flag in spellings if bindings[flag.partition(".")[0]] == 1
    )
    return tuple(
        stmt
        for stmt in guards
        if _reads_flag(stmt.test, flags)
        and all(_imports_portably(child, bindings) for child in stmt.body)
    )


def _binding_counts(tree: ast.Module) -> Counter[str]:
    """Counts every binding of every name anywhere in the module.

    Counts assignments, deletions, imports (`*` for a wildcard), definitions,
    pattern captures, `except ... as` names, and `global` or `nonlocal`
    declarations, in every scope, so a name counted once is bound by exactly
    one statement.
    """
    return Counter(name for node in walk_tree(tree) for name in _node_bindings(node))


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


def _node_bindings(node: ast.AST) -> tuple[str, ...]:
    """Returns the names one AST node binds, `*` for a wildcard import."""
    if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store | ast.Del):
        names: tuple[str | None, ...] = (node.id,)
    elif isinstance(node, ast.Import | ast.ImportFrom):
        names = tuple(_alias_binding(alias) for alias in node.names)
    elif isinstance(node, ast.Global | ast.Nonlocal):
        names = tuple(node.names)
    elif isinstance(node, ast.MatchMapping):
        names = (node.rest,)
    elif isinstance(
        node,
        ast.FunctionDef
        | ast.AsyncFunctionDef
        | ast.ClassDef
        | ast.MatchAs
        | ast.MatchStar
        | ast.ExceptHandler,
    ):
        names = (node.name,)
    else:
        names = ()
    return tuple(name for name in names if name)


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


def _type_checking_spellings(tree: ast.Module) -> frozenset[str]:
    """Returns the spellings of `typing.TYPE_CHECKING` the module imports.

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
    return frozenset(flags)
