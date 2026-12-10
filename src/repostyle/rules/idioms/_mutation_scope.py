"""Scope, rebinding, and non-recursive body traversal for RS078.

Collects each function's parameters, plain local rebindings, `global` and
`nonlocal` declarations, and mutable-collection bindings using explicit stacks
so deeply nested expressions never hit Python's recursion limit.
"""

from __future__ import annotations

import ast
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass
from typing import Final

from repostyle.rules.idioms._mutation_types import (
    is_mutable_annotation,
    local_mutable_names,
)

_COMP_NODES = (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)
_FUNCTION_NODES = (ast.FunctionDef, ast.AsyncFunctionDef)
_NESTED_SCOPE_NODES = (
    ast.FunctionDef,
    ast.AsyncFunctionDef,
    ast.ClassDef,
    ast.Lambda,
)

RECEIVER_NAMES: Final = frozenset({"self", "cls", "mcs", "__class__"})

FunctionNode = ast.FunctionDef | ast.AsyncFunctionDef
OwnNode = tuple[ast.AST, frozenset[str]]


@dataclass(frozen=True)
class BodyBindings:
    """Plain rebindings and scope declarations in one function's body."""

    rebound: frozenset[str]
    """Names rebound by plain assignment, loop, import, or definition."""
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
    nested_nonlocal = _nested_nonlocal_rebindings(function.body)
    if not nested_nonlocal:
        return own
    return BodyBindings(
        own.rebound | nested_nonlocal, own.declared_global, own.declared_nonlocal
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


def module_bound_names(tree: ast.Module) -> frozenset[str]:
    """Returns names bound directly at module level in `tree`."""
    return _own_body_bindings(tree.body).rebound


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
        if isinstance(node, (*_FUNCTION_NODES, ast.Lambda)):
            children = _definition_time_children(node)
            pending.extend((child, current_shadowed) for child in reversed(children))
            continue
        if isinstance(node, _COMP_NODES):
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
    header = [(child, shadowed) for child in _definition_time_children(node)]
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
        inner = inner | frozenset(_bare_target_names(generator.target))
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


def _nested_nonlocal_rebindings(statements: Sequence[ast.stmt]) -> frozenset[str]:
    """Collects names a descendant function rebinds via `nonlocal`."""
    rebound: set[str] = set()
    pending: list[ast.AST] = list(statements)
    while pending:
        node = pending.pop()
        if isinstance(node, _FUNCTION_NODES):
            nested = _own_body_bindings(node.body)
            rebound.update(nested.declared_nonlocal & nested.rebound)
            pending.extend(node.body)
        else:
            pending.extend(ast.iter_child_nodes(node))
    return frozenset(rebound)


def _own_body_bindings(statements: Sequence[ast.stmt]) -> BodyBindings:
    """Collects direct rebindings and `global`/`nonlocal` in `statements`."""
    rebound: set[str] = set()
    declared_global: set[str] = set()
    declared_nonlocal: set[str] = set()
    pending: list[ast.AST] = list(statements)
    while pending:
        node = pending.pop()
        if isinstance(node, _NESTED_SCOPE_NODES):
            if isinstance(node, (*_FUNCTION_NODES, ast.ClassDef)):
                rebound.add(node.name)
            pending.extend(_definition_time_children(node))
        elif isinstance(node, ast.Global):
            declared_global.update(node.names)
        elif isinstance(node, ast.Nonlocal):
            declared_nonlocal.update(node.names)
        else:
            rebound.update(_statement_rebindings(node))
            pending.extend(
                _walrus_nodes(node)
                if isinstance(node, _COMP_NODES)
                else ast.iter_child_nodes(node)
            )
    return BodyBindings(
        frozenset(rebound), frozenset(declared_global), frozenset(declared_nonlocal)
    )


def _statement_rebindings(node: ast.AST) -> list[str]:
    """Returns bare names rebound directly by one statement or pattern node."""
    if isinstance(node, ast.expr) and not isinstance(node, ast.NamedExpr):
        return []
    names = [
        name for target in _rebind_targets(node) for name in _bare_target_names(target)
    ]
    names.extend(_other_rebindings(node))
    return names


def _bare_target_names(target: ast.expr) -> Iterator[str]:
    """Yields bare `Name` identifiers directly bound by `target`."""
    for leaf in unpack_target(target):
        if isinstance(leaf, ast.Name):
            yield leaf.id


def unpack_target(target: ast.expr) -> Iterator[ast.expr]:
    """Unpacks tuple, list, and starred assignment targets to leaf nodes."""
    pending: list[ast.expr] = [target]
    while pending:
        current = pending.pop()
        if isinstance(current, ast.Tuple | ast.List):
            pending.extend(reversed(current.elts))
        elif isinstance(current, ast.Starred):
            pending.append(current.value)
        else:
            yield current


def _other_rebindings(node: ast.AST) -> Iterator[str]:
    """Yields names bound by handlers, imports, or match patterns."""
    if isinstance(node, ast.ExceptHandler) and node.name is not None:
        yield node.name
    elif isinstance(node, ast.Import | ast.ImportFrom):
        for alias in node.names:
            yield (alias.asname or alias.name).split(".")[0]
    elif isinstance(node, ast.MatchAs | ast.MatchStar) and node.name is not None:
        yield node.name
    elif isinstance(node, ast.MatchMapping) and node.rest is not None:
        yield node.rest


def _rebind_targets(node: ast.AST) -> Sequence[ast.expr]:
    """Returns target expressions directly bound by `node`."""
    if isinstance(node, ast.Assign):
        return node.targets
    if isinstance(node, ast.AnnAssign) and node.value is not None:
        return (node.target,)
    if isinstance(node, ast.AugAssign | ast.NamedExpr | ast.For | ast.AsyncFor):
        return (node.target,)
    if isinstance(node, ast.With | ast.AsyncWith):
        return tuple(
            item.optional_vars for item in node.items if item.optional_vars is not None
        )
    return ()


def _walrus_nodes(node: ast.AST) -> Iterator[ast.NamedExpr]:
    """Yields walrus expressions in a comprehension outside nested scopes."""
    pending = list(ast.iter_child_nodes(node))
    while pending:
        current = pending.pop()
        if isinstance(current, _NESTED_SCOPE_NODES):
            pending.extend(_definition_time_children(current))
            continue
        if isinstance(current, ast.NamedExpr):
            yield current
        pending.extend(ast.iter_child_nodes(current))


def _definition_time_children(node: ast.AST) -> list[ast.AST]:
    """Returns header expressions evaluated in the enclosing defining scope."""
    if isinstance(node, _FUNCTION_NODES):
        kw_defaults = [d for d in node.args.kw_defaults if d is not None]
        return [*node.decorator_list, *node.args.defaults, *kw_defaults]
    if isinstance(node, ast.Lambda):
        kw_defaults = [d for d in node.args.kw_defaults if d is not None]
        return [*node.args.defaults, *kw_defaults]
    if isinstance(node, ast.ClassDef):
        return [*node.decorator_list, *node.bases, *node.keywords]
    return []
