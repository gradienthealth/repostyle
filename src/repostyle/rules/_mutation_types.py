"""Mutable-collection annotation and literal checks for RS078.

Identifies parameter annotations and local bindings that denote builtin mutable
collections (`list`, `dict`, `set`, `bytearray`, `collections` mutable
containers, and `MutableMapping`/`MutableSequence`/`MutableSet`) using explicit
stacks so deep annotations never hit Python's recursion limit.
"""

from __future__ import annotations

import ast
from collections.abc import Iterator

_MUTABLE_CONSTRUCTOR_NAMES = frozenset(
    {
        "Counter",
        "OrderedDict",
        "bytearray",
        "defaultdict",
        "deque",
        "dict",
        "list",
        "set",
    }
)
_MUTABLE_ANNOTATION_NAMES = _MUTABLE_CONSTRUCTOR_NAMES | frozenset(
    {
        "DefaultDict",
        "Deque",
        "Dict",
        "List",
        "MutableMapping",
        "MutableSequence",
        "MutableSet",
        "Set",
    }
)
_MUTABLE_FACTORY_METHODS = frozenset({"fromhex", "fromkeys"})
_MUTABLE_LITERALS = (
    ast.List,
    ast.ListComp,
    ast.Dict,
    ast.DictComp,
    ast.Set,
    ast.SetComp,
)
_MUTABLE_MODULES = frozenset(
    {"abc", "builtins", "collections", "typing", "typing_extensions"}
)
_PARSE_ERRORS = (SyntaxError, ValueError, UnicodeError, RecursionError, MemoryError)
_UNION_WRAPPERS = frozenset({"Optional", "Union"})


def local_mutable_names(node: ast.AST) -> Iterator[str]:
    """Yields local names bound to a builtin mutable collection at `node`."""
    if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
        if is_mutable_annotation(node.annotation) or (
            node.value is not None and _is_mutable_value(node.value)
        ):
            yield node.target.id
    elif isinstance(node, ast.Assign):
        for target in node.targets:
            yield from _mutable_assigned_names(target, node.value)
    elif isinstance(node, ast.NamedExpr) and _is_mutable_value(node.value):
        yield node.target.id


def is_mutable_annotation(annotation: ast.expr | None) -> bool:
    """Reports whether `annotation` names a builtin mutable collection."""
    if annotation is None:
        return False
    pending: list[ast.expr] = [annotation]
    while pending:
        is_match, children = _annotation_step(pending.pop())
        if is_match:
            return True
        pending.extend(children)
    return False


def _annotation_step(node: ast.expr) -> tuple[bool, tuple[ast.expr, ...]]:
    """Checks one annotation node, returning `(is_mutable, unwrapped)`."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        parsed = _parse_annotation_string(node.value)
        return False, () if parsed is None else (parsed,)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr):
        return False, (node.right, node.left)
    if isinstance(node, ast.Subscript):
        return _inspect_subscript(node)
    return _is_mutable_type_ref(node), ()


def _inspect_subscript(annotation: ast.Subscript) -> tuple[bool, tuple[ast.expr, ...]]:
    """Checks a subscripted annotation, returning `(is_mutable, unwrapped)`."""
    wrapper = _simple_name(annotation.value)
    if wrapper in _UNION_WRAPPERS:
        if isinstance(annotation.slice, ast.Tuple):
            return False, tuple(annotation.slice.elts)
        return False, (annotation.slice,)
    if wrapper == "Annotated" and isinstance(annotation.slice, ast.Tuple):
        return False, (annotation.slice.elts[0],) if annotation.slice.elts else ()
    return _is_mutable_type_ref(annotation.value), ()


def _is_mutable_type_ref(node: ast.expr) -> bool:
    """Reports whether a type reference names a mutable collection."""
    if isinstance(node, ast.Name):
        return node.id in _MUTABLE_ANNOTATION_NAMES
    if isinstance(node, ast.Attribute):
        return (
            node.attr in _MUTABLE_ANNOTATION_NAMES
            and _root_name(node) in _MUTABLE_MODULES
        )
    return False


def _mutable_assigned_names(target: ast.expr, value: ast.expr) -> Iterator[str]:
    """Yields names in `target` bound to a mutable collection expression."""
    pending: list[tuple[ast.expr, ast.expr]] = [(target, value)]
    while pending:
        current_target, current_value = pending.pop()
        if isinstance(current_target, ast.Name) and _is_mutable_value(current_value):
            yield current_target.id
        elif (
            isinstance(current_target, ast.Tuple | ast.List)
            and isinstance(current_value, ast.Tuple | ast.List)
            and len(current_target.elts) == len(current_value.elts)
        ):
            pairs = list(zip(current_target.elts, current_value.elts, strict=True))
            pending.extend(reversed(pairs))


def _is_mutable_value(value: ast.expr) -> bool:
    """Reports whether `value` constructs a builtin mutable collection."""
    if isinstance(value, _MUTABLE_LITERALS):
        return True
    if not isinstance(value, ast.Call):
        return False
    func = value.func
    if isinstance(func, ast.Name):
        return func.id in _MUTABLE_CONSTRUCTOR_NAMES
    if isinstance(func, ast.Attribute):
        if (
            func.attr in _MUTABLE_CONSTRUCTOR_NAMES
            and _root_name(func) in _MUTABLE_MODULES
        ):
            return True
        if (
            isinstance(func.value, ast.Name)
            and func.value.id in _MUTABLE_CONSTRUCTOR_NAMES
            and func.attr in _MUTABLE_FACTORY_METHODS
        ):
            return True
    return False


def _parse_annotation_string(text: str) -> ast.expr | None:
    """Parses a stringified annotation, returning `None` on failure."""
    try:
        return ast.parse(text, mode="eval").body
    except _PARSE_ERRORS:
        return None


def _root_name(node: ast.Attribute) -> str | None:
    """Returns the leftmost `Name` identifier of a dotted attribute chain."""
    current: ast.expr = node.value
    while isinstance(current, ast.Attribute):
        current = current.value
    return current.id if isinstance(current, ast.Name) else None


def _simple_name(node: ast.expr) -> str | None:
    """Returns the final identifier of a `Name` or `Attribute` expression."""
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    return None
