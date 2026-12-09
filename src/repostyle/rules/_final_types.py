"""Implicit type-expression classifier for RS081."""

from __future__ import annotations

import ast

from repostyle._ast_helpers import parse_annotation_string
from repostyle.rules._final_bindings import TypingBindings

_NON_TYPE_TYPING_NAMES = frozenset({"TYPE_CHECKING"})
_BUILTIN_TYPES = frozenset(
    [
        "bool",
        "bytearray",
        "bytes",
        "complex",
        "dict",
        "float",
        "frozenset",
        "int",
        "list",
        "memoryview",
        "object",
        "range",
        "set",
        "slice",
        "str",
        "tuple",
        "type",
    ]
)
_BUILTIN_GENERIC_TYPES = frozenset(
    ["dict", "frozenset", "list", "set", "tuple", "type"]
)
_STDLIB_TYPE_MODULES = frozenset(
    ["typing", "typing_extensions", "collections.abc", "types"]
)
_STDLIB_GENERIC_MODULES = frozenset(
    ["typing", "typing_extensions", "collections.abc", "types"]
)
_LOWERCASE_STDLIB_TYPES = frozenset(
    tuple(entry.split("."))
    for entry in [
        "ast.AST",
        "ast.expr",
        "ast.mod",
        "ast.stmt",
        "collections.ChainMap",
        "collections.Counter",
        "collections.OrderedDict",
        "collections.defaultdict",
        "collections.deque",
        "datetime.date",
        "datetime.datetime",
        "datetime.time",
        "datetime.timedelta",
        "datetime.tzinfo",
        "weakref.ref",
    ]
)


def is_possible_type_expression(
    expr: ast.expr,
    bindings: TypingBindings,
    local_types: set[str],
    local_values: set[str],
    *,
    is_top: bool = True,
) -> bool:
    """Reports whether `expr` looks like or might be a type expression."""
    if isinstance(expr, ast.Name):
        return _is_possible_type_name(expr.id, bindings, local_types, local_values)
    if isinstance(expr, ast.Attribute):
        return _is_possible_type_attr(expr, bindings)
    if isinstance(expr, ast.Subscript):
        return _is_possible_type_subscript(expr, bindings, local_types, local_values)
    if isinstance(expr, ast.BinOp):
        return isinstance(expr.op, ast.BitOr) and _is_possible_type_union(
            expr, bindings, local_types, local_values
        )
    return _is_conditional_or_nested_type(
        expr, bindings, local_types, local_values, is_top=is_top
    )


def _is_conditional_or_nested_type(
    expr: ast.expr,
    bindings: TypingBindings,
    local_types: set[str],
    local_values: set[str],
    *,
    is_top: bool,
) -> bool:
    """Handles conditional expressions and nested `None`/string type leaves."""
    if isinstance(expr, ast.IfExp):
        return is_possible_type_expression(
            expr.body, bindings, local_types, local_values, is_top=is_top
        ) and is_possible_type_expression(
            expr.orelse, bindings, local_types, local_values, is_top=is_top
        )
    if not is_top and isinstance(expr, ast.Constant):
        return _is_nested_type_constant(expr, bindings, local_types, local_values)
    return False


def _is_nested_type_constant(
    expr: ast.Constant,
    bindings: TypingBindings,
    local_types: set[str],
    local_values: set[str],
) -> bool:
    """Reports whether a nested literal is `None` or a forward-ref type."""
    if expr.value is None:
        return True
    if isinstance(expr.value, str):
        parsed = parse_annotation_string(expr.value)
        return parsed is not None and is_possible_type_expression(
            parsed, bindings, local_types, local_values, is_top=False
        )
    return False


def _is_possible_type_attr(expr: ast.Attribute, bindings: TypingBindings) -> bool:
    """Reports whether a dotted attribute expression could denote a type."""
    if isinstance(expr.value, ast.Name):
        module = bindings.stdlib_modules.get(expr.value.id)
        if module in _STDLIB_TYPE_MODULES:
            return expr.attr not in _NON_TYPE_TYPING_NAMES
        if module is not None and (module, expr.attr) in _LOWERCASE_STDLIB_TYPES:
            return True
    return _is_capwords(expr.attr)


def _is_possible_type_name(
    name: str,
    bindings: TypingBindings,
    local_types: set[str],
    local_values: set[str],
) -> bool:
    """Reports whether a bare identifier could denote a type."""
    if name in local_values:
        return False
    if name in local_types or name in bindings.stdlib_type_names:
        return True
    if name in _BUILTIN_TYPES and name not in bindings.non_typing_bound:
        return True
    return _is_capwords(name) or (len(name) == 1 and name.isupper())


def _is_possible_type_subscript(
    expr: ast.Subscript,
    bindings: TypingBindings,
    local_types: set[str],
    local_values: set[str],
) -> bool:
    """Reports whether a subscript expression could be a generic type."""
    if isinstance(expr.slice, ast.Slice):
        return False
    base = expr.value
    if not isinstance(base, ast.Name | ast.Attribute):
        return False
    if isinstance(base, ast.Name):
        if base.id in local_values:
            return False
        if (
            base.id in local_types
            or base.id in bindings.stdlib_type_names
            or base.id in _BUILTIN_GENERIC_TYPES
            or _is_capwords(base.id)
        ):
            return True
    elif _is_generic_attr_base(base, bindings):
        return True
    return _slice_looks_like_type(expr.slice, bindings, local_types, local_values)


def _is_generic_attr_base(base: ast.Attribute, bindings: TypingBindings) -> bool:
    """Reports whether a dotted subscript base names a generic type."""
    if isinstance(base.value, ast.Name):
        module = bindings.stdlib_modules.get(base.value.id)
        if module in _STDLIB_GENERIC_MODULES or (
            module is not None and (module, base.attr) in _LOWERCASE_STDLIB_TYPES
        ):
            return True
    return _is_capwords(base.attr)


def _is_capwords(name: str) -> bool:
    """Reports whether `name` is a CapWords identifier (not `UPPER_CASE`)."""
    return bool(name) and name[0].isupper() and any(ch.islower() for ch in name)


def _is_possible_type_union(
    expr: ast.BinOp,
    bindings: TypingBindings,
    local_types: set[str],
    local_values: set[str],
) -> bool:
    """Reports whether a `|` expression could be a PEP 604 type union."""
    leaves: list[ast.expr] = []
    pending: list[ast.expr] = [expr]
    while pending:
        current = pending.pop()
        if isinstance(current, ast.BinOp) and isinstance(current.op, ast.BitOr):
            pending.append(current.right)
            pending.append(current.left)
        else:
            leaves.append(current)
    if any(isinstance(leaf, ast.Constant) and leaf.value is None for leaf in leaves):
        return True
    return all(
        is_possible_type_expression(
            leaf, bindings, local_types, local_values, is_top=False
        )
        for leaf in leaves
    )


def _slice_looks_like_type(
    slice_node: ast.expr,
    bindings: TypingBindings,
    local_types: set[str],
    local_values: set[str],
) -> bool:
    """Reports whether a subscript argument list looks like type arguments."""
    elements = slice_node.elts if isinstance(slice_node, ast.Tuple) else [slice_node]
    if not elements:
        return False
    for element in elements:
        if isinstance(element, ast.Constant) and element.value is Ellipsis:
            continue
        if isinstance(element, ast.Constant) and isinstance(
            element.value, int | float | bool | bytes | str
        ):
            return False
        if not is_possible_type_expression(
            element, bindings, local_types, local_values, is_top=False
        ):
            return False
    return True
