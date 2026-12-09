"""Conservative value-vs-type-alias classifier for RS081.

Only expressions that are unambiguously runtime values -- literals, calls other
than type-producing factories, containers, comprehensions, slices, arithmetic,
and references to literal module bindings -- qualify for unannotated `NAME = v`
constants. Bare imported names, attributes, generic-looking subscripts, and
`A | B` unions without a non-type operand are left alone as possible aliases.
"""

from __future__ import annotations

import ast

_NON_CALL_VALUE_NODES = (
    ast.BoolOp,
    ast.Compare,
    ast.Constant,
    ast.Dict,
    ast.DictComp,
    ast.GeneratorExp,
    ast.JoinedStr,
    ast.Lambda,
    ast.List,
    ast.ListComp,
    ast.Set,
    ast.SetComp,
    ast.Tuple,
    ast.UnaryOp,
)
_BITOR_NON_CALL_VALUE_NODES = (
    ast.BoolOp,
    ast.Compare,
    ast.Dict,
    ast.DictComp,
    ast.GeneratorExp,
    ast.JoinedStr,
    ast.Lambda,
    ast.List,
    ast.ListComp,
    ast.Set,
    ast.SetComp,
    ast.Tuple,
    ast.UnaryOp,
)
_TYPE_PRODUCING_CALLS = frozenset(
    {
        "Enum",
        "Flag",
        "IntEnum",
        "IntFlag",
        "NamedTuple",
        "NewType",
        "ParamSpec",
        "StrEnum",
        "TypeAliasType",
        "TypeVar",
        "TypeVarTuple",
        "TypedDict",
        "namedtuple",
        "type",
    }
)


def is_clearly_non_type_value(
    expr: ast.expr, local_literals: set[str], factory_names: frozenset[str]
) -> bool:
    """Reports whether an unannotated initializer is clearly not a type."""
    if isinstance(expr, _NON_CALL_VALUE_NODES):
        return True
    if isinstance(expr, ast.Call):
        return not is_type_producing_call(expr, factory_names)
    if isinstance(expr, ast.Name):
        return expr.id in local_literals
    if isinstance(expr, ast.BinOp):
        return not isinstance(expr.op, ast.BitOr) or _has_non_type_bitor_leaf(
            expr, local_literals, factory_names
        )
    if isinstance(expr, ast.Subscript):
        return isinstance(expr.slice, ast.Slice) or _is_value_subscript_base(
            expr.value, local_literals, factory_names
        )
    return isinstance(expr, ast.IfExp) and (
        is_clearly_non_type_value(expr.body, local_literals, factory_names)
        and is_clearly_non_type_value(expr.orelse, local_literals, factory_names)
    )


def is_literal_expression(expr: ast.expr, local_literals: set[str]) -> bool:
    """Reports whether `expr` is built only from literals and literal names."""
    if isinstance(expr, ast.Constant | ast.JoinedStr):
        return True
    if isinstance(expr, ast.Name):
        return expr.id in local_literals
    if isinstance(expr, ast.List | ast.Tuple | ast.Set):
        return all(is_literal_expression(elt, local_literals) for elt in expr.elts)
    if isinstance(expr, ast.Dict):
        return all(
            (key is None or is_literal_expression(key, local_literals))
            and is_literal_expression(val, local_literals)
            for key, val in zip(expr.keys, expr.values, strict=True)
        )
    return _is_literal_op(expr, local_literals)


def _has_non_type_bitor_leaf(
    expr: ast.BinOp, local_literals: set[str], factory_names: frozenset[str]
) -> bool:
    """Reports whether a `|` chain has an operand that cannot be a type."""
    pending: list[ast.expr] = [expr]
    while pending:
        current = pending.pop()
        if isinstance(current, ast.BinOp) and isinstance(current.op, ast.BitOr):
            pending.append(current.right)
            pending.append(current.left)
        elif _is_non_type_bitor_leaf(current, local_literals, factory_names):
            return True
    return False


def _is_literal_op(expr: ast.expr, local_literals: set[str]) -> bool:
    """Reports whether a unary or binary op uses only literal values."""
    if isinstance(expr, ast.UnaryOp):
        return is_literal_expression(expr.operand, local_literals)
    if isinstance(expr, ast.BinOp):
        return is_literal_expression(
            expr.left, local_literals
        ) and is_literal_expression(expr.right, local_literals)
    return False


def _is_non_type_bitor_leaf(
    leaf: ast.expr, local_literals: set[str], factory_names: frozenset[str]
) -> bool:
    """Reports whether one `|` leaf cannot participate in a PEP 604 union."""
    if isinstance(leaf, _BITOR_NON_CALL_VALUE_NODES):
        return True
    if isinstance(leaf, ast.Call):
        return not is_type_producing_call(leaf, factory_names)
    if isinstance(leaf, ast.Constant):
        return leaf.value is not None and not isinstance(leaf.value, str)
    if isinstance(leaf, ast.BinOp):
        return not isinstance(leaf.op, ast.BitOr)
    return isinstance(leaf, ast.Name) and leaf.id in local_literals


def _is_value_subscript_base(
    base: ast.expr, local_literals: set[str], factory_names: frozenset[str]
) -> bool:
    """Reports whether a subscript target is unambiguously a runtime value."""
    if isinstance(base, _NON_CALL_VALUE_NODES):
        return True
    if isinstance(base, ast.Call):
        return not is_type_producing_call(base, factory_names)
    return isinstance(base, ast.Name) and base.id in local_literals


def is_type_producing_call(expr: ast.expr, factory_names: frozenset[str]) -> bool:
    """Reports whether `expr` calls a type-producing factory by name."""
    if not isinstance(expr, ast.Call):
        return False
    func = expr.func
    if isinstance(func, ast.Name):
        return func.id in _TYPE_PRODUCING_CALLS or func.id in factory_names
    return isinstance(func, ast.Attribute) and func.attr in _TYPE_PRODUCING_CALLS
