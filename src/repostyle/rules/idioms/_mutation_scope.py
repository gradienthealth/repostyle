"""Scope, rebinding, and non-recursive body traversal for RS078.

Collects each function's parameters, plain local rebindings, `global` and
`nonlocal` declarations, and mutable-collection bindings using explicit stacks
so deeply nested expressions never hit Python's recursion limit.
"""

from __future__ import annotations

import ast
from collections import Counter
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass
from typing import Final

from repostyle._ast_helpers import (
    COMPREHENSION_NODES,
    FUNCTION_NODES,
    SCOPE_DEF_NODES,
    FunctionNode,
    bare_target_names,
    definition_header_nodes,
    unpack_target,
)
from repostyle._bindings import body_bindings, scope_nodes
from repostyle.rules.idioms._mutation_types import (
    is_mutable_annotation,
    local_mutable_names,
)

RECEIVER_NAMES: Final = frozenset({"self", "cls", "mcs", "__class__"})

OwnNode = tuple[ast.AST, frozenset[str]]


@dataclass(frozen=True)
class BodyBindings:
    """Plain rebindings and scope declarations in one function's body."""

    rebound: frozenset[str]
    """Names any Python binding in the body binds, `del` included."""
    reassigned: frozenset[str]
    """Names in `rebound` that some binding points at a new object.

    A `del` or a bare annotation such as `items: list[int]` binds a name
    without giving it a new value, so a name bound only that way is left out.
    """
    declared_global: frozenset[str]
    """Names declared `global` in the function's own body."""
    declared_nonlocal: frozenset[str]
    """Names declared `nonlocal` in the function's own body."""


@dataclass(frozen=True)
class FunctionParams:
    """Parameter sets for one function, separating scope from eligibility."""

    all_names: frozenset[str]
    """Every parameter name, including receivers, `*args`, and `**kwargs`."""
    eligible: frozenset[str]
    """Parameters eligible for mutation warnings."""
    mutable_collections: frozenset[str]
    """Eligible parameters annotated as builtin mutable collections."""


@dataclass(frozen=True)
class FunctionFacts:
    """One function's parameters, body bindings, and own-scope nodes."""

    params: FunctionParams
    body: BodyBindings
    own_nodes: tuple[OwnNode, ...]
    """Each node in the function's own scope with its shadowed names."""


@dataclass(frozen=True)
class ScopeBindings:
    """Local names one enclosing function exposes to nested scopes."""

    names: frozenset[str]
    """Parameter and local names bound in the function, excluding receivers."""
    mutable_collections: frozenset[str]
    """Subset of `names` annotated or bound as a builtin mutable collection."""
    barriers: frozenset[str] = frozenset()
    """Names declared `global` or `nonlocal` that block outer lookup."""


def function_facts(function: FunctionNode) -> FunctionFacts:
    """Collects the facts RS078 reads about `function`."""
    return FunctionFacts(
        params=_parameter_bindings(function),
        body=_body_bindings(function),
        own_nodes=tuple(_iter_own_nodes(function.body, frozenset())),
    )


def class_barriers(node: ast.ClassDef) -> frozenset[str]:
    """Returns names declared `global` or `nonlocal` directly in `node`."""
    own = _own_body_bindings(node.body)
    return own.declared_global | own.declared_nonlocal


def function_scope(function: FunctionNode, facts: FunctionFacts) -> ScopeBindings:
    """Collects the bindings `function` exposes to nested functions."""
    params = facts.params
    body = facts.body
    non_local = body.declared_global | body.declared_nonlocal
    names = ((params.all_names | body.rebound) - non_local) - RECEIVER_NAMES
    kwarg: frozenset[str] = (
        frozenset({function.args.kwarg.arg})
        if function.args.kwarg is not None
        else frozenset()
    )
    mutable_locals = frozenset(
        name
        for node, shadowed in facts.own_nodes
        for name in local_mutable_names(node)
        if name not in shadowed
    )
    mutable = (params.mutable_collections | mutable_locals | kwarg) & names
    return ScopeBindings(names=names, mutable_collections=mutable, barriers=non_local)


def _body_bindings(function: FunctionNode) -> BodyBindings:
    """Collects rebindings and `global`/`nonlocal` names in `function`."""
    own = _own_body_bindings(function.body)
    nested_rebound, nested_reassigned = _nested_nonlocal_rebindings(function.body)
    if not nested_rebound:
        return own
    return BodyBindings(
        own.rebound | nested_rebound,
        own.reassigned | nested_reassigned,
        own.declared_global,
        own.declared_nonlocal,
    )


def module_valued_names(tree: ast.Module) -> frozenset[str]:
    """Returns the names the module namespace of `tree` binds to a value.

    A name bound only by `del` or a bare annotation is left out, whether at
    module level or through a nested scope's `global` declaration.
    """
    valued = set(_own_body_bindings(tree.body).reassigned)
    for node in ast.walk(tree):
        if isinstance(node, SCOPE_DEF_NODES):
            nested = _own_body_bindings(node.body)
            valued.update(nested.declared_global & nested.reassigned)
    return frozenset(valued)


