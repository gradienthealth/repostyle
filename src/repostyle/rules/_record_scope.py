"""Scoped receiver type-evidence tracking for RS079.

Resolves local annotations, constructor calls, parameters, and `for` or
comprehension loop targets over typed iterables into per-scope `TypeBinding`
maps without descending recursively into deep expressions.
"""

from __future__ import annotations

import ast
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from repostyle.rules._mutation_scope import unpack_target
from repostyle.rules._record_index import RecordIndex, RecordInfo, TypeBinding

_COMP_NODES = (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)
_FUNCTION_NODES = (ast.FunctionDef, ast.AsyncFunctionDef)
_ITER_WRAPPERS = frozenset(
    {"frozenset", "iter", "list", "reversed", "set", "sorted", "tuple"}
)
_NESTED_SCOPE_NODES = (
    ast.FunctionDef,
    ast.AsyncFunctionDef,
    ast.ClassDef,
    ast.Lambda,
)

ScopeMap = dict[str, TypeBinding]


def body_local_bindings(
    statements: Sequence[ast.stmt],
    base_scope: ScopeMap,
    path: Path,
    record_index: RecordIndex,
) -> ScopeMap:
    """Computes local variable type bindings across one block's own scope."""
    collector = _LocalScopeCollector(path=path, record_index=record_index)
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
    scope: ScopeMap, target: ast.expr, iter_expr: ast.expr
) -> ScopeMap:
    """Returns `scope` updated with the loop variable bound by `iter_expr`."""
    updated = dict(scope)
    for name in _bare_names(target):
        updated[name] = TypeBinding()
    if isinstance(target, ast.Name):
        updated[target.id] = TypeBinding(record=_iter_element_record(iter_expr, scope))
    elif _is_enumerate_unpack(target, iter_expr):
        assert isinstance(target, ast.Tuple | ast.List)
        assert isinstance(target.elts[1], ast.Name)
        assert isinstance(iter_expr, ast.Call)
        elem = _iter_element_record(iter_expr.args[0], scope)
        updated[target.elts[1].id] = TypeBinding(record=elem)
    return updated


@dataclass
class _LocalScopeCollector:
    """Accumulates annotations, constructor calls, and shadows in a block."""

    path: Path
    record_index: RecordIndex
    annotated: ScopeMap = field(default_factory=dict)
    assigned: dict[str, list[TypeBinding]] = field(default_factory=dict)
    shadowed: set[str] = field(default_factory=set)

    def collect(self, statements: Sequence[ast.stmt]) -> None:
        """Walks `statements` without descending into nested scopes."""
        pending: list[ast.AST] = list(statements)
        while pending:
            node = pending.pop()
            if isinstance(node, _NESTED_SCOPE_NODES):
                if isinstance(node, (*_FUNCTION_NODES, ast.ClassDef)):
                    self.shadowed.add(node.name)
                continue
            self._visit_node(node)
            if not isinstance(node, _COMP_NODES):
                pending.extend(ast.iter_child_nodes(node))

    def merge(self, base_scope: ScopeMap) -> ScopeMap:
        """Combines inherited scope with collected annotations and bindings."""
        merged = dict(base_scope)
        for name in self.shadowed:
            merged[name] = TypeBinding()
        for name, bindings in self.assigned.items():
            merged[name] = _unify_bindings(bindings)
        merged.update(self.annotated)
        return merged

    def _record_annotation(self, name: str, annotation: ast.expr) -> None:
        """Records a local annotation binding or shadows `name`."""
        binding = self.record_index.resolve_annotation(annotation, self.path)
        if binding.record is None and binding.element_record is None:
            self.shadowed.add(name)
        else:
            self.annotated[name] = binding

    def _record_assign(self, node: ast.Assign) -> None:
        """Records constructor bindings or shadows for an `Assign`."""
        for target in node.targets:
            if isinstance(target, ast.Name):
                self._record_value(target.id, node.value)
            else:
                self.shadowed.update(_bare_names(target))

    def _record_value(self, name: str, value: ast.expr) -> None:
        """Records one RHS binding for `name`, ignoring `None` defaults."""
        if isinstance(value, ast.Constant) and value.value is None:
            return
        record = (
            self.record_index.resolve_constructor(value, self.path)
            if isinstance(value, ast.Call)
            else None
        )
        self.assigned.setdefault(name, []).append(TypeBinding(record=record))

    def _record_with(self, node: ast.With | ast.AsyncWith) -> None:
        """Shadows names bound by `with ... as` clauses."""
        for item in node.items:
            if item.optional_vars is not None:
                self.shadowed.update(_bare_names(item.optional_vars))

    def _visit_node(self, node: ast.AST) -> None:
        """Records one statement's annotation, constructor call, or shadow."""
        if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            self._record_annotation(node.target.id, node.annotation)
        elif isinstance(node, ast.Assign):
            self._record_assign(node)
        elif isinstance(node, ast.NamedExpr):
            self._record_value(node.target.id, node.value)
        elif isinstance(node, ast.With | ast.AsyncWith):
            self._record_with(node)
        elif isinstance(node, ast.ExceptHandler) and node.name is not None:
            self.shadowed.add(node.name)


def _bare_names(target: ast.expr) -> Iterator[str]:
    """Yields bare `Name` identifiers directly bound by `target`."""
    for leaf in unpack_target(target):
        if isinstance(leaf, ast.Name):
            yield leaf.id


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


def _unify_bindings(bindings: list[TypeBinding]) -> TypeBinding:
    """Returns the unique record binding when all assignments agree."""
    if not bindings or bindings[0].record is None:
        return TypeBinding()
    first = bindings[0]
    if all(item.record == first.record for item in bindings[1:]):
        return first
    return TypeBinding()
