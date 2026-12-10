"""Shared Python-AST helpers."""

from __future__ import annotations

import ast
from typing import TypeGuard

_ANNOTATION_PARSE_ERRORS = (
    SyntaxError,
    ValueError,
    UnicodeError,
    RecursionError,
    MemoryError,
)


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