def _iter_own_nodes(
    nodes: Iterable[ast.AST], shadowed: frozenset[str]
) -> Iterator[OwnNode]:
    """Yields nodes in a function's own scope using an explicit stack.

    Visits definition-time expressions (decorators, defaults, class headers,
    and nested class bodies including their method headers) without descending
    into nested function or lambda bodies. Tracks comprehension loop targets
    and nested class-body names as shadowed within their own scope.
    """
    pending: list[OwnNode] = [(node, shadowed) for node in reversed(list(nodes))]
    while pending:
        node, current_shadowed = pending.pop()
        if isinstance(node, ast.ClassDef):
            pending.extend(reversed(_class_def_children(node, current_shadowed)))
            continue
        if isinstance(node, (*FUNCTION_NODES, ast.Lambda)):
            header = definition_header_nodes(node)
            pending.extend((child, current_shadowed) for child in reversed(header))
            continue
        if isinstance(node, COMPREHENSION_NODES):
            if _has_plain_comp_targets(node):
                pending.extend(
                    reversed(_comprehension_children(node, current_shadowed))
                )
            continue
        yield node, current_shadowed
        children = list(ast.iter_child_nodes(node))
        pending.extend((child, current_shadowed) for child in reversed(children))


def _class_def_children(node: ast.ClassDef, shadowed: frozenset[str]) -> list[OwnNode]:
    """Pairs a nested class's header and body with their shadowed sets."""
    header = [(child, shadowed) for child in definition_header_nodes(node)]
    own = _own_body_bindings(node.body)
    class_shadowed = (
        shadowed | own.rebound | own.declared_global | own.declared_nonlocal
    )
    body = [(stmt, class_shadowed) for stmt in node.body]
    return [*header, *body]


def _comprehension_children(
    node: ast.ListComp | ast.SetComp | ast.DictComp | ast.GeneratorExp,
    shadowed: frozenset[str],
) -> list[OwnNode]:
    """Orders comprehension children with their shadowed loop-target sets."""
    items: list[OwnNode] = []
    inner = shadowed
    for generator in node.generators:
        items.append((generator.iter, inner))
        inner = inner | frozenset(bare_target_names(generator.target))
        items.extend((clause, inner) for clause in generator.ifs)
    if isinstance(node, ast.DictComp):
        items.extend([(node.key, inner), (node.value, inner)])
    else:
        items.append((node.elt, inner))
    return items


def _has_plain_comp_targets(
    node: ast.ListComp | ast.SetComp | ast.DictComp | ast.GeneratorExp,
) -> bool:
    """Reports whether every comprehension target is a plain name or tuple."""
    return all(
        all(isinstance(leaf, ast.Name) for leaf in unpack_target(gen.target))
        for gen in node.generators
    )


def _nested_nonlocal_rebindings(
    statements: Sequence[ast.stmt],
) -> tuple[frozenset[str], frozenset[str]]:
    """Collects names a descendant function or class rebinds via `nonlocal`.

    A `nonlocal` resolves to the nearest enclosing function that binds the
    name, so one aimed at an intermediate function is not counted here. A class
    body binds no name a nested function's `nonlocal` can reach.

    Returns:
        The names a descendant binds through `nonlocal`, and the subset it
        points at a new object, as `BodyBindings.reassigned` defines.
    """
    rebound: set[str] = set()
    reassigned: set[str] = set()
    pending: list[OwnNode] = [(statement, frozenset()) for statement in statements]
    while pending:
        node, owned_below = pending.pop()
        if isinstance(node, SCOPE_DEF_NODES):
            nested = _own_body_bindings(node.body)
            reaching = nested.declared_nonlocal - owned_below
            rebound.update(reaching & nested.rebound)
            reassigned.update(reaching & nested.reassigned)
            owned = owned_below
            if not isinstance(node, ast.ClassDef):
                local = _parameter_bindings(node).all_names | nested.rebound
                owned = owned_below | (local - nested.declared_nonlocal)
            pending.extend((child, owned) for child in node.body)
        else:
            pending.extend((child, owned_below) for child in ast.iter_child_nodes(node))
    return frozenset(rebound), frozenset(reassigned)


def _own_body_bindings(statements: Sequence[ast.stmt]) -> BodyBindings:
    """Collects direct rebindings and `global`/`nonlocal` in `statements`."""
    own = body_bindings(statements)
    valueless = Counter(_valueless_binding_names(statements))
    reassigned = frozenset(
        name for name, count in own.counts.items() if count > valueless[name]
    )
    return BodyBindings(
        frozenset(own.counts), reassigned, own.declared_global, own.declared_nonlocal
    )


def _parameter_bindings(function: FunctionNode) -> FunctionParams:
    """Returns parameter scope and eligibility sets for `function`."""
    arguments = function.args
    regular = [*arguments.posonlyargs, *arguments.args, *arguments.kwonlyargs]
    extras = [arg.arg for arg in (arguments.vararg, arguments.kwarg) if arg is not None]
    all_names = frozenset(arg.arg for arg in regular) | frozenset(extras)
    eligible = frozenset(arg.arg for arg in regular if arg.arg not in RECEIVER_NAMES)
    mutable = frozenset(
        arg.arg
        for arg in regular
        if arg.arg not in RECEIVER_NAMES and is_mutable_annotation(arg.annotation)
    )
    return FunctionParams(
        all_names=all_names,
        eligible=eligible,
        mutable_collections=mutable,
    )


def _valueless_binding_names(statements: Sequence[ast.stmt]) -> Iterator[str]:
    """Yields the name of each `del` or bare annotation in the scope."""
    for node in scope_nodes(statements):
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Del):
            yield node.id
        elif (
            isinstance(node, ast.AnnAssign)
            and node.value is None
            and isinstance(node.target, ast.Name)
        ):
            yield node.target.id
