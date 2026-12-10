"""Shared helpers for Python syntax trees and identifiers."""

from __future__ import annotations

import ast
from collections.abc import Iterator
from typing import Final, TypeGuard

_ANNOTATION_PARSE_ERRORS = (
    SyntaxError,
    ValueError,
    UnicodeError,
    RecursionError,
    MemoryError,
)

# A function or method definition, sync or async
FunctionNode = ast.FunctionDef | ast.AsyncFunctionDef

FUNCTION_NODES: Final = (ast.FunctionDef, ast.AsyncFunctionDef)

COMPREHENSION_NODES: Final = (
    ast.ListComp,
    ast.SetComp,
    ast.DictComp,
    ast.GeneratorExp,
)

# A comprehension, which opens its own scope
ComprehensionNode = ast.ListComp | ast.SetComp | ast.DictComp | ast.GeneratorExp

# A definition that opens a function or class scope
ScopeDefNode = FunctionNode | ast.ClassDef

# The definitions that open a function or class scope
SCOPE_DEF_NODES: Final = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)

# The nodes whose fields hold statement lists
STATEMENT_HOLDERS: Final = (ast.stmt, ast.excepthandler, ast.match_case)


def has_decorator(
    node: ast.FunctionDef | ast.AsyncFunctionDef, names: frozenset[str] | set[str]
) -> bool:
    """Reports whether the definition carries a decorator named in `names`.

    Match both the bare (`@override`) and dotted (`@typing.override`) forms,
    comparing only the final attribute name, and see through a decorator call
    (`@cache()`) to the name it applies.
    """
    for decorator in node.decorator_list:
        target = decorator.func if isinstance(decorator, ast.Call) else decorator
        if isinstance(target, ast.Name) and target.id in names:
            return True
        if isinstance(target, ast.Attribute) and target.attr in names:
            return True
    return False


def import_bound_names(node: ast.Import | ast.ImportFrom) -> Iterator[str]:
    """Yields the local names bound by an `import` or `from ... import`."""
    if isinstance(node, ast.Import):
        for alias in node.names:
            yield (alias.asname or alias.name).split(".")[0]
        return
    for alias in node.names:
        if alias.name != "*":
            yield alias.asname or alias.name


def is_dunder(name: str) -> bool:
    """Reports whether a name is a double-underscore special name."""
    return name.startswith("__") and name.endswith("__")


def is_type_alias(node: ast.AST) -> TypeGuard[ast.TypeAlias]:
    """Reports whether `node` is a PEP 695 `type` statement."""
    return isinstance(node, ast.TypeAlias)


def is_type_param(
    node: ast.AST,
) -> TypeGuard[ast.TypeVar | ast.ParamSpec | ast.TypeVarTuple]:
    """Reports whether `node` is a PEP 695 type parameter."""
    return isinstance(node, ast.TypeVar | ast.ParamSpec | ast.TypeVarTuple)


def parse_annotation_string(text: str) -> ast.expr | None:
    """Parses a stringified type annotation, returning `None` on failure."""
    try:
        return ast.parse(text, mode="eval").body
    except _ANNOTATION_PARSE_ERRORS:
        return None


def root_name(node: ast.Attribute) -> str | None:
    """Returns the leftmost `Name` identifier of a dotted attribute chain."""
    current: ast.expr = node.value
    while isinstance(current, ast.Attribute):
        current = current.value
    return current.id if isinstance(current, ast.Name) else None


def simple_name(node: ast.expr) -> str | None:
    """Returns the final identifier of a `Name` or `Attribute` expression."""
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    return None
