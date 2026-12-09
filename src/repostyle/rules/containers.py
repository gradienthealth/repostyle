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

from repostyle.rules._class_index import build_index
from repostyle.rules._container_annotations import (
    StdlibImports,
    is_frozen_dataclass,
    is_override_method,
    outer_mutable_container,
)
from repostyle.rules._container_index import (
    ClassEntry,
    RepoClassIndex,
    build_repo_class_index,
)
from repostyle.rules._record_imports import ModuleParts, module_parts
from repostyle.rules._violation import RS_MUTABLE_CONTAINER_EXPOSURE, Violation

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
    for stmt in tree.body:
        if isinstance(stmt, _FUNCTION_NODES):
            yield from _check_module_function(stmt, stdlib)
        elif isinstance(stmt, ast.ClassDef):
            yield from _check_module_class(stmt, path, mod_parts, stdlib, repo_index)
        else:
            yield from _check_nested_frozen_classes((stmt,), stdlib)


def _check_module_class(
    stmt: ast.ClassDef,
    path: Path,
    mod_parts: ModuleParts,
    stdlib: StdlibImports,
    repo_index: RepoClassIndex,
) -> Iterator[Violation]:
    """Checks one module-level class for frozen fields and public methods."""
    yield from _check_frozen_fields(stmt, stdlib)
    if not stmt.name.startswith("_") and repo_index.has_only_known_bases(
        ClassEntry(path, mod_parts, stmt)
    ):
        yield from _check_public_methods(stmt, stdlib)
    yield from _check_nested_frozen_classes(stmt.body, stdlib)


def _check_module_function(
    stmt: _FunctionNode, stdlib: StdlibImports
) -> Iterator[Violation]:
    """Checks one module-level function and any frozen classes inside it."""
    if not stmt.name.startswith("_"):
        violation = _return_violation(stmt, None, stdlib)
        if violation is not None:
            yield violation
    yield from _check_nested_frozen_classes(stmt.body, stdlib)


def _check_nested_frozen_classes(
    nodes: Sequence[ast.AST], stdlib: StdlibImports
) -> Iterator[Violation]:
    """Yields RS080 violations for frozen dataclasses nested inside `nodes`."""
    pending: list[ast.AST] = list(reversed(nodes))
    while pending:
        node = pending.pop()
        if isinstance(node, ast.ClassDef):
            yield from _check_frozen_fields(node, stdlib)
            pending.extend(reversed(node.body))
        else:
            pending.extend(reversed(list(ast.iter_child_nodes(node))))


def _check_frozen_fields(
    node: ast.ClassDef, stdlib: StdlibImports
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
        container = outer_mutable_container(member.annotation, stdlib)
        if container is None:
            continue
        yield Violation(
            member.annotation.lineno,
            member.annotation.col_offset + 1,
            RS_MUTABLE_CONTAINER_EXPOSURE,
            f"frozen dataclass field '{node.name}.{member.target.id}' exposes "
            f"mutable container '{container.name}'; use {container.replacement}",
        )


def _check_public_methods(
    cls: ast.ClassDef, stdlib: StdlibImports
) -> Iterator[Violation]:
    """Yields RS080 violations for public non-override methods of `cls`."""
    for member in cls.body:
        if (
            not isinstance(member, _FUNCTION_NODES)
            or member.name.startswith("_")
            or is_override_method(member, stdlib)
        ):
            continue
        violation = _return_violation(member, cls.name, stdlib)
        if violation is not None:
            yield violation


def _return_violation(
    func: _FunctionNode, class_name: str | None, stdlib: StdlibImports
) -> Violation | None:
    """Returns a violation when `func` returns an outer mutable container."""
    if func.returns is None:
        return None
    container = outer_mutable_container(func.returns, stdlib)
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
        f"use {container.replacement}",
    )
