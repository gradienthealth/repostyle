"""Tokenization, offset mapping, and type-comment scanning for RS081."""

from __future__ import annotations

import ast
import io
import re
import tokenize
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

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
class SourceTokens:
    """Tokenized source view shared across per-statement rewrite planners."""

    lines: tuple[str, ...]
    line_starts: tuple[int, ...]
    tokens: tuple[tokenize.TokenInfo, ...]
    token_index: Mapping[tuple[int, int], int]
    type_comment_lines: frozenset[int]


def build_source_tokens(source: str) -> SourceTokens | None:
    """Tokenizes `source` and indexes line starts and type-comment lines."""
    try:
        tokens = tuple(
            tokenize.generate_tokens(io.StringIO(source, newline="").readline)
        )
    except (tokenize.TokenError, IndentationError):
        return None
    lines = physical_lines(source)
    starts = [0]
    for line in lines:
        starts.append(starts[-1] + len(line))
    token_index = {
        token.start: index
        for index, token in enumerate(tokens)
        if token.type not in _SKIP_TOKEN_TYPES
    }
    return SourceTokens(
        lines=lines,
        line_starts=tuple(starts),
        tokens=tokens,
        token_index=token_index,
        type_comment_lines=_type_comment_lines(source, tokens),
    )


def char_col(line: str, byte_offset: int) -> int:
    """Converts a UTF-8 AST byte offset on `line` to a character index."""
    return len(line.encode("utf-8")[:byte_offset].decode("utf-8"))


def is_wrapping_parens(ann_tokens: Sequence[tokenize.TokenInfo]) -> bool:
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


def next_significant(
    tokens: Sequence[tokenize.TokenInfo], start_position: int
) -> int | None:
    """Returns the next non-trivia token index at or after `start_position`."""
    for index in range(start_position, len(tokens)):
        if tokens[index].type not in _SKIP_TOKEN_TYPES:
            return index
    return None


def physical_lines(source: str) -> tuple[str, ...]:
    """Splits `source` on Python's physical line endings.

    Matches `ast` and `tokenize` line numbering without splitting on Unicode
    separators such as U+2028, U+2029, or form feeds inside string literals.
    """
    return tuple(io.StringIO(source, newline="").readlines())


def token_offset(pos: tuple[int, int], line_starts: Sequence[int]) -> int:
    """Converts a 1-based token `(lineno, col)` pair to a string offset."""
    return line_starts[pos[0] - 1] + pos[1]


def tokens_until_equals(
    tokens: Sequence[tokenize.TokenInfo], start_position: int
) -> tuple[tokenize.TokenInfo, ...] | None:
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
            return tuple(collected)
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
