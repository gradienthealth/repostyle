"""Rewrites public module-level constants for RS081 (`final-constant`)."""

from __future__ import annotations

import ast
import io
import re
import tokenize
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from repostyle._shared import _parse_python
from repostyle.rules._constant_import_merge import TextEdit
from repostyle.rules._constant_imports import plan_final_import
from repostyle.rules._final_bindings import collect_typing_bindings
from repostyle.rules._final_candidates import (
    ConstantCandidate,
    find_constant_candidates,
)

_TYPE_COMMENT_PATTERN = re.compile(r"^#\s*type:[ \t]*(?!ignore\b)\S")
_OPEN_BRACKETS = frozenset({"(", "[", "{"})
_CLOSE_BRACKETS = frozenset({")", "]", "}"})
_SKIP_TOKEN_TYPES = frozenset(
    {
        tokenize.NL,
        tokenize.NEWLINE,
        tokenize.COMMENT,
        tokenize.INDENT,
        tokenize.DEDENT,
        tokenize.ENCODING,
    }
)


@dataclass(frozen=True)
class _SourceTokens:
    """Tokenized source view shared across per-statement rewrite planners."""

    lines: tuple[str, ...]
    line_starts: tuple[int, ...]
    tokens: tuple[tokenize.TokenInfo, ...]
    token_index: Mapping[tuple[int, int], int]
    type_comment_lines: frozenset[int]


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
    candidates = [
        candidate
        for candidate in find_constant_candidates(tree)
        if candidate.stmt.lineno not in skip_lines
    ]
    if not candidates:
        return source
    view = _build_source_tokens(source)
    if view is None:
        return source
    plans = _plan_statements(candidates, view)
    if not plans:
        return source
    bindings = collect_typing_bindings(tree)
    earliest_line = min(plan.lineno for plan in plans)
    import_plan = plan_final_import(
        tree, source, view.line_starts, bindings, earliest_line
    )
    if import_plan is None:
        return source
    edits: list[TextEdit] = []
    if import_plan.edit is not None:
        edits.append(import_plan.edit)
    for plan in plans:
        edits.extend(plan.render(import_plan.final_ref))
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


def _build_source_tokens(source: str) -> _SourceTokens | None:
    """Tokenizes `source` and indexes line starts and type-comment lines."""
    try:
        tokens = tuple(tokenize.generate_tokens(io.StringIO(source).readline))
    except (tokenize.TokenError, IndentationError):
        return None
    lines = tuple(source.splitlines(keepends=True))
    starts = [0]
    for line in lines:
        starts.append(starts[-1] + len(line))
    token_index = {
        token.start: index
        for index, token in enumerate(tokens)
        if token.type not in _SKIP_TOKEN_TYPES
    }
    return _SourceTokens(
        lines=lines,
        line_starts=tuple(starts),
        tokens=tokens,
        token_index=token_index,
        type_comment_lines=_type_comment_lines(source, tokens),
    )


