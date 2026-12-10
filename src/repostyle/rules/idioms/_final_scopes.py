"""Module-scope AST walking and binding counts for RS081."""

from __future__ import annotations

import ast
from collections import Counter
from collections.abc import Iterator, Mapping, Sequence

from repostyle._ast_helpers import is_type_alias
from repostyle._shared import walk_tree

_SCOPE_NODES = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
_COMP_NODES = (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)

_ScopeNode = ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef
_CompNode = ast.ListComp | ast.SetComp | ast.DictComp | ast.GeneratorExp


def has_wildcard_import(tree: ast.Module) -> bool:
    """Reports whether `tree` has any `from ... import *` in module scope."""
    if not any(_is_wildcard_import(node) for node in walk_tree(tree)):
        return False
    return any(_is_wildcard_import(node) for node in module_scope_nodes(tree))


def module_binding_counts(tree: ast.Module) -> Mapping[str, int]:
    """Counts module-scope bindings, including `global` writes in functions."""
    counts: Counter[str] = Counter()
    for node in module_scope_nodes(tree):
        for name in _direct_module_bindings(node):
            counts[name] += 1
    counts.update(nested_global_write_counts(tree))
    return counts


def module_scope_nodes(tree: ast.Module) -> Iterator[ast.AST]:
    """Yields every AST node belonging directly to the module scope."""
    pending: list[ast.AST] = list(tree.body)
    while pending:
        node = pending.pop()
        yield node
        if isinstance(node, _SCOPE_NODES):
            pending.extend(_outer_evaluated_children(node))
        elif isinstance(node, ast.Lambda):
            pending.extend(_lambda_defaults(node))
        elif isinstance(node, _COMP_NODES):
            pending.extend(_comprehension_outer_nodes(node))
        elif is_type_alias(node):
            pending.append(node.name)
            pending.append(node.value)
        else:
            pending.extend(ast.iter_child_nodes(node))


def nested_global_write_counts(tree: ast.Module) -> Mapping[str, int]:
    """Counts writes to `global`-declared names inside the module's scopes."""
    counts: Counter[str] = Counter()
    if not any(isinstance(node, ast.Global) for node in walk_tree(tree)):
        return counts
    pending: list[ast.AST] = list(tree.body)
    while pending:
        node = pending.pop()
        if isinstance(node, _SCOPE_NODES):
            counts.update(_scope_global_writes(node))
        else:
            pending.extend(ast.iter_child_nodes(node))
    return counts


def _is_wildcard_import(node: ast.AST) -> bool:
    """Reports whether `node` is a `from ... import *` statement."""
    return isinstance(node, ast.ImportFrom) and any(
        alias.name == "*" for alias in node.names
    )


def _scope_global_writes(scope: _ScopeNode) -> Counter[str]:
    """Counts `global`-declared writes in a scope and its nested scopes."""
    declared, writes, nested = _scan_scope_body(scope.body)
    counts: Counter[str] = Counter(
        {name: writes[name] for name in declared if writes[name]}
    )
    for child in nested:
        counts.update(_scope_global_writes(child))
    return counts


def _scan_scope_body(
    body: Sequence[ast.stmt],
) -> tuple[set[str], Counter[str], list[_ScopeNode]]:
    """Collects `global` names, own writes, and direct nested scopes."""
    declared: set[str] = set()
    writes: Counter[str] = Counter()
    nested: list[_ScopeNode] = []
    pending: list[ast.AST] = list(body)
    while pending:
        node = pending.pop()
        if isinstance(node, ast.Global):
            declared.update(node.names)
        elif isinstance(node, _SCOPE_NODES):
            writes[node.name] += 1
            pending.extend(_outer_evaluated_children(node))
            nested.append(node)
        elif isinstance(node, ast.Lambda):
            pending.extend(_lambda_defaults(node))
        elif isinstance(node, _COMP_NODES):
            pending.extend(_comprehension_outer_nodes(node))
        else:
            writes.update(_direct_module_bindings(node))
            pending.extend(ast.iter_child_nodes(node))
    return declared, writes, nested


def _comprehension_outer_nodes(node: _CompNode) -> list[ast.AST]:
    """Returns comprehension subnodes evaluated or walrus-bound outside."""
    outer: list[ast.AST] = []
    if node.generators:
        outer.append(node.generators[0].iter)
    pending: list[ast.AST] = [
        child for child in ast.iter_child_nodes(node) if child not in outer
    ]
    while pending:
        current = pending.pop()
        if isinstance(current, ast.NamedExpr):
            outer.append(current.target)
            pending.append(current.value)
        elif isinstance(current, ast.Lambda):
            pending.extend(_lambda_defaults(current))
        elif not isinstance(current, _SCOPE_NODES):
            pending.extend(ast.iter_child_nodes(current))
    return outer


def _direct_module_bindings(node: ast.AST) -> Iterator[str]:
    """Yields every name bound directly at `node` in its enclosing scope."""
    if isinstance(node, ast.Import):
        for alias in node.names:
            yield (alias.asname or alias.name).split(".")[0]
        return
    if isinstance(node, ast.ImportFrom):
        for alias in node.names:
            if alias.name != "*":
                yield alias.asname or alias.name
        return
    yield from non_import_bindings(node)


def non_import_bindings(node: ast.AST) -> Iterator[str]:
    """Yields names bound at `node` by non-import statements or expressions."""
    if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store | ast.Del):
        yield node.id
    elif isinstance(
        node, (*_SCOPE_NODES, ast.ExceptHandler, ast.MatchAs, ast.MatchStar)
    ):
        if node.name is not None:
            yield node.name
    elif isinstance(node, ast.MatchMapping) and node.rest is not None:
        yield node.rest


def _lambda_defaults(node: ast.Lambda) -> list[ast.AST]:
    """Returns default-value expressions on `node` evaluated in outer scope."""
    defaults: list[ast.AST] = list(node.args.defaults)
    defaults.extend(val for val in node.args.kw_defaults if val is not None)
    return defaults


def _outer_evaluated_children(node: _ScopeNode) -> list[ast.AST]:
    """Returns child nodes of a `def` or `class` evaluated in outer scope."""
    children: list[ast.AST] = list(node.decorator_list)
    if isinstance(node, ast.ClassDef):
        children.extend(node.bases)
        children.extend(node.keywords)
        return children
    children.extend(node.args.defaults)
    children.extend(val for val in node.args.kw_defaults if val is not None)
    for arg in (
        *node.args.posonlyargs,
        *node.args.args,
        *node.args.kwonlyargs,
        *([node.args.vararg] if node.args.vararg is not None else ()),
        *([node.args.kwarg] if node.args.kwarg is not None else ()),
    ):
        if arg.annotation is not None:
            children.append(arg.annotation)
    if node.returns is not None:
        children.append(node.returns)
    return children
