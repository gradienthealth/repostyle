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
from typing import NamedTuple

from repostyle._ast_helpers import FUNCTION_NODES, STATEMENT_HOLDERS, unpack_target
from repostyle._shared import is_test_file, parse_python
from repostyle.rules._violation import RS_ARGUMENT_MUTATION, Violation
from repostyle.rules.idioms._mutation_scope import (
    RECEIVER_NAMES,
    BodyBindings,
    FunctionFacts,
    FunctionParams,
    ScopeBindings,
    class_barriers,
    function_facts,
    function_scope,
    module_valued_names,
)

_ATTR_MUTATORS = frozenset({"setattr", "delattr"})
# The nodes a nested `def` or `class` statement can sit under
_MUTATING_METHODS = frozenset(
    {
        "__delitem__",
        "__iadd__",
        "__iand__",
        "__imul__",
        "__ior__",
        "__isub__",
        "__ixor__",
        "__setitem__",
        "add",
        "append",
        "appendleft",
        "clear",
        "difference_update",
        "discard",
        "extend",
        "extendleft",
        "insert",
        "intersection_update",
        "move_to_end",
        "pop",
        "popitem",
        "popleft",
        "remove",
        "resize",
        "reverse",
        "rotate",
        "setdefault",
        "sort",
        "subtract",
        "symmetric_difference_update",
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
    assignment, or deletion rooted on the name (including `for` and
    comprehension targets), or `setattr`/`delattr` with the name as its first
    argument. A binding that gives a parameter a new value in the function
    body, such as an assignment, exempts it as a rebinding, while a `del` or a
    bare annotation does not; `global` and inner parameters stop closure
    lookup, and nested definitions' decorators and defaults are checked in the
    defining scope.
    """
    if is_test_file(path) or path.name == "conftest.py":
        return
    tree = parse_python(path, source)
    if not isinstance(tree, ast.Module):
        return
    yield from _walk_nested_functions(tree.body, (), module_valued_names(tree))


def _walk_nested_functions(
    nodes: Iterable[ast.AST],
    enclosing: tuple[ScopeBindings, ...],
    module_valued: frozenset[str],
) -> Iterator[Violation]:
    """Checks each function in `nodes` using an explicit stack."""
    pending: list[_WalkFrame] = [
        _WalkFrame(node, enclosing) for node in reversed(list(nodes))
    ]
    while pending:
        node, scopes = pending.pop()
        if isinstance(node, FUNCTION_NODES):
            facts = function_facts(node)
            yield from _check_function(facts, scopes, module_valued)
            child_scopes = (*scopes, function_scope(node, facts))
            pending.extend(
                _WalkFrame(child, child_scopes) for child in reversed(node.body)
            )
        elif isinstance(node, ast.ClassDef):
            barriers = class_barriers(node)
            class_scopes = (
                (
                    *scopes,
                    ScopeBindings(
                        names=frozenset(),
                        mutable_collections=frozenset(),
                        barriers=barriers,
                    ),
                )
                if barriers
                else scopes
            )
            pending.extend(
                _WalkFrame(child, class_scopes) for child in reversed(node.body)
            )
        else:
            # A definition is a statement, so the walk skips expressions
            children = [
                child
                for child in ast.iter_child_nodes(node)
                if isinstance(child, STATEMENT_HOLDERS)
            ]
            pending.extend(_WalkFrame(child, scopes) for child in reversed(children))


def _check_function(
    facts: FunctionFacts,
    enclosing: tuple[ScopeBindings, ...],
    module_valued: frozenset[str],
) -> Iterator[Violation]:
    """Yields RS078 violations for mutations inside one function's body."""
    params = facts.params
    body = facts.body
    bound_attr_mutators = _bound_attr_mutators(params, body, enclosing, module_valued)
    for node, shadowed in facts.own_nodes:
        attr_mutators = _ATTR_MUTATORS - (bound_attr_mutators | shadowed)
        for site, name, operation, is_method_call in _node_mutations(
            node, attr_mutators
        ):
            if name in shadowed or name in RECEIVER_NAMES:
                continue
            kind = _target_kind(
                name,
                params,
                body,
                enclosing,
                is_method_call=is_method_call,
            )
            if kind is None:
                continue
            yield Violation(
                site.lineno,
                site.col_offset + 1,
                RS_ARGUMENT_MUTATION,
                f"mutates {kind} '{name}' via {operation}; return a new value "
                + "or keep mutable state on a class",
            )


def _bound_attr_mutators(
    params: FunctionParams,
    body: BodyBindings,
    enclosing: tuple[ScopeBindings, ...],
    module_valued: frozenset[str],
) -> frozenset[str]:
    """Returns the `setattr`/`delattr` names the function sees rebound.

    A function's own or enclosing binding shadows the builtin lexically, even
    one by `del` or a bare annotation, since the name is then local and calling
    it fails. At module level only a binding with a value shadows it, since a
    bare annotation there leaves lookup falling through to the builtin. A name
    the function declares `global` skips the enclosing functions.
    """
    enclosing_names = frozenset[str]().union(*(scope.names for scope in enclosing))
    outer = enclosing_names - body.declared_global
    bound = module_valued | params.all_names | body.rebound | outer
    return bound & _ATTR_MUTATORS


def _node_mutations(
    node: ast.AST, attr_mutators: frozenset[str]
) -> Iterator[tuple[ast.expr, str, str, bool]]:
    """Yields `(site, name, op, is_method_call)` for mutations at `node`."""
    if isinstance(node, ast.Call):
        yield from _call_mutations(node, attr_mutators)
        return
    is_delete = isinstance(node, ast.Delete)
    for target in _mutation_targets(node):
        mutation = _target_mutation(target, is_delete=is_delete)
        if mutation is not None:
            yield mutation


def _call_mutations(
    call: ast.Call, attr_mutators: frozenset[str]
) -> Iterator[tuple[ast.expr, str, str, bool]]:
    """Yields mutations expressed as a method call or `setattr`/`delattr`."""
    func = call.func
    if (
        isinstance(func, ast.Attribute)
        and func.attr in _MUTATING_METHODS
        and isinstance(func.value, ast.Name)
    ):
        yield call, func.value.id, f"'{func.value.id}.{func.attr}()'", True
    elif isinstance(func, ast.Name) and func.id in attr_mutators and call.args:
        base = _base_name(call.args[0])
        if base is not None:
            yield call, base, f"'{func.id}()'", False


def _mutation_targets(node: ast.AST) -> Iterator[ast.expr]:
    """Yields unpacked leaf target expressions written or deleted by `node`."""
    raw: Sequence[ast.expr] = ()
    if isinstance(node, ast.Assign | ast.Delete):
        raw = node.targets
    elif isinstance(node, ast.AnnAssign):
        raw = (node.target,) if node.value is not None else ()
    elif isinstance(node, ast.AugAssign | ast.For | ast.AsyncFor):
        raw = (node.target,)
    elif isinstance(node, ast.With | ast.AsyncWith):
        raw = tuple(
            item.optional_vars for item in node.items if item.optional_vars is not None
        )
    for target in raw:
        yield from unpack_target(target)


def _target_kind(
    name: str,
    params: FunctionParams,
    body: BodyBindings,
    enclosing: tuple[ScopeBindings, ...],
    *,
    is_method_call: bool,
) -> str | None:
    """Returns `'parameter'`, `'enclosing local'`, or `None` if exempt."""
    if name in params.all_names:
        is_eligible = name in params.eligible and name not in body.reassigned
        if is_eligible and (not is_method_call or name in params.mutable_collections):
            return "parameter"
        return None
    if name in body.declared_global or name in body.rebound:
        return None
    return _enclosing_kind(name, enclosing, is_method_call=is_method_call)


def _enclosing_kind(
    name: str,
    enclosing: tuple[ScopeBindings, ...],
    *,
    is_method_call: bool,
) -> str | None:
    """Resolves `name` against the nearest enclosing scope or barrier."""
    for scope in reversed(enclosing):
        if name in scope.barriers:
            return None
        if name in scope.names:
            if not is_method_call or name in scope.mutable_collections:
                return "enclosing local"
            return None
    return None


class _WalkFrame(NamedTuple):
    """One AST node paired with its enclosing function scopes."""

    node: ast.AST
    enclosing: tuple[ScopeBindings, ...]


def _target_mutation(
    target: ast.expr, *, is_delete: bool
) -> tuple[ast.expr, str, str, bool] | None:
    """Returns the mutation record for a subscript or attribute target."""
    if isinstance(target, ast.Subscript):
        base = _base_name(target.value)
        if base is not None:
            op = "subscript deletion" if is_delete else "subscript assignment"
            return target, base, op, False
    elif isinstance(target, ast.Attribute):
        base = _base_name(target.value)
        if base is not None:
            op = "attribute deletion" if is_delete else "attribute assignment"
            return target, base, op, False
    return None


def _base_name(node: ast.expr) -> str | None:
    """Returns the root `Name` beneath non-slice subscripts or attributes."""
    current: ast.expr = node
    while isinstance(current, ast.Subscript | ast.Attribute):
        if isinstance(current, ast.Subscript) and isinstance(current.slice, ast.Slice):
            return None
        current = current.value
    return current.id if isinstance(current, ast.Name) else None
