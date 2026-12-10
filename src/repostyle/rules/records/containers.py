"""Mutable-container exposure rule: keep public boundaries read-only.

RS080 flags two places where a non-test Python module exposes a mutable
container type in its type annotations:
1. A public module-level function or a public method of a public module-level
   class whose return annotation has a mutable container as its outer type (or
   as a branch of a top-level union).
2. A field of a verified frozen dataclass (`@dataclass(frozen=True)` or
   `@dataclasses.dataclass(frozen=True)`) annotated with one.

Typing the boundary with `tuple`/`Sequence`, `Mapping`,
`frozenset`/`AbstractSet`, or `bytes` lets type checkers reject caller mutation
of shared or immutable state.
"""

from __future__ import annotations

import ast
from collections.abc import Iterator, Sequence
from pathlib import Path
from typing import NamedTuple

from repostyle._shared import walk_tree
from repostyle.rules._violation import RS_MUTABLE_CONTAINER_EXPOSURE, Violation
from repostyle.rules.records._class_index import build_index
from repostyle.rules.records._container_annotations import (
    StdlibImports,
    is_frozen_dataclass,
    is_override_method,
    outer_mutable_container,
)
from repostyle.rules.records._container_index import (
    ClassEntry,
    RepoClassIndex,
    build_repo_class_index,
)
from repostyle.rules.records._container_scopes import (
    class_scope_bindings,
    function_scope_bindings,
)
from repostyle.rules.records._record_imports import ModuleParts, module_parts

_FUNCTION_NODES = (ast.FunctionDef, ast.AsyncFunctionDef)

_FunctionNode = ast.FunctionDef | ast.AsyncFunctionDef


def check_mutable_container_exposure(
    files: Sequence[tuple[Path, str]],
) -> Iterator[tuple[Path, Violation]]:
    """Flags public returns and frozen fields typed as mutable containers.

    Checks non-test Python modules without star imports (`from ... import *`).
    Flags (a) any public module-level function or public method (including
    `@property`) of a public module-level class whose return annotation's outer
    type (or any member of a top-level union) is a mutable container, and (b)
    any field of a verified `@dataclasses.dataclass(frozen=True)` class
    annotated with one. Skips private and dunder names, nested functions,
    `@override` methods, methods of classes inheriting from any base outside
    the repository index (other than `object` and typing `Generic`/`Protocol`),
    `ClassVar`/`InitVar` fields, nested generic type arguments, shadowed
    builtins, unverified imports, and unparseable string annotations.
    """
    if not files:
        return
    repo_index = build_repo_class_index(build_index(files))
    for path, tree, relative in repo_index.sources:
        if path.name == "conftest.py":
            continue
        stdlib = repo_index.stdlib_imports.get(path)
        if stdlib is None or stdlib.has_star_import:
            continue
        mod_parts = module_parts(relative)
        for violation in _check_module(tree, path, mod_parts, stdlib, repo_index):
            yield path, violation


def _check_module(
    tree: ast.Module,
    path: Path,
    mod_parts: ModuleParts,
    stdlib: StdlibImports,
    repo_index: RepoClassIndex,
) -> Iterator[Violation]:
    """Yields RS080 violations for public returns and frozen fields."""
    has_nested = _has_nested_class(tree)
    for stmt in tree.body:
        if isinstance(stmt, _FUNCTION_NODES):
            yield from _check_module_function(stmt, stdlib, has_nested=has_nested)
        elif isinstance(stmt, ast.ClassDef):
            yield from _check_module_class(
                stmt, path, mod_parts, stdlib, repo_index, has_nested=has_nested
            )
        elif has_nested:
            yield from _check_nested_frozen_classes(
                (stmt,), stdlib, stdlib.module_bound_names
            )


def _check_module_class(
    stmt: ast.ClassDef,
    path: Path,
    mod_parts: ModuleParts,
    stdlib: StdlibImports,
    repo_index: RepoClassIndex,
    *,
    has_nested: bool,
) -> Iterator[Violation]:
    """Checks one module-level class for frozen fields and public methods.

    Classes nested in its body are checked only when `has_nested` is set.
    """
    class_shadowed = stdlib.module_bound_names | class_scope_bindings(stmt)
    yield from _check_frozen_fields(stmt, stdlib, class_shadowed)
    if not stmt.name.startswith("_") and repo_index.has_only_known_bases(
        ClassEntry(path, mod_parts, stmt)
    ):
        yield from _check_public_methods(stmt, stdlib, class_shadowed)
    if has_nested:
        yield from _check_nested_frozen_classes(stmt.body, stdlib, class_shadowed)


