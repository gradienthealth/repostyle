"""Annotation unwrapping and class-shape checks for RS079.

Handles parameter/local annotations (`Optional[T]`, `T | None`,
`Union[T, None]`, `Annotated[T, ...]`, and string annotations) and validates
record class decorators, bases, keywords, and field annotations without
recursion.
"""

from __future__ import annotations

import ast
from collections.abc import Iterator

from repostyle._ast_helpers import parse_annotation_string
from repostyle.rules.records._record_imports import ModuleImports

_DISALLOWED_FIELD_MARKERS = frozenset({"ClassVar", "InitVar", "KW_ONLY"})
_NESTED_SCOPE_NODES = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
_TYPING_IGNORED_BASES = frozenset({"Generic", "Protocol"})
_UNION_WRAPPERS = frozenset({"Optional", "Union"})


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


def extract_own_fields(
    node: ast.ClassDef, assigned_names: frozenset[str]
) -> tuple[str, ...] | None:
    """Returns a class body's fields, or `None` if unsafe or duplicate."""
    if _has_nested_ann_assign(node):
        return None
    fields: list[str] = []
    seen: set[str] = set()
    for member in node.body:
        if not isinstance(member, ast.AnnAssign):
            continue
        if member.simple == 0 or not isinstance(member.target, ast.Name):
            return None
        if not _is_safe_field_annotation(member.annotation, assigned_names):
            return None
        name = member.target.id
        if name in seen:
            return None
        fields.append(name)
        seen.add(name)
    return tuple(fields)


def has_disallowed_keywords(node: ast.ClassDef) -> bool:
    """Reports whether a class header uses `metaclass=` or `**kwargs`."""
    return any(kw.arg in ("metaclass", None) for kw in node.keywords)


def is_verified_dataclass(node: ast.ClassDef, imported: ModuleImports) -> bool:
    """Reports whether `node` has only a stdlib `dataclass` decorator."""
    if len(node.decorator_list) != 1:
        return False
    decorator = node.decorator_list[0]
    target = decorator.func if isinstance(decorator, ast.Call) else decorator
    if isinstance(target, ast.Name):
        return target.id == "dataclass" and imported.has_dataclass_symbol
    if isinstance(target, ast.Attribute) and isinstance(target.value, ast.Name):
        return (
            target.value.id == "dataclasses"
            and target.attr == "dataclass"
            and imported.has_dataclasses_module
        )
    return False


def is_verified_named_tuple(node: ast.ClassDef, imported: ModuleImports) -> bool:
    """Reports whether `node` is an undecorated `NamedTuple` subclass."""
    if node.decorator_list:
        return False
    if not any(_simple_name(base) == "NamedTuple" for base in node.bases):
        return False
    return all(
        _simple_name(base) == "NamedTuple" or is_ignored_base(base, imported)
        for base in node.bases
    )


def is_ignored_base(base: ast.expr, imported: ModuleImports) -> bool:
    """Reports whether `base` is `object` or typing `Generic`/`Protocol`."""
    target = base.value if isinstance(base, ast.Subscript) else base
    if isinstance(target, ast.Name):
        if target.id == "object":
            return "object" not in imported.bound_names
        return target.id in imported.typing_ignored_bases
    if isinstance(target, ast.Attribute) and isinstance(target.value, ast.Name):
        return (
            target.value.id in imported.typing_modules
            and target.attr in _TYPING_IGNORED_BASES
        )
    return False


def unwrap_optional(annotation: ast.expr | None) -> ast.expr | None:
    """Unwraps string annotations, `Optional`, `T | None`, and `Annotated`."""
    current = annotation
    while current is not None:
        if isinstance(current, ast.Constant) and isinstance(current.value, str):
            current = parse_annotation_string(current.value)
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


def _has_nested_ann_assign(node: ast.ClassDef) -> bool:
    """Reports whether `node` has an `AnnAssign` inside nested control flow."""
    pending: list[ast.AST] = []
    for member in node.body:
        if not isinstance(member, (*_NESTED_SCOPE_NODES, ast.AnnAssign)):
            pending.extend(ast.iter_child_nodes(member))
    while pending:
        current = pending.pop()
        if isinstance(current, _NESTED_SCOPE_NODES):
            continue
        if isinstance(current, ast.AnnAssign):
            return True
        pending.extend(ast.iter_child_nodes(current))
    return False


def _is_safe_field_annotation(
    annotation: ast.expr, assigned_names: frozenset[str]
) -> bool:
    """Reports whether a field annotation has no unsafe syntax or aliases."""
    if _has_disallowed_field_syntax(annotation):
        return False
    return not any(
        head in assigned_names for head in _annotation_head_names(annotation)
    )


def _annotation_head_names(annotation: ast.expr) -> Iterator[str]:
    """Yields head identifier names referenced by `annotation` iteratively."""
    pending: list[ast.expr] = [annotation]
    while pending:
        current = pending.pop()
        if isinstance(current, ast.Name):
            yield current.id
        elif isinstance(current, ast.Attribute):
            root = _root_name(current)
            if root is not None:
                yield root
        elif isinstance(current, ast.BinOp) and isinstance(current.op, ast.BitOr):
            pending.append(current.right)
            pending.append(current.left)
        elif isinstance(current, ast.Subscript):
            pending.extend(_subscript_head_children(current))


def _has_disallowed_field_syntax(annotation: ast.expr) -> bool:
    """Reports whether `annotation` contains a string or disallowed marker."""
    pending: list[ast.AST] = [annotation]
    while pending:
        current = pending.pop()
        if isinstance(current, ast.Constant) and isinstance(current.value, str):
            return True
        if isinstance(current, ast.Name) and current.id in _DISALLOWED_FIELD_MARKERS:
            return True
        if (
            isinstance(current, ast.Attribute)
            and current.attr in _DISALLOWED_FIELD_MARKERS
        ):
            return True
        pending.extend(ast.iter_child_nodes(current))
    return False


def _root_name(node: ast.Attribute) -> str | None:
    """Returns the leftmost `Name` identifier of a dotted attribute chain."""
    current: ast.expr = node.value
    while isinstance(current, ast.Attribute):
        current = current.value
    return current.id if isinstance(current, ast.Name) else None


def _subscript_head_children(node: ast.Subscript) -> tuple[ast.expr, ...]:
    """Returns the head expressions to inspect for a subscript annotation."""
    wrapper = _simple_name(node.value)
    if wrapper in _UNION_WRAPPERS:
        if isinstance(node.slice, ast.Tuple):
            return (node.value, *node.slice.elts)
        return (node.value, node.slice)
    if wrapper == "Annotated" and isinstance(node.slice, ast.Tuple) and node.slice.elts:
        return (node.value, node.slice.elts[0])
    return (node.value,)


def _unwrap_subscript_wrapper(node: ast.Subscript) -> ast.expr | None:
    """Unwraps `Optional[T]`, `Union[T, None]`, or `Annotated[T, ...]`."""
    wrapper = _simple_name(node.value)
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


def _simple_name(node: ast.expr) -> str | None:
    """Returns the final identifier of a `Name` or `Attribute` expression."""
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    return None
