"""Top-level public constant candidate discovery for RS081."""

from __future__ import annotations

import ast
import re
from collections.abc import Mapping
from dataclasses import dataclass

from repostyle._ast_helpers import is_star_import
from repostyle._bindings import scope_bindings, scope_nodes
from repostyle.rules.idioms._final_bindings import (
    TypingBindings,
    collect_typing_bindings,
    is_final_annotation,
    is_type_alias_annotation,
)
from repostyle.rules.idioms._final_types import (
    is_clearly_non_type_value,
    is_literal_expression,
    is_type_producing_call,
)

_PUBLIC_CONSTANT_PATTERN = re.compile(r"^[A-Z][A-Z0-9_]*$")


@dataclass(frozen=True)
class ConstantCandidate:
    """One top-level public constant eligible for a `Final` annotation."""

    name: str
    """Assigned identifier matching `^[A-Z][A-Z0-9_]*$`."""
    stmt: ast.Assign | ast.AnnAssign
    """Direct module-body assignment statement defining `name`."""


def find_constant_candidates(tree: ast.Module) -> tuple[ConstantCandidate, ...]:
    """Returns eligible public module-level constants missing `Final`."""
    if any(is_star_import(node) for node in scope_nodes(tree.body)):
        return ()
    bindings = collect_typing_bindings(tree)
    counts = scope_bindings(tree).counts
    local_literals: set[str] = set()
    candidates: list[ConstantCandidate] = []
    for stmt in tree.body:
        extracted = _single_name_assignment(stmt)
        if extracted is None:
            continue
        assign_stmt, name, annotation, value = extracted
        if counts[name] == 1 and is_literal_expression(value, local_literals):
            local_literals.add(name)
        if _is_eligible_constant(
            name, annotation, value, bindings, counts, local_literals=local_literals
        ):
            candidates.append(ConstantCandidate(name=name, stmt=assign_stmt))
    return tuple(candidates)


def _is_eligible_constant(
    name: str,
    annotation: ast.expr | None,
    value: ast.expr,
    bindings: TypingBindings,
    counts: Mapping[str, int],
    *,
    local_literals: set[str],
) -> bool:
    """Reports whether a single-name assignment needs a `Final` annotation."""
    if _PUBLIC_CONSTANT_PATTERN.match(name) is None or counts[name] != 1:
        return False
    if is_type_producing_call(value, bindings.factory_names):
        return False
    if annotation is None:
        return is_clearly_non_type_value(value, local_literals, bindings.factory_names)
    return not is_type_alias_annotation(annotation, bindings) and not (
        is_final_annotation(annotation, bindings)
    )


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
