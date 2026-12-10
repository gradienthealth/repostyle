"""Checks for records unpacked into plain tuples.

RS079 flags a tuple literal in a function's own body that reads every field of
a first-party dataclass or `NamedTuple` in declaration order off one variable
when unambiguous local evidence shows that variable holds that record class.
Passing or comparing the record directly keeps its type and invariants intact.
"""

from __future__ import annotations

import ast
from collections import Counter
from collections.abc import Iterator, Sequence
from pathlib import Path

from repostyle._ast_helpers import FUNCTION_NODES, FunctionNode
from repostyle._bindings import binding_counts
from repostyle._shared import walk_tree
from repostyle.rules._violation import RS_RECORD_UNPACKED_TO_TUPLE, Violation
from repostyle.rules.records._class_index import build_index
from repostyle.rules.records._record_index import (
    RecordIndex,
    RecordInfo,
    build_record_index,
)

_EXCLUDED_BASES = frozenset({"self", "cls", "mcs"})
_MIN_TUPLE_ELEMENTS = 2
_NARROWING_CALLS = frozenset({"isinstance", "type"})
_STOP_NODES = (
    ast.FunctionDef,
    ast.AsyncFunctionDef,
    ast.ClassDef,
    ast.Lambda,
    ast.ListComp,
    ast.SetComp,
    ast.DictComp,
    ast.GeneratorExp,
)


def check_record_unpacked_to_tuple(
    files: Sequence[tuple[Path, str]],
) -> Iterator[tuple[Path, Violation]]:
    """Flags a tuple literal unpacking every field of a first-party record.

    Checks non-test function bodies (skipping module level, class bodies, and
    nested scopes/comprehensions). A tuple expression of at least two elements
    fires when every element reads an attribute off one bare name (excluding
    `self`, `cls`, `mcs`), that name is bound exactly once in the function's
    entire subtree by a parameter annotation or a single `x = Cls(...)` or
    `x: Cls = ...` in the function's own body (with no `global`/`nonlocal` or
    other binding anywhere in the subtree), the class name resolves uniquely at
    module level to a first-party dataclass or `NamedTuple` without overrides,
    string field annotations, or `ClassVar`/`InitVar`, and the attributes match
    its complete field list in declaration order.
    """
    if not files:
        return
    record_index = build_record_index(build_index(files))
    for path, tree, _ in record_index.sources:
        for function in _iter_functions(tree):
            yield from _check_function(function, path, record_index)


def _check_function(
    function: FunctionNode, path: Path, record_index: RecordIndex
) -> Iterator[tuple[Path, Violation]]:
    """Checks tuples in the own body of `function` against unique evidence."""
    candidates = [
        node
        for node in _iter_own_body(function.body)
        if isinstance(node, ast.Tuple) and _unpacked_attributes(node) is not None
    ]
    if not candidates:
        return
    evidence = _function_evidence(function, path, record_index)
    if not evidence:
        return
    for node in candidates:
        violation = _tuple_violation(node, evidence)
        if violation is not None:
            yield path, violation


def _function_evidence(
    function: FunctionNode, path: Path, record_index: RecordIndex
) -> dict[str, RecordInfo]:
    """Collects receiver evidence for names bound once in `function`.

    A nested `global` or `nonlocal` declaration counts against a name like a
    second binding, since the name refers to another object inside that scope.
    """
    nodes = (*getattr(function, "type_params", ()), function.args, *function.body)
    counts = Counter(binding_counts(nodes))
    counts.update(
        name
        for node in ast.walk(function)
        if isinstance(node, ast.Global | ast.Nonlocal)
        for name in node.names
    )
    narrowed = _narrowed_names(function.body)
    unique = frozenset(
        name for name, count in counts.items() if count == 1 and name not in narrowed
    )
    evidence: dict[str, RecordInfo] = {}
    args = function.args
    for arg in (*args.posonlyargs, *args.args, *args.kwonlyargs):
        if arg.arg in unique:
            record = record_index.resolve_annotation(arg.annotation, path)
            if record is not None:
                evidence[arg.arg] = record
    for node in _iter_own_body(function.body):
        local = _local_evidence(node, unique, path, record_index)
        if local is not None:
            name, record = local
            evidence[name] = record
    return evidence


def _iter_functions(tree: ast.Module) -> Iterator[FunctionNode]:
    """Yields every `FunctionDef` and `AsyncFunctionDef` in `tree`.

    They come in source order, an enclosing function before the ones it nests,
    which is the order a depth-first walk of the tree visits them.
    """
    functions = [node for node in walk_tree(tree) if isinstance(node, FUNCTION_NODES)]
    yield from sorted(functions, key=lambda node: (node.lineno, node.col_offset))


def _iter_own_body(statements: Sequence[ast.stmt]) -> Iterator[ast.AST]:
    """Yields nodes in a function's own body, stopping at nested scopes."""
    pending: list[ast.AST] = list(reversed(statements))
    while pending:
        node = pending.pop()
        if isinstance(node, _STOP_NODES):
            continue
        yield node
        pending.extend(reversed(list(ast.iter_child_nodes(node))))


def _local_evidence(
    node: ast.AST,
    unique: frozenset[str],
    path: Path,
    record_index: RecordIndex,
) -> tuple[str, RecordInfo] | None:
    """Extracts `(name, record)` from `x: Cls = ...` or `x = Cls(...)`."""
    if (
        isinstance(node, ast.AnnAssign)
        and isinstance(node.target, ast.Name)
        and node.value is not None
        and node.target.id in unique
    ):
        record = record_index.resolve_annotation(node.annotation, path)
        return None if record is None else (node.target.id, record)
    if (
        isinstance(node, ast.Assign)
        and len(node.targets) == 1
        and isinstance(node.targets[0], ast.Name)
        and isinstance(node.value, ast.Call)
        and node.targets[0].id in unique
    ):
        record = record_index.resolve_constructor(node.value, path)
        return None if record is None else (node.targets[0].id, record)
    return None


def _narrowed_names(statements: Sequence[ast.stmt]) -> frozenset[str]:
    """Collects bare names in `isinstance`, `type`, or `match` subjects."""
    names: set[str] = set()
    pending: list[ast.AST] = list(statements)
    while pending:
        node = pending.pop()
        if isinstance(node, ast.Match) and isinstance(node.subject, ast.Name):
            names.add(node.subject.id)
        elif (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id in _NARROWING_CALLS
            and node.args
            and isinstance(node.args[0], ast.Name)
        ):
            names.add(node.args[0].id)
        pending.extend(ast.iter_child_nodes(node))
    return frozenset(names)


def _tuple_violation(
    node: ast.Tuple, evidence: dict[str, RecordInfo]
) -> Violation | None:
    """Returns an RS079 violation when `node` unpacks a verified record."""
    unpacked = _unpacked_attributes(node)
    if unpacked is None:
        return None
    name, attrs = unpacked
    record = evidence.get(name)
    if record is None or attrs != record.fields:
        return None
    return Violation(
        node.lineno,
        node.col_offset + 1,
        RS_RECORD_UNPACKED_TO_TUPLE,
        f"unpacks '{name}' into a tuple matching every field of "
        + f"'{record.name}'; pass or compare '{name}' itself, or give "
        + f"'{record.name}' a method for this use",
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
