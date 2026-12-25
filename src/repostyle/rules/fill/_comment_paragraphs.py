"""Extracts fillable paragraphs from source comments."""

import re
from collections.abc import Iterator
from pathlib import Path

from repostyle._ast_helpers import walk_tree
from repostyle._comment_prose import DIRECTIVE_COMMENT_PATTERN, holds_brace_code
from repostyle._python_source import parse_python
from repostyle._source_edits import EMPTY_LINES, join_source_lines
from repostyle.languages import (
    COMMENT_SUFFIXES,
    comment_text,
    extract_comments,
    extract_folded_runs,
    language_for,
)
from repostyle.rules._violation import (
    RS_DOUBLE_SPACE_AFTER_PERIOD,
    Violation,
)
from repostyle.rules.fill._display_width import (
    FillLine,
)
from repostyle.rules.fill._fill_units import (
    DOUBLE_SPACE_RE,
    docstring_fill_lines,
    folded_fill_lines,
    group_paragraphs,
    is_bare_string_literal_statement,
    is_folded_prose,
)
from repostyle.rules.fill._reflow import DOC_FILL_COLUMNS


def fix_double_space_in_comments(
    path: Path, source: str, skip_lines: frozenset[int] = EMPTY_LINES
) -> str:
    """Collapses sentence-ending double spaces in comments.

    Returns:
        The source with double spaces collapsed, unchanged when nothing
        matches.
    """
    if path.suffix not in COMMENT_SUFFIXES:
        return source
    source_lines = source.splitlines()
    changed = False
    for comment in extract_comments(path, source):
        if comment.lineno in skip_lines:
            continue
        line = source_lines[comment.lineno - 1]
        col = comment.column
        comment_part = line[col:]
        fixed_comment = DOUBLE_SPACE_RE.sub("\\1 ", comment_part)
        if fixed_comment != comment_part:
            source_lines[comment.lineno - 1] = line[:col] + fixed_comment
            changed = True
    if not changed:
        return source
    return join_source_lines(source, source_lines)


def fill_columns(path: Path) -> int:
    """Returns the column prose in `path` fills to, by its language."""
    language = language_for(path)
    return DOC_FILL_COLUMNS if language is None else language.fill_columns


def fillable_units(path: Path, source: str) -> Iterator[list[FillLine]]:
    """Yields every fillable docstring, comment, and YAML prose unit.

    Both the check and the reflow consume this, so they agree on what is in
    scope. A Python file contributes docstrings and comments; a TOML or shell
    file comments alone; a YAML file its comments and the prose inside its
    folded block scalars.
    """
    source_lines = source.splitlines()
    tree = parse_python(path, source)
    if tree is not None:
        for node in walk_tree(tree):
            if is_bare_string_literal_statement(node):
                end = node.value.end_lineno
                if end is None or end == node.value.lineno:
                    continue
                yield from group_paragraphs(
                    docstring_fill_lines(source_lines, node.value.lineno, end)
                )
    for block in _comment_blocks(path, source, source_lines):
        yield from group_paragraphs(block)
    for run in extract_folded_runs(path, source):
        lines = folded_fill_lines(source_lines, run)
        if is_folded_prose(lines):
            yield from group_paragraphs(lines)


def _comment_blocks(
    path: Path, source: str, source_lines: list[str]
) -> Iterator[list[FillLine]]:
    """Yields runs of adjacent own-line comments at the same column.

    A directive comment, or a gap in line or column, closes the open run and
    starts a new one. A run holding commented-out Java or TypeScript is not
    yielded, since a rewrap would join its statements.
    """
    for block in _comment_runs(path, source, source_lines):
        if not holds_brace_code(line.rendered.lstrip() for line in block):
            yield block


def _comment_runs(
    path: Path, source: str, source_lines: list[str]
) -> Iterator[list[FillLine]]:
    """Yields every run of adjacent own-line comments at the same column."""
    block: list[FillLine] = []
    previous: tuple[int, int] | None = None
    for comment in extract_comments(path, source):
        if comment.is_trailing:
            continue
        lineno, column = (comment.lineno, comment.column)
        if _is_comment_directive(lineno, comment.string):
            if block:
                yield block
            block = []
            previous = None
            continue
        if previous != (lineno - 1, column) and block:
            yield block
            block = []
        rendered = source_lines[lineno - 1].rstrip()
        text = comment_text(comment.string)
        block.append(FillLine(lineno, rendered, len(rendered) - len(text), text))
        previous = (lineno, column)
    if block:
        yield block


def _is_comment_directive(lineno: int, comment: str) -> bool:
    """Reports whether `comment` on `lineno` is a directive or PEP 263 line."""
    if lineno <= 2 and _PEP263_CODING_PATTERN.match(comment):
        return True
    return DIRECTIVE_COMMENT_PATTERN.match(comment_text(comment)) is not None


_PEP263_CODING_PATTERN = re.compile(r"^[ \t\f]*#.*?coding[:=][ \t]*[-_.a-zA-Z0-9]+")


def comment_double_space_faults(path: Path, source: str) -> Iterator[Violation]:
    """Yields double-space violations from comment lines."""
    for comment in extract_comments(path, source):
        for match in DOUBLE_SPACE_RE.finditer(comment.string):
            yield Violation(
                comment.lineno,
                comment.column + match.start() + 1,
                RS_DOUBLE_SPACE_AFTER_PERIOD,
                "double space after sentence-ending punctuation; use a single space",
            )
