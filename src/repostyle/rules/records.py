"""Checks for records unpacked into plain tuples.

RS079 flags a tuple literal that reads every field of a first-party dataclass
or `NamedTuple` in declaration order off one variable when local type evidence
shows that variable holds that record class. Passing or comparing the record
directly keeps its type and invariants intact.
"""

from __future__ import annotations

import ast
from collections.abc import Iterator, Sequence
from pathlib import Path
from typing import NamedTuple

from repostyle.rules._class_index import build_index
from repostyle.rules._record_index import RecordIndex, TypeBinding, build_record_index
from repostyle.rules._record_scope import (
    ScopeMap,
    body_local_bindings,
    param_bindings,
    scope_with_loop_target,
)
from repostyle.rules._violation import RS_RECORD_UNPACKED_TO_TUPLE, Violation

_COMP_NODES = (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)
_EXCLUDED_BASES = frozenset({"self", "cls", "mcs"})
_FUNCTION_NODES = (ast.FunctionDef, ast.AsyncFunctionDef)
_MIN_TUPLE_ELEMENTS = 2


def check_record_unpacked_to_tuple(
    files: Sequence[tuple[Path, str]],
) -> Iterator[tuple[Path, Violation]]:
    """Flags a tuple literal unpacking every field of a first-party record.

    A tuple expression of at least two elements in a non-test Python module
    fires when every element is an attribute read on the same bare name (other
    than `self`, `cls`, or `mcs`), local type evidence identifies that name as
    a first-party dataclass or `NamedTuple` (parameter or local annotation,
    direct constructor call, or `for`/comprehension target over a typed
    iterable), and the attribute names match that record's complete field list
    in declaration order (including inherited dataclass fields when every base
    resolves). Partial or reordered field tuples, unverified or rebound
    receivers, ambiguous class names, assignment targets, and test modules are
    skipped.
    """
    if not files:
        return
    record_index = build_record_index(build_index(files))
    for path, tree, _ in record_index.sources:
        yield from _check_module(path, tree, record_index)


def _check_module(
    path: Path, tree: ast.Module, record_index: RecordIndex
) -> Iterator[tuple[Path, Violation]]:
    """Walks one module with an explicit stack and scoped receiver bindings."""
    module_scope = body_local_bindings(tree.body, {}, path, record_index)
    pending: list[_Frame] = [_Frame(stmt, module_scope) for stmt in reversed(tree.body)]
    while pending:
        node, scope = pending.pop()
        if isinstance(node, ast.Tuple):
            violation = _tuple_violation(node, scope)
            if violation is not None:
                yield path, violation
        pending.extend(reversed(_child_frames(node, scope, path, record_index)))


def _child_frames(
    node: ast.AST, scope: ScopeMap, path: Path, record_index: RecordIndex
) -> list[_Frame]:
    """Returns child AST nodes paired with the scope visible inside each."""
    if isinstance(node, _FUNCTION_NODES):
        return _function_frames(node, scope, path, record_index)
    if isinstance(node, ast.ClassDef):
        return _class_frames(node, scope, path, record_index)
    if isinstance(node, ast.Lambda):
        return _lambda_frames(node, scope)
    if isinstance(node, ast.For | ast.AsyncFor):
        return _for_frames(node, scope)
    if isinstance(node, _COMP_NODES):
        return _comprehension_frames(node, scope)
    return [_Frame(child, scope) for child in ast.iter_child_nodes(node)]


def _class_frames(
    node: ast.ClassDef,
    enclosing: ScopeMap,
    path: Path,
    record_index: RecordIndex,
) -> list[_Frame]:
    """Builds child frames for a class header and its body scope."""
    header = [*node.decorator_list, *node.bases, *node.keywords]
    frames = [_Frame(child, enclosing) for child in header]
    class_scope = body_local_bindings(node.body, enclosing, path, record_index)
    frames.extend(_Frame(stmt, class_scope) for stmt in node.body)
    return frames


