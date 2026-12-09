"""Rewrites public module-level constants for RS081 (`final-constant`)."""

from __future__ import annotations

import ast
import tokenize
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from repostyle._shared import _parse_python
from repostyle.rules._constant_import_merge import TextEdit
from repostyle.rules._constant_imports import plan_final_import
from repostyle.rules._constant_tokens import (
    SourceTokens,
    build_source_tokens,
    char_col,
    is_wrapping_parens,
    next_significant,
    token_offset,
    tokens_until_equals,
)
from repostyle.rules._final_bindings import collect_typing_bindings
from repostyle.rules._final_candidates import (
    ConstantCandidate,
    find_constant_candidates,
)


@dataclass(frozen=True)
class _StatementPlan:
    """Deferred character edits for one constant, awaiting the `Final` name."""

    lineno: int
    """1-based opening line of the constant statement."""
    edits: tuple[tuple[int, int, str], ...]
    """Tuples of `(start, end, template)` with `{ref}` for the `Final` name."""

    def render(self, final_ref: str) -> list[TextEdit]:
        """Materializes edits using the resolved `final_ref` spelling."""
        return [
            TextEdit(start=s, end=e, replacement=template.replace("{ref}", final_ref))
            for s, e, template in self.edits
        ]


def apply_final_constant_fix(
    path: Path, source: str, skip_lines: frozenset[int]
) -> str:
    """Rewrites eligible public constants in `source` to carry `Final`."""
    tree = _parse_python(path, source)
    if not isinstance(tree, ast.Module):
        return source
    edits = _collect_edits(tree, source, skip_lines)
    if not edits:
        return source
    rewritten = _apply_edits(source, edits)
    try:
        ast.parse(rewritten)
    except SyntaxError:
        return source
    return rewritten


def _apply_edits(source: str, edits: Sequence[TextEdit]) -> str:
    """Applies non-overlapping `TextEdit` replacements from back to front."""
    result = source
    for edit in sorted(edits, key=lambda item: (item.start, item.end), reverse=True):
        result = result[: edit.start] + edit.replacement + result[edit.end :]
    return result


def _collect_edits(
    tree: ast.Module, source: str, skip_lines: frozenset[int]
) -> list[TextEdit]:
    """Computes statement and import edits for one module, or an empty list."""
    candidates = [
        candidate
        for candidate in find_constant_candidates(tree)
        if candidate.stmt.lineno not in skip_lines
    ]
    if not candidates:
        return []
    view = build_source_tokens(source)
    if view is None:
        return []
    plans = _plan_statements(candidates, view)
    if not plans:
        return []
    bindings = collect_typing_bindings(tree)
    earliest_line = min(plan.lineno for plan in plans)
    import_plan = plan_final_import(
        tree, source, view.line_starts, bindings, earliest_line
    )
    if import_plan is None:
        return []
    edits: list[TextEdit] = []
    if import_plan.edit is not None:
        edits.append(import_plan.edit)
    for plan in plans:
        edits.extend(plan.render(import_plan.final_ref))
    return edits


def _plan_statements(
    candidates: Sequence[ConstantCandidate], view: SourceTokens
) -> list[_StatementPlan]:
    """Builds rewrite plans for every fixable constant in `candidates`."""
    plans: list[_StatementPlan] = []
    for candidate in candidates:
        stmt = candidate.stmt
        end_line = stmt.end_lineno or stmt.lineno
        if any(
            line in view.type_comment_lines for line in range(stmt.lineno, end_line + 1)
        ):
            continue
        col = char_col(view.lines[stmt.lineno - 1], stmt.col_offset)
        name_position = view.token_index.get((stmt.lineno, col))
        if name_position is None:
            continue
        tok = view.tokens[name_position]
        if tok.type != tokenize.NAME or tok.string != candidate.name:
            continue
        if isinstance(stmt, ast.Assign):
            plan = _plan_assign(candidate, name_position, view)
        else:
            plan = _plan_ann_assign(candidate, name_position, view)
        if plan is not None:
            plans.append(plan)
    return plans


def _plan_ann_assign(
    candidate: ConstantCandidate, name_position: int, view: SourceTokens
) -> _StatementPlan | None:
    """Builds the `Final[T]` wrap plan for one `AnnAssign` statement."""
    stmt = candidate.stmt
    if not isinstance(stmt, ast.AnnAssign) or not stmt.simple:
        return None
    if isinstance(stmt.annotation, ast.Tuple | ast.Starred):
        return None
    colon_position = next_significant(view.tokens, name_position + 1)
    if (
        colon_position is None
        or view.tokens[colon_position].type != tokenize.OP
        or view.tokens[colon_position].string != ":"
    ):
        return None
    ann_tokens = tokens_until_equals(view.tokens, colon_position + 1)
    if not ann_tokens:
        return None
    first, last = ann_tokens[0], ann_tokens[-1]
    first_start = token_offset(first.start, view.line_starts)
    first_end = token_offset(first.end, view.line_starts)
    last_start = token_offset(last.start, view.line_starts)
    last_end = token_offset(last.end, view.line_starts)
    if is_wrapping_parens(ann_tokens):
        return _StatementPlan(
            lineno=stmt.lineno,
            edits=(
                (first_start, first_end, "{ref}["),
                (last_start, last_end, "]"),
            ),
        )
    return _StatementPlan(
        lineno=stmt.lineno,
        edits=(
            (first_start, first_start, "{ref}["),
            (last_end, last_end, "]"),
        ),
    )


def _plan_assign(
    candidate: ConstantCandidate, name_position: int, view: SourceTokens
) -> _StatementPlan | None:
    """Builds the `: Final` insertion plan for one `Assign` statement."""
    equals_position = next_significant(view.tokens, name_position + 1)
    if (
        equals_position is None
        or view.tokens[equals_position].type != tokenize.OP
        or view.tokens[equals_position].string != "="
    ):
        return None
    end_offset = token_offset(view.tokens[name_position].end, view.line_starts)
    return _StatementPlan(
        lineno=candidate.stmt.lineno,
        edits=((end_offset, end_offset, ": {ref}"),),
    )
