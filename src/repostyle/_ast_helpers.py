"""Shared Python-AST helpers."""

from __future__ import annotations

import ast
from typing import Protocol, TypeGuard

_ANNOTATION_PARSE_ERRORS = (
    SyntaxError,
    ValueError,
    UnicodeError,
    RecursionError,
    MemoryError,
)
_TYPE_ALIAS_CLS: object = getattr(ast, "TypeAlias", None)
_TYPE_PARAM_CLASSES: tuple[type, ...] = tuple(
    cls
    for attr in ("TypeVar", "ParamSpec", "TypeVarTuple")
    if isinstance(cls := getattr(ast, attr, None), type)
)


class TypeAliasNode(Protocol):
    """PEP 695 `type X = ...` AST node added in Python 3.12."""

    name: ast.Name
    type_params: list[ast.AST]
    value: ast.expr
    lineno: int
    col_offset: int


class TypeParamNode(Protocol):
    """PEP 695 type-parameter AST node added in Python 3.12."""

    name: str
    lineno: int
    col_offset: int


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


def is_type_alias(node: ast.AST) -> TypeGuard[TypeAliasNode]:
    """Reports whether `node` is a Python 3.12+ `ast.TypeAlias`."""
    return isinstance(_TYPE_ALIAS_CLS, type) and isinstance(node, _TYPE_ALIAS_CLS)


def is_type_param(node: ast.AST) -> TypeGuard[TypeParamNode]:
    """Reports whether `node` is a Python 3.12+ PEP 695 type parameter."""
    return bool(_TYPE_PARAM_CLASSES) and isinstance(node, _TYPE_PARAM_CLASSES)


def parse_annotation_string(text: str) -> ast.expr | None:
    """Parses a stringified type annotation, returning `None` on failure."""
    try:
        return ast.parse(text, mode="eval").body
    except _ANNOTATION_PARSE_ERRORS:
        return None
