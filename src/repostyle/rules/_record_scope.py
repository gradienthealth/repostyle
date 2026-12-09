"""Conservative receiver type-evidence tracking for RS079.

Resolves local annotations, constructor calls, parameters, and `for` or
comprehension loop targets over typed iterables into per-scope `TypeBinding`
maps. Any name with more than one binding in a scope (including assignments,
augmented assignments, `for` or comprehension targets, walrus targets, `with`,
`except`, `del`, imports, or bindings inside nested class bodies) receives no
evidence so stale types are never carried across rebindings.
"""

from __future__ import annotations

import ast
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from repostyle.rules._mutation_scope import unpack_target
from repostyle.rules._record_index import RecordIndex, RecordInfo, TypeBinding

_COMP_NODES = (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)
_FUNCTION_NODES = (ast.FunctionDef, ast.AsyncFunctionDef)
_ITER_WRAPPERS = frozenset(
    {"frozenset", "iter", "list", "reversed", "set", "sorted", "tuple"}
)

ScopeMap = dict[str, TypeBinding]


def body_local_bindings(
    statements: Sequence[ast.stmt],
    base_scope: ScopeMap,
    path: Path,
    record_index: RecordIndex,
    *,
    initial_bindings: ScopeMap | None = None,
) -> ScopeMap:
    """Computes conservative type bindings across one block's own scope."""
    collector = _LocalScopeCollector(path=path, record_index=record_index)
    if initial_bindings is not None:
        for name, binding in initial_bindings.items():
            collector.add_binding(name, binding)
    collector.collect(statements)
    return collector.merge(base_scope)


def param_bindings(
    node: ast.FunctionDef | ast.AsyncFunctionDef,
    path: Path,
    record_index: RecordIndex,
) -> ScopeMap:
    """Resolves every parameter annotation of `node`, shadowing outer names."""
    args = node.args
    regular = [*args.posonlyargs, *args.args, *args.kwonlyargs]
    bindings = {
        arg.arg: record_index.resolve_annotation(arg.annotation, path)
        for arg in regular
    }
    for extra in (args.vararg, args.kwarg):
        if extra is not None:
            bindings[extra.arg] = TypeBinding()
    return bindings


def scope_with_loop_target(
    scope: ScopeMap,
    target: ast.expr,
    iter_expr: ast.expr,
    body_nodes: Iterable[ast.AST],
) -> ScopeMap:
    """Returns `scope` updated with a `for` or comprehension target binding."""
    updated = dict(scope)
    rebound = _rebound_in_nodes(body_nodes)
    for name in _bare_names(target):
        updated[name] = TypeBinding()
    if isinstance(target, ast.Name) and target.id not in rebound:
        updated[target.id] = TypeBinding(record=_iter_element_record(iter_expr, scope))
    elif _is_enumerate_unpack(target, iter_expr):
        assert isinstance(target, ast.Tuple | ast.List)
        assert isinstance(target.elts[1], ast.Name)
        assert isinstance(iter_expr, ast.Call)
        if target.elts[1].id not in rebound:
            elem = _iter_element_record(iter_expr.args[0], scope)
            updated[target.elts[1].id] = TypeBinding(record=elem)
    return updated


