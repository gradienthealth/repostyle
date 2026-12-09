"""Annotation unwrapping and class-field safety checks for RS079.

Handles parameter/local annotations (`Optional[T]`, `T | None`,
`Union[T, None]`, `Annotated[T, ...]`, and string annotations) and rejects
class-body field annotations containing strings or `ClassVar`/`InitVar` markers
without recursion or uncaught parse exceptions.
"""

from __future__ import annotations

import ast
from collections.abc import Iterator

_DISALLOWED_FIELD_MARKERS = frozenset({"ClassVar", "InitVar"})
_PARSE_ERRORS = (SyntaxError, ValueError, UnicodeError, RecursionError, MemoryError)


def classify_field_annotation(annotation: ast.expr) -> str:
    """Classifies a field annotation as `'field'`, `'kw_only'`, or `'skip'`."""
    if simple_name(annotation) == "KW_ONLY":
        return "kw_only"
    pending: list[ast.AST] = [annotation]
    while pending:
        current = pending.pop()
        if isinstance(current, ast.Constant) and isinstance(current.value, str):
            return "skip"
        if isinstance(current, ast.Name) and current.id in _DISALLOWED_FIELD_MARKERS:
            return "skip"
        if (
            isinstance(current, ast.Attribute)
            and current.attr in _DISALLOWED_FIELD_MARKERS
        ):
            return "skip"
        pending.extend(ast.iter_child_nodes(current))
    return "field"


def dotted_parts(node: ast.expr) -> tuple[str, ...]:
    """Returns the dotted identifier parts of a `Name`/`Attribute` chain."""
    parts: list[str] = []
    current: ast.expr = node
    while isinstance(current, ast.Attribute):
        parts.append(current.attr)
        current = current.value
    if not isinstance(current, ast.Name):
        return ()
    parts.append(current.id)
    parts.reverse()
    return tuple(parts)


def unwrap_optional(annotation: ast.expr | None) -> ast.expr | None:
    """Unwraps string annotations, `Optional`, `T | None`, and `Annotated`."""
    current = annotation
    while current is not None:
        if isinstance(current, ast.Constant) and isinstance(current.value, str):
            current = _parse_annotation_string(current.value)
        elif isinstance(current, ast.BinOp) and isinstance(current.op, ast.BitOr):
            current = _non_none_union_member(_bitor_members(current))
        elif isinstance(current, ast.Subscript):
            unwrapped = _unwrap_subscript_wrapper(current)
            if unwrapped is current:
                return current
            current = unwrapped
        else:
            return current
    return None


def _bitor_members(node: ast.BinOp) -> Iterator[ast.expr]:
    """Yields each branch of a `A | B | C` union expression."""
    pending: list[ast.expr] = [node]
    while pending:
        current = pending.pop()
        if isinstance(current, ast.BinOp) and isinstance(current.op, ast.BitOr):
            pending.append(current.right)
            pending.append(current.left)
        else:
            yield current


def _parse_annotation_string(text: str) -> ast.expr | None:
    """Parses a stringified annotation, returning `None` on failure."""
    try:
        return ast.parse(text, mode="eval").body
    except _PARSE_ERRORS:
        return None


def _unwrap_subscript_wrapper(node: ast.Subscript) -> ast.expr | None:
    """Unwraps `Optional[T]`, `Union[T, None]`, or `Annotated[T, ...]`."""
    wrapper = simple_name(node.value)
    if wrapper == "Optional":
        return None if isinstance(node.slice, ast.Tuple) else node.slice
    if wrapper == "Union":
        members = (
            iter(node.slice.elts)
            if isinstance(node.slice, ast.Tuple)
            else iter((node.slice,))
        )
        return _non_none_union_member(members)
    if wrapper == "Annotated" and isinstance(node.slice, ast.Tuple):
        return node.slice.elts[0] if node.slice.elts else None
    return node


def _non_none_union_member(members: Iterator[ast.expr]) -> ast.expr | None:
    """Returns the unique non-`None` union branch, or `None` if ambiguous."""
    non_none = [member for member in members if not _is_none_expr(member)]
    return non_none[0] if len(non_none) == 1 else None


def _is_none_expr(node: ast.expr) -> bool:
    """Reports whether an annotation expression denotes `None`."""
    return isinstance(node, ast.Constant) and node.value is None


def simple_name(node: ast.expr) -> str | None:
    """Returns the final identifier of a `Name` or `Attribute` expression."""
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    return None