def _plan_statements(
    candidates: Sequence[ConstantCandidate], view: _SourceTokens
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
        col = _char_col(view.lines[stmt.lineno - 1], stmt.col_offset)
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


def _char_col(line: str, byte_offset: int) -> int:
    """Converts a UTF-8 AST byte offset on `line` to a character index."""
    return len(line.encode("utf-8")[:byte_offset].decode("utf-8"))


def _plan_ann_assign(
    candidate: ConstantCandidate, name_position: int, view: _SourceTokens
) -> _StatementPlan | None:
    """Builds the `Final[T]` wrap plan for one `AnnAssign` statement."""
    stmt = candidate.stmt
    if not isinstance(stmt, ast.AnnAssign) or not stmt.simple:
        return None
    if isinstance(stmt.annotation, ast.Tuple | ast.Starred):
        return None
    colon_position = _next_significant(view.tokens, name_position + 1)
    if (
        colon_position is None
        or view.tokens[colon_position].type != tokenize.OP
        or view.tokens[colon_position].string != ":"
    ):
        return None
    ann_tokens = _tokens_until_equals(view.tokens, colon_position + 1)
    if not ann_tokens:
        return None
    first, last = ann_tokens[0], ann_tokens[-1]
    first_start = _token_offset(first.start, view.line_starts)
    first_end = _token_offset(first.end, view.line_starts)
    last_start = _token_offset(last.start, view.line_starts)
    last_end = _token_offset(last.end, view.line_starts)
    if _is_wrapping_parens(ann_tokens):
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


def _is_wrapping_parens(ann_tokens: Sequence[tokenize.TokenInfo]) -> bool:
    """Reports whether `ann_tokens` wrap one non-tuple `(...)` expression."""
    if len(ann_tokens) < 3:
        return False
    first, last = ann_tokens[0], ann_tokens[-1]
    if first.type != tokenize.OP or first.string != "(":
        return False
    if last.type != tokenize.OP or last.string != ")":
        return False
    depth = 0
    for index, token in enumerate(ann_tokens):
        depth = _updated_bracket_depth(depth, token)
        if depth == 0 and index != len(ann_tokens) - 1:
            return False
        if depth == 1 and token.type == tokenize.OP and token.string == ",":
            return False
    return depth == 0


def _plan_assign(
    candidate: ConstantCandidate, name_position: int, view: _SourceTokens
) -> _StatementPlan | None:
    """Builds the `: Final` insertion plan for one `Assign` statement."""
    equals_position = _next_significant(view.tokens, name_position + 1)
    if (
        equals_position is None
        or view.tokens[equals_position].type != tokenize.OP
        or view.tokens[equals_position].string != "="
    ):
        return None
    end_offset = _token_offset(view.tokens[name_position].end, view.line_starts)
    return _StatementPlan(
        lineno=candidate.stmt.lineno,
        edits=((end_offset, end_offset, ": {ref}"),),
    )


def _next_significant(
    tokens: Sequence[tokenize.TokenInfo], start_position: int
) -> int | None:
    """Returns the next non-trivia token index at or after `start_position`."""
    for index in range(start_position, len(tokens)):
        if tokens[index].type not in _SKIP_TOKEN_TYPES:
            return index
    return None


def _token_offset(pos: tuple[int, int], line_starts: Sequence[int]) -> int:
    """Converts a 1-based token `(lineno, col)` pair to a string offset."""
    return line_starts[pos[0] - 1] + pos[1]


def _tokens_until_equals(
    tokens: Sequence[tokenize.TokenInfo], start_position: int
) -> list[tokenize.TokenInfo] | None:
    """Collects non-trivia annotation tokens before the top-level `=`."""
    collected: list[tokenize.TokenInfo] = []
    depth = 0
    for index in range(start_position, len(tokens)):
        token = tokens[index]
        if token.type == tokenize.ENDMARKER:
            return None
        if token.type in _SKIP_TOKEN_TYPES:
            continue
        if depth == 0 and token.type == tokenize.OP and token.string == "=":
            return collected
        depth = _updated_bracket_depth(depth, token)
        collected.append(token)
    return None


def _type_comment_lines(
    source: str, tokens: Sequence[tokenize.TokenInfo]
) -> frozenset[int]:
    """Returns 1-based line numbers carrying a `# type:` type comment."""
    lines = {
        token.start[0]
        for token in tokens
        if token.type == tokenize.COMMENT
        and _TYPE_COMMENT_PATTERN.match(token.string) is not None
    }
    try:
        typed_tree = ast.parse(source, type_comments=True)
    except SyntaxError:
        return frozenset(lines)
    for stmt in typed_tree.body:
        if isinstance(stmt, ast.Assign) and stmt.type_comment is not None:
            lines.add(stmt.lineno)
    return frozenset(lines)


def _updated_bracket_depth(depth: int, token: tokenize.TokenInfo) -> int:
    """Adjusts bracket nesting `depth` for one operator token."""
    if token.type != tokenize.OP:
        return depth
    if token.string in _OPEN_BRACKETS:
        return depth + 1
    if token.string in _CLOSE_BRACKETS:
        return depth - 1
    return depth
