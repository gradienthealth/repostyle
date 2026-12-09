"""Annotation expression unwrapping and container-element parsing for RS079.

Extracts inner type expressions from stringified annotations, `Optional[T]`,
`T | None`, `Union[T, None]`, `Annotated[T, ...]`, and typed iterable generics
such as `Sequence[Record]` or `tuple[Record, ...]` without recursive calls that
could hit Python's recursion limit on deep annotations.
"""

from __future__ import annotations

import ast
from collections.abc import Iterator

_CONTAINER_MODULES = frozenset(
    {"abc", "builtins", "collections", "typing", "typing_extensions"}
)
_ITERABLE_CONTAINERS = frozenset(
    {
        "AbstractSet",
        "Collection",
        "FrozenSet",
        "Iterable",
        "Iterator",
        "List",
        "MutableSequence",
        "MutableSet",
        "Sequence",
        "Set",
        "Tuple",
        "frozenset",
        "list",
        "set",
        "tuple",
    }
)
_REMOVAL_MARKERS = frozenset({"ClassVar", "InitVar"})
_TUPLE_CONTAINERS = frozenset({"Tuple", "tuple"})


def classify_field_annotation(annotation: ast.expr) -> str:
    """Classifies a class-body annotation as field, removal, or unsure."""
    current = _unwrap_string(annotation)
    if current is None:
        return "unsure"
    target = current.value if isinstance(current, ast.Subscript) else current
    name = simple_name(target)
    if name == "KW_ONLY":
        return "kw_only"
    if name in _REMOVAL_MARKERS:
        return "remove"
    if _mentions_removal_marker(current):
        return "unsure"
    return "field"


def iterable_element_expr(node: ast.expr) -> ast.expr | None:
    """Returns the element type expression of a recognized iterable generic."""
    if not isinstance(node, ast.Subscript):
        return None
    container = _container_name(node.value)
    if container is None:
        return None
    if container in _TUPLE_CONTAINERS:
        return _tuple_element_expr(node.slice)
    return None if isinstance(node.slice, ast.Tuple) else node.slice


def _container_name(node: ast.expr) -> str | None:
    """Returns a recognized iterable container name, or `None`."""
    if isinstance(node, ast.Name) and node.id in _ITERABLE_CONTAINERS:
        return node.id
    if isinstance(node, ast.Attribute) and node.attr in _ITERABLE_CONTAINERS:
        parts = dotted_parts(node)
        if parts and parts[0] in _CONTAINER_MODULES:
            return node.attr
    return None


def _mentions_removal_marker(node: ast.expr) -> bool:
    """Reports whether `node` mentions `ClassVar` or `InitVar`, or fails."""
    pending: list[ast.AST] = [node]
    while pending:
        current = pending.pop()
        if isinstance(current, ast.Name) and current.id in _REMOVAL_MARKERS:
            return True
        if isinstance(current, ast.Attribute) and current.attr in _REMOVAL_MARKERS:
            return True
        if isinstance(current, ast.Constant) and isinstance(current.value, str):
            parsed = _parse_annotation_string(current.value)
            if parsed is None:
                return True
            pending.append(parsed)
        else:
            pending.extend(ast.iter_child_nodes(current))
    return False


def _tuple_element_expr(slice_node: ast.expr) -> ast.expr | None:
    """Extracts the single element type of a homogeneous `tuple[T, ...]`."""
    if not isinstance(slice_node, ast.Tuple) or not slice_node.elts:
        return None
    if (
        len(slice_node.elts) == 2
        and isinstance(slice_node.elts[1], ast.Constant)
        and slice_node.elts[1].value is Ellipsis
    ):
        return slice_node.elts[0]
    first_key = _class_ref_key(unwrap_optional(slice_node.elts[0]))
    if first_key is None:
        return None
    for elt in slice_node.elts[1:]:
        if _class_ref_key(unwrap_optional(elt)) != first_key:
            return None
    return slice_node.elts[0]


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


def _class_ref_key(node: ast.expr | None) -> tuple[str, ...] | None:
    """Returns a flat dotted key for a class ref, or `None` if complex."""
    if node is None:
        return None
    target = node.value if isinstance(node, ast.Subscript) else node
    parts = dotted_parts(target)
    return parts if parts else None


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


def _unwrap_string(annotation: ast.expr) -> ast.expr | None:
    """Parses stringified annotations repeatedly, or `None` on failure."""
    current: ast.expr | None = annotation
    while isinstance(current, ast.Constant) and isinstance(current.value, str):
        current = _parse_annotation_string(current.value)
    return current


def _parse_annotation_string(text: str) -> ast.expr | None:
    """Parses a stringified annotation, returning `None` on error or depth."""
    try:
        return ast.parse(text, mode="eval").body
    except (SyntaxError, RecursionError):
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