def _check_module_function(
    stmt: _FunctionNode, stdlib: StdlibImports, *, has_nested: bool
) -> Iterator[Violation]:
    """Checks one module-level function and any frozen classes inside it.

    Classes nested in its body are checked only when `has_nested` is set.
    """
    is_checked = not stmt.name.startswith("_") and stmt.returns is not None
    if not is_checked and not has_nested:
        return
    func_shadowed = stdlib.module_bound_names | function_scope_bindings(stmt)
    if is_checked:
        violation = _return_violation(stmt, None, stdlib, func_shadowed)
        if violation is not None:
            yield violation
    if has_nested:
        yield from _check_nested_frozen_classes(stmt.body, stdlib, func_shadowed)


def _check_nested_frozen_classes(
    nodes: Sequence[ast.AST], stdlib: StdlibImports, shadowed: frozenset[str]
) -> Iterator[Violation]:
    """Yields RS080 violations for frozen dataclasses nested inside `nodes`."""
    pending: list[_NestedFrame] = [
        _NestedFrame(node, shadowed) for node in reversed(nodes)
    ]
    while pending:
        node, current_shadowed = pending.pop()
        if isinstance(node, ast.ClassDef):
            next_shadowed = current_shadowed | class_scope_bindings(node)
            yield from _check_frozen_fields(node, stdlib, next_shadowed)
            pending.extend(
                _NestedFrame(child, next_shadowed) for child in reversed(node.body)
            )
        elif isinstance(node, _FUNCTION_NODES):
            next_shadowed = current_shadowed | function_scope_bindings(node)
            pending.extend(
                _NestedFrame(child, next_shadowed) for child in reversed(node.body)
            )
        else:
            children = list(ast.iter_child_nodes(node))
            pending.extend(
                _NestedFrame(child, current_shadowed) for child in reversed(children)
            )


def _check_frozen_fields(
    node: ast.ClassDef, stdlib: StdlibImports, shadowed: frozenset[str]
) -> Iterator[Violation]:
    """Yields RS080 violations for mutable fields on a frozen dataclass."""
    if not is_frozen_dataclass(node, stdlib):
        return
    for member in node.body:
        if (
            not isinstance(member, ast.AnnAssign)
            or member.simple == 0
            or not isinstance(member.target, ast.Name)
        ):
            continue
        container = outer_mutable_container(member.annotation, stdlib, shadowed)
        if container is None:
            continue
        yield Violation(
            member.annotation.lineno,
            member.annotation.col_offset + 1,
            RS_MUTABLE_CONTAINER_EXPOSURE,
            f"frozen dataclass field '{node.name}.{member.target.id}' exposes "
            + f"mutable container '{container.name}'; use {container.replacement}",
        )


def _check_public_methods(
    cls: ast.ClassDef, stdlib: StdlibImports, class_shadowed: frozenset[str]
) -> Iterator[Violation]:
    """Yields RS080 violations for public non-override methods of `cls`."""
    for member in cls.body:
        if (
            not isinstance(member, _FUNCTION_NODES)
            or member.name.startswith("_")
            or is_override_method(member, stdlib)
        ):
            continue
        method_shadowed = class_shadowed | function_scope_bindings(member)
        violation = _return_violation(member, cls.name, stdlib, method_shadowed)
        if violation is not None:
            yield violation


def _has_nested_class(tree: ast.Module) -> bool:
    """Reports whether `tree` defines a class anywhere below its top level."""
    top_level = sum(isinstance(node, ast.ClassDef) for node in tree.body)
    return sum(isinstance(node, ast.ClassDef) for node in walk_tree(tree)) > top_level


def _return_violation(
    func: _FunctionNode,
    class_name: str | None,
    stdlib: StdlibImports,
    shadowed: frozenset[str],
) -> Violation | None:
    """Returns a violation when `func` returns an outer mutable container."""
    if func.returns is None:
        return None
    container = outer_mutable_container(func.returns, stdlib, shadowed)
    if container is None:
        return None
    label = (
        f"public method '{class_name}.{func.name}'"
        if class_name is not None
        else f"public function '{func.name}'"
    )
    return Violation(
        func.returns.lineno,
        func.returns.col_offset + 1,
        RS_MUTABLE_CONTAINER_EXPOSURE,
        f"{label} returns mutable container '{container.name}'; "
        + f"use {container.replacement}",
    )


class _NestedFrame(NamedTuple):
    """One AST node paired with the names shadowed in its enclosing scopes."""

    node: ast.AST
    shadowed: frozenset[str]
