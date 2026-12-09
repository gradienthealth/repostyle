"""Top-level public constant candidate discovery for RS081."""

from __future__ import annotations

import ast
import re
from dataclasses import dataclass

from repostyle.rules._final_bindings import (
    TypingBindings,
    collect_typing_bindings,
    is_final_annotation,
    is_type_alias_annotation,
    is_typing_factory_call,
)
from repostyle.rules._final_scopes import module_binding_counts
from repostyle.rules._final_types import is_possible_type_expression

_PUBLIC_CONSTANT_PATTERN = re.compile(r"^[A-Z][A-Z0-9_]*$")
_TYPE_ALIAS_NODE = getattr(ast, "TypeAlias", None)


@dataclass(frozen=True)
class ConstantCandidate:
    """One top-level public constant eligible for a `Final` annotation."""

    name: str
    """Assigned identifier matching `^[A-Z][A-Z0-9_]*$`."""
    stmt: ast.Assign | ast.AnnAssign
    """Direct module-body assignment statement defining `name`."""


def find_constant_candidates(tree: ast.Module) -> tuple[ConstantCandidate, ...]:
    """Returns eligible public module-level constants missing `Final`."""
    bindings = collect_typing_bindings(tree)
    counts = module_binding_counts(tree)
    local_types, local_values = _seed_local_kinds(tree, bindings)
    candidates: list[ConstantCandidate] = []
    for stmt in tree.body:
        extracted = _single_name_assignment(stmt)
        if extracted is None:
            continue
        assign_stmt, name, annotation, value = extracted
        if _is_type_declaration(
            annotation,
            value,
            bindings,
            local_types=local_types,
            local_values=local_values,
        ):
            local_types.add(name)
            continue
        local_values.add(name)
        if _PUBLIC_CONSTANT_PATTERN.match(name) is None or counts[name] != 1:
            continue
        if annotation is not None and is_final_annotation(annotation, bindings):
            continue
        candidates.append(ConstantCandidate(name=name, stmt=assign_stmt))
    return tuple(candidates)


def _is_type_declaration(
    annotation: ast.expr | None,
    value: ast.expr,
    bindings: TypingBindings,
    *,
    local_types: set[str],
    local_values: set[str],
) -> bool:
    """Reports whether an assignment declares a type alias or factory."""
    if annotation is not None and is_type_alias_annotation(annotation, bindings):
        return True
    if is_typing_factory_call(value, bindings):
        return True
    return annotation is None and is_possible_type_expression(
        value, bindings, local_types, local_values, is_top=True
    )


def _seed_local_kinds(
    tree: ast.Module, bindings: TypingBindings
) -> tuple[set[str], set[str]]:
    """Pre-seeds module-level classes, functions, and explicit type aliases."""
    local_types: set[str] = set()
    local_values: set[str] = set()
    for stmt in tree.body:
        if isinstance(stmt, ast.ClassDef):
            local_types.add(stmt.name)
        elif isinstance(stmt, ast.FunctionDef | ast.AsyncFunctionDef):
            local_values.add(stmt.name)
        elif _TYPE_ALIAS_NODE is not None and isinstance(stmt, _TYPE_ALIAS_NODE):
            local_types.add(stmt.name.id)
        elif (
            isinstance(stmt, ast.AnnAssign)
            and isinstance(stmt.target, ast.Name)
            and is_type_alias_annotation(stmt.annotation, bindings)
        ):
            local_types.add(stmt.target.id)
    return local_types, local_values


def _single_name_assignment(
    stmt: ast.stmt,
) -> tuple[ast.Assign | ast.AnnAssign, str, ast.expr | None, ast.expr] | None:
    """Extracts `(stmt, name, annotation, value)` for a single assign."""
    if isinstance(stmt, ast.Assign):
        if len(stmt.targets) == 1 and isinstance(stmt.targets[0], ast.Name):
            return stmt, stmt.targets[0].id, None, stmt.value
        return None
    if (
        isinstance(stmt, ast.AnnAssign)
        and isinstance(stmt.target, ast.Name)
        and stmt.value is not None
    ):
        return stmt, stmt.target.id, stmt.annotation, stmt.value
    return None
