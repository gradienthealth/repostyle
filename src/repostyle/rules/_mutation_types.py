"""Mutable-collection annotation and literal checks for RS078.

Identifies parameter annotations and local bindings that denote builtin mutable
collections (`list`, `dict`, `set`, `bytearray`, `collections` mutable
containers, and `MutableMapping`/`MutableSequence`/`MutableSet`).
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
    if isinstance(annotation, ast.Constant) and isinstance(annotation.value, str):
        try:
            parsed = ast.parse(annotation.value, mode="eval")
        except SyntaxError:
            return False
        return is_mutable_annotation(parsed.body)
    if isinstance(annotation, ast.BinOp) and isinstance(annotation.op, ast.BitOr):
        return is_mutable_annotation(annotation.left) or is_mutable_annotation(
            annotation.right
        )
    if isinstance(annotation, ast.Subscript):
        return _is_mutable_subscript(annotation)
    return _is_mutable_type_ref(annotation)


def _is_mutable_subscript(annotation: ast.Subscript) -> bool:
    """Reports whether a subscripted annotation is a mutable collection."""
    wrapper = _simple_name(annotation.value)
    if wrapper in _UNION_WRAPPERS:
        if isinstance(annotation.slice, ast.Tuple):
            return any(is_mutable_annotation(elt) for elt in annotation.slice.elts)
        return is_mutable_annotation(annotation.slice)
    if wrapper == "Annotated" and isinstance(annotation.slice, ast.Tuple):
        return bool(annotation.slice.elts) and is_mutable_annotation(
            annotation.slice.elts[0]
        )
    return _is_mutable_type_ref(annotation.value)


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
    if isinstance(target, ast.Name) and _is_mutable_value(value):
        yield target.id
    elif (
        isinstance(target, ast.Tuple | ast.List)
        and isinstance(value, ast.Tuple | ast.List)
        and len(target.elts) == len(value.elts)
    ):
        for subtarget, subvalue in zip(target.elts, value.elts, strict=True):
            yield from _mutable_assigned_names(subtarget, subvalue)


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