@dataclass
class _LocalScopeCollector:
    """Counts every binding per name in a block; >1 binding clears evidence."""

    path: Path
    record_index: RecordIndex
    events: dict[str, list[TypeBinding]] = field(default_factory=dict)

    def add_binding(self, name: str, binding: TypeBinding) -> None:
        """Records one binding event for `name`."""
        self.events.setdefault(name, []).append(binding)

    def collect(self, statements: Sequence[ast.stmt]) -> None:
        """Walks `statements` without entering nested function bodies."""
        pending: list[ast.AST] = list(statements)
        while pending:
            node = pending.pop()
            if isinstance(node, (*_FUNCTION_NODES, ast.Lambda)):
                if isinstance(node, _FUNCTION_NODES):
                    self.add_binding(node.name, TypeBinding())
                continue
            if isinstance(node, ast.ClassDef):
                self.add_binding(node.name, TypeBinding())
                for name in _rebound_in_nodes(node.body):
                    self.add_binding(name, TypeBinding())
                continue
            self._visit_node(node)
            pending.extend(ast.iter_child_nodes(node))

    def merge(self, base_scope: ScopeMap) -> ScopeMap:
        """Combines inherited scope with single-binding local evidence."""
        merged = dict(base_scope)
        for name, bindings in self.events.items():
            merged[name] = bindings[0] if len(bindings) == 1 else TypeBinding()
        return merged

    def _record_assign(self, node: ast.Assign) -> None:
        """Records constructor bindings or empty events for an `Assign`."""
        for target in node.targets:
            if isinstance(target, ast.Name):
                self._record_value(target.id, node.value)
            else:
                for name in _bare_names(target):
                    self.add_binding(name, TypeBinding())

    def _record_value(self, name: str, value: ast.expr) -> None:
        """Records one RHS binding for `name`."""
        record = (
            self.record_index.resolve_constructor(value, self.path)
            if isinstance(value, ast.Call)
            else None
        )
        self.add_binding(name, TypeBinding(record=record))

    def _visit_node(self, node: ast.AST) -> None:
        """Records every binding event introduced by `node`."""
        if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            binding = self.record_index.resolve_annotation(node.annotation, self.path)
            self.add_binding(node.target.id, binding)
        elif isinstance(node, ast.Assign):
            self._record_assign(node)
        elif isinstance(node, ast.NamedExpr):
            self._record_value(node.target.id, node.value)
        else:
            for name in _other_bound_names(node):
                self.add_binding(name, TypeBinding())


def _is_enumerate_unpack(target: ast.expr, iter_expr: ast.expr) -> bool:
    """Reports whether `target` unpacks a 2-tuple from `enumerate(...)`."""
    return (
        isinstance(target, ast.Tuple | ast.List)
        and len(target.elts) == 2
        and isinstance(target.elts[1], ast.Name)
        and isinstance(iter_expr, ast.Call)
        and isinstance(iter_expr.func, ast.Name)
        and iter_expr.func.id == "enumerate"
        and bool(iter_expr.args)
    )


def _iter_element_record(expr: ast.expr, scope: ScopeMap) -> RecordInfo | None:
    """Resolves the record element type of an iterable expression."""
    current = expr
    while (
        isinstance(current, ast.Call)
        and isinstance(current.func, ast.Name)
        and current.func.id in _ITER_WRAPPERS
        and current.args
    ):
        current = current.args[0]
    if isinstance(current, ast.Name):
        binding = scope.get(current.id)
        return None if binding is None else binding.element_record
    return None


def _rebound_in_nodes(nodes: Iterable[ast.AST]) -> frozenset[str]:
    """Returns names bound anywhere in `nodes` outside nested functions."""
    names: set[str] = set()
    pending: list[ast.AST] = list(nodes)
    while pending:
        node = pending.pop()
        if isinstance(node, (*_FUNCTION_NODES, ast.Lambda)):
            if isinstance(node, _FUNCTION_NODES):
                names.add(node.name)
            continue
        names.update(_node_bound_names(node))
        pending.extend(ast.iter_child_nodes(node))
    return frozenset(names)


def _node_bound_names(node: ast.AST) -> Iterator[str]:
    """Yields every bare name bound or deleted by `node`."""
    if isinstance(node, ast.Assign):
        for target in node.targets:
            yield from _bare_names(target)
    elif isinstance(node, ast.AnnAssign | ast.NamedExpr):
        yield from _bare_names(node.target)
    elif isinstance(node, ast.ClassDef):
        yield node.name
    else:
        yield from _other_bound_names(node)


def _other_bound_names(node: ast.AST) -> Iterator[str]:
    """Yields names bound by non-`Assign` statements, loops, and deletions."""
    for target in _other_targets(node):
        yield from _bare_names(target)
    yield from _pattern_or_import_names(node)


def _bare_names(target: ast.expr) -> Iterator[str]:
    """Yields bare `Name` identifiers directly bound by `target`."""
    for leaf in unpack_target(target):
        if isinstance(leaf, ast.Name):
            yield leaf.id


def _other_targets(node: ast.AST) -> Sequence[ast.expr]:
    """Returns target expressions of loops, deletes, and `with` clauses."""
    if isinstance(node, ast.AugAssign | ast.For | ast.AsyncFor | ast.comprehension):
        return (node.target,)
    if isinstance(node, ast.Delete):
        return node.targets
    if isinstance(node, ast.With | ast.AsyncWith):
        return tuple(
            item.optional_vars for item in node.items if item.optional_vars is not None
        )
    return ()


def _pattern_or_import_names(node: ast.AST) -> Iterator[str]:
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
