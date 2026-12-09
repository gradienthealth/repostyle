"""Argument-mutation rule: keep functions free of hidden caller mutations.

RS078 flags a function in a non-test Python module that mutates one of its
parameters (other than `self`, `cls`, or `mcs`) or a local variable of an
enclosing function. Returning a new value or holding mutable state on a class
makes state changes visible at the call site.
"""

from __future__ import annotations

import ast
from collections.abc import Iterable, Iterator, Sequence
from pathlib import Path

from repostyle._shared import _is_test_file, _parse_python
from repostyle.rules._mutation_scope import (
    RECEIVER_NAMES,
    FunctionNode,
    ScopeBindings,
    function_scope,
    iter_own_nodes,
    parameter_bindings,
    plain_rebindings,
    unpack_target,
)
from repostyle.rules._violation import RS_ARGUMENT_MUTATION, Violation

_ATTR_MUTATORS = frozenset({"setattr", "delattr"})
_FUNCTION_NODES = (ast.FunctionDef, ast.AsyncFunctionDef)
_MUTATING_METHODS = frozenset(
    {
        "add",
        "append",
        "appendleft",
        "clear",
        "discard",
        "extend",
        "extendleft",
        "insert",
        "pop",
        "popitem",
        "popleft",
        "remove",
        "reverse",
        "setdefault",
        "sort",
        "subtract",
        "update",
    }
)


def check_argument_mutation(path: Path, source: str) -> Iterator[Violation]:
    """Flags functions mutating a parameter or an enclosing function's local.

    In non-test Python files, a function fires when its own body mutates a
    parameter (excluding `self`, `cls`, `mcs`, `*args`, and `**kwargs`) or a
    local variable bound by an enclosing function. A mutation is a mutating
    method call on the bare name when its annotation or enclosing binding shows
    a builtin mutable collection, any subscript or attribute store, augmented
    assignment, or deletion rooted on the name, or `setattr`/`delattr` with the
    name as its first argument. A plain assignment to the name in the function
    body exempts it as a rebinding, and nested functions are checked on their
    own rather than attributed to the outer function.
    """
    if _is_test_file(path) or path.name == "conftest.py":
        return
    tree = _parse_python(path, source)
    if not isinstance(tree, ast.Module):
        return
    yield from _walk_nested_functions(tree.body, ())


def _walk_nested_functions(
    nodes: Iterable[ast.AST], enclosing: tuple[ScopeBindings, ...]
) -> Iterator[Violation]:
    """Checks each function in `nodes`, passing enclosing function scopes."""
    for node in nodes:
        if isinstance(node, _FUNCTION_NODES):
            yield from _check_function(node, enclosing)
            scope = function_scope(node)
            yield from _walk_nested_functions(node.body, (*enclosing, scope))
        elif isinstance(node, ast.ClassDef):
            yield from _walk_nested_functions(node.body, enclosing)
        else:
            yield from _walk_nested_functions(ast.iter_child_nodes(node), enclosing)


def _check_function(
    function: FunctionNode, enclosing: tuple[ScopeBindings, ...]
) -> Iterator[Violation]:
    """Yields RS078 violations for mutations inside the body of `function`."""
    params = parameter_bindings(function)
    rebound = plain_rebindings(function)
    for node, shadowed in iter_own_nodes(function.body, frozenset()):
        for name, operation, is_method_call in _node_mutations(node):
            if name in shadowed or name in rebound or name in RECEIVER_NAMES:
                continue
            kind = _target_kind(name, is_method_call, params, enclosing)
            if kind is None:
                continue
            yield Violation(
                node.lineno,  # type: ignore[attr-defined]
                node.col_offset + 1,  # type: ignore[attr-defined]
                RS_ARGUMENT_MUTATION,
                f"mutates {kind} '{name}' via {operation}; return a new value "
                "or keep mutable state on a class",
            )


def _node_mutations(node: ast.AST) -> Iterator[tuple[str, str, bool]]:
    """Yields `(name, op, is_method_call)` for mutations at `node`."""
    if isinstance(node, ast.Call):
        yield from _call_mutations(node)
        return
    is_delete = isinstance(node, ast.Delete)
    for target in _mutation_targets(node):
        mutation = _target_mutation(target, is_delete)
        if mutation is not None:
            yield mutation


def _call_mutations(call: ast.Call) -> Iterator[tuple[str, str, bool]]:
    """Yields mutations expressed as a method call or `setattr`/`delattr`."""
    func = call.func
    if (
        isinstance(func, ast.Attribute)
        and func.attr in _MUTATING_METHODS
        and isinstance(func.value, ast.Name)
    ):
        yield func.value.id, f"'{func.value.id}.{func.attr}()'", True
    elif isinstance(func, ast.Name) and func.id in _ATTR_MUTATORS and call.args:
        base = _base_name(call.args[0])
        if base is not None:
            yield base, f"'{func.id}()'", False


def _mutation_targets(node: ast.AST) -> Iterator[ast.expr]:
    """Yields unpacked leaf target expressions written or deleted by `node`."""
    raw: Sequence[ast.expr] = ()
    if isinstance(node, ast.Assign | ast.Delete):
        raw = node.targets
    elif isinstance(node, ast.AugAssign | ast.AnnAssign | ast.For | ast.AsyncFor):
        raw = (node.target,)
    elif isinstance(node, ast.With | ast.AsyncWith):
        raw = tuple(
            item.optional_vars for item in node.items if item.optional_vars is not None
        )
    for target in raw:
        yield from unpack_target(target)


def _target_kind(
    name: str,
    is_method_call: bool,
    params: ScopeBindings,
    enclosing: tuple[ScopeBindings, ...],
) -> str | None:
    """Returns `'parameter'`, `'enclosing local'`, or `None` if exempt."""
    if name in params.names:
        if not is_method_call or name in params.mutable_collections:
            return "parameter"
        return None
    for scope in reversed(enclosing):
        if name in scope.names:
            if not is_method_call or name in scope.mutable_collections:
                return "enclosing local"
            return None
    return None


def _target_mutation(
    target: ast.expr, is_delete: bool
) -> tuple[str, str, bool] | None:
    """Returns the mutation record for a subscript or attribute target."""
    if isinstance(target, ast.Subscript):
        base = _base_name(target)
        if base is not None:
            op = "subscript deletion" if is_delete else "subscript assignment"
            return base, op, False
    elif isinstance(target, ast.Attribute):
        base = _base_name(target)
        if base is not None:
            op = "attribute deletion" if is_delete else "attribute assignment"
            return base, op, False
    return None


def _base_name(node: ast.expr) -> str | None:
    """Returns the root `Name` beneath a subscript or attribute chain."""
    current: ast.expr = node
    while isinstance(current, ast.Subscript | ast.Attribute):
        current = current.value
    return current.id if isinstance(current, ast.Name) else None