def _comprehension_frames(
    node: ast.ListComp | ast.SetComp | ast.DictComp | ast.GeneratorExp,
    scope: ScopeMap,
) -> list[_Frame]:
    """Builds child frames for a comprehension with each generator's target."""
    frames: list[_Frame] = []
    current = dict(scope)
    tail_nodes: list[ast.AST] = (
        [node.key, node.value] if isinstance(node, ast.DictComp) else [node.elt]
    )
    for index, generator in enumerate(node.generators):
        frames.append(_Frame(generator.iter, current))
        following: list[ast.AST] = [
            *generator.ifs,
            *node.generators[index + 1 :],
            *tail_nodes,
        ]
        current = scope_with_loop_target(
            current, generator.target, generator.iter, following
        )
        frames.extend(_Frame(clause, current) for clause in generator.ifs)
    frames.extend(_Frame(tail, current) for tail in tail_nodes)
    return frames


def _for_frames(node: ast.For | ast.AsyncFor, scope: ScopeMap) -> list[_Frame]:
    """Builds child frames for a `for` loop with its bound loop target."""
    loop_scope = scope_with_loop_target(scope, node.target, node.iter, node.body)
    frames = [_Frame(node.iter, scope)]
    frames.extend(_Frame(stmt, loop_scope) for stmt in node.body)
    frames.extend(_Frame(stmt, scope) for stmt in node.orelse)
    return frames


def _function_frames(
    node: ast.FunctionDef | ast.AsyncFunctionDef,
    enclosing: ScopeMap,
    path: Path,
    record_index: RecordIndex,
) -> list[_Frame]:
    """Builds child frames for a function's header and body."""
    frames = [_Frame(child, enclosing) for child in _header_nodes(node)]
    params = param_bindings(node, path, record_index)
    fn_scope = body_local_bindings(
        node.body, enclosing, path, record_index, initial_bindings=params
    )
    frames.extend(_Frame(stmt, fn_scope) for stmt in node.body)
    return frames


def _lambda_frames(node: ast.Lambda, enclosing: ScopeMap) -> list[_Frame]:
    """Builds child frames for a lambda's defaults and shadowed body."""
    kw_defaults = [d for d in node.args.kw_defaults if d is not None]
    frames = [_Frame(child, enclosing) for child in (*node.args.defaults, *kw_defaults)]
    body_scope = dict(enclosing)
    for name in _all_param_names(node.args):
        body_scope[name] = TypeBinding()
    frames.append(_Frame(node.body, body_scope))
    return frames


def _all_param_names(args: ast.arguments) -> Iterator[str]:
    """Yields every parameter name declared by `args`."""
    for arg in (*args.posonlyargs, *args.args, *args.kwonlyargs):
        yield arg.arg
    for extra in (args.vararg, args.kwarg):
        if extra is not None:
            yield extra.arg


def _header_nodes(node: ast.FunctionDef | ast.AsyncFunctionDef) -> list[ast.AST]:
    """Returns expressions evaluated in the enclosing scope for `node`."""
    kw_defaults = [d for d in node.args.kw_defaults if d is not None]
    return [*node.decorator_list, *node.args.defaults, *kw_defaults]


def _tuple_violation(node: ast.Tuple, scope: ScopeMap) -> Violation | None:
    """Returns an RS079 violation when `node` unpacks a known record whole."""
    unpacked = _unpacked_attributes(node)
    if unpacked is None:
        return None
    name, attrs = unpacked
    binding = scope.get(name)
    if binding is None or binding.record is None or attrs != binding.record.fields:
        return None
    return Violation(
        node.lineno,
        node.col_offset + 1,
        RS_RECORD_UNPACKED_TO_TUPLE,
        f"unpacks '{name}' into a tuple matching every field of "
        f"'{binding.record.name}'; pass or compare '{name}' itself",
    )


def _unpacked_attributes(node: ast.Tuple) -> tuple[str, tuple[str, ...]] | None:
    """Returns `(base, attrs)` for a tuple reading fields off one bare name."""
    if not isinstance(node.ctx, ast.Load) or len(node.elts) < _MIN_TUPLE_ELEMENTS:
        return None
    base: str | None = None
    attrs: list[str] = []
    for element in node.elts:
        if not isinstance(element, ast.Attribute) or not isinstance(
            element.value, ast.Name
        ):
            return None
        if base is None:
            base = element.value.id
        elif element.value.id != base:
            return None
        attrs.append(element.attr)
    if base is None or base in _EXCLUDED_BASES:
        return None
    return base, tuple(attrs)


class _Frame(NamedTuple):
    """One AST node paired with the type bindings visible at that point."""

    node: ast.AST
    scope: ScopeMap
