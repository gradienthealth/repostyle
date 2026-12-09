"""Merging `Final` into an existing `from typing import ...` statement."""

from __future__ import annotations

import ast
from collections.abc import Sequence
from dataclasses import dataclass

_LINE_LENGTH_LIMIT = 88


@dataclass(frozen=True)
class TextEdit:
    """One character-span replacement in a source string."""

    start: int
    """Inclusive start character offset."""
    end: int
    """Exclusive end character offset."""
    replacement: str
    """Replacement text."""


def merge_into_typing_import(
    tree: ast.Module,
    source: str,
    line_starts: Sequence[int],
    earliest_line: int,
) -> TextEdit | None:
    """Merges `Final` into a compatible top-level `from typing import ...`."""
    for stmt in tree.body:
        end_line = stmt.end_lineno or stmt.lineno
        if end_line >= earliest_line:
            break
        if not _is_mergeable_typing_import(stmt):
            continue
        assert isinstance(stmt, ast.ImportFrom)
        edit = _rewrite_typing_import(stmt, source, line_starts)
        if edit is not None:
            return edit
    return None


def _is_mergeable_typing_import(stmt: ast.stmt) -> bool:
    """Reports whether `stmt` is a `from typing import` safe to merge into."""
    if not isinstance(stmt, ast.ImportFrom):
        return False
    if stmt.level != 0 or stmt.module != "typing":
        return False
    if any(alias.name == "*" for alias in stmt.names):
        return False
    return any(alias.asname is None for alias in stmt.names)


def _rewrite_typing_import(
    stmt: ast.ImportFrom, source: str, line_starts: Sequence[int]
) -> TextEdit | None:
    """Rewrites one `from typing import ...` to include `Final` in order."""
    start = line_starts[stmt.lineno - 1]
    end_line = stmt.end_lineno or stmt.lineno
    end = line_starts[end_line]
    raw = source[start:end]
    newline = "\r\n" if "\r\n" in source else "\n"
    if stmt.col_offset != 0:
        return None
    if stmt.lineno == end_line:
        return _rewrite_single_line_import(stmt, raw, start, end, newline)
    return _rewrite_multiline_import(stmt, raw, start, end, newline)


def _rewrite_multiline_import(
    stmt: ast.ImportFrom, raw: str, start: int, end: int, newline: str
) -> TextEdit | None:
    """Merges `Final` into a multi-line parenthesized `from typing import`."""
    lines = raw.splitlines(keepends=True)
    if "(" not in lines[0] or "\\" in lines[0]:
        return None
    first_code, _ = _split_trailing_comment(lines[0].rstrip("\r\n"))
    if not first_code.rstrip().endswith("("):
        return None
    item_lines = lines[1:-1]
    if not item_lines or any("#" in item or "\\" in item for item in item_lines):
        return None
    indent = _leading_whitespace(item_lines[0]) or "    "
    close_line = lines[-1]
    entries = _merged_import_entries(stmt.names)
    rebuilt = [
        lines[0],
        *(f"{indent}{entry},{newline}" for entry in entries),
        close_line,
    ]
    return TextEdit(start=start, end=end, replacement="".join(rebuilt))


def _leading_whitespace(line: str) -> str:
    """Returns leading spaces or tabs of `line`."""
    return line[: len(line) - len(line.lstrip(" \t"))]


def _rewrite_single_line_import(
    stmt: ast.ImportFrom, raw: str, start: int, end: int, newline: str
) -> TextEdit | None:
    """Merges `Final` into a single-line `from typing import ...` statement."""
    line = raw.rstrip("\r\n")
    code, comment = _split_trailing_comment(line)
    if ";" in code or "\\" in code:
        return None
    ending = newline if raw.endswith(("\n", "\r\n")) else ""
    entries = _merged_import_entries(stmt.names)
    single = f"from typing import {', '.join(entries)}{comment}"
    if len(single) <= _LINE_LENGTH_LIMIT:
        return TextEdit(start=start, end=end, replacement=single + ending)
    if comment:
        return None
    body = "".join(f"    {entry},{newline}" for entry in entries)
    wrapped = f"from typing import ({newline}{body}){ending}"
    return TextEdit(start=start, end=end, replacement=wrapped)


def _merged_import_entries(aliases: Sequence[ast.alias]) -> list[str]:
    """Inserts `Final` into `aliases` in ruff/isort `order-by-type` order."""
    formatted = [
        f"{alias.name} as {alias.asname}" if alias.asname else alias.name
        for alias in aliases
    ]
    names = [alias.name for alias in aliases]
    target_key = isort_name_key("Final")
    position = len(formatted)
    for index, name in enumerate(names):
        if isort_name_key(name) > target_key:
            position = index
            break
    formatted.insert(position, "Final")
    return formatted


def isort_name_key(name: str) -> tuple[int, str, str]:
    """Returns ruff/isort `order-by-type` sort key for an imported name.

    Returns:
        A `(group, folded, original)` tuple where `group` orders constants (0),
        classes (1), and lowercase names (2), `folded` is `name.lower()`, and
        `original` breaks case ties.
    """
    if name.isupper():
        group = 0
    elif name[:1].isupper():
        group = 1
    else:
        group = 2
    return (group, name.lower(), name)


def _split_trailing_comment(line: str) -> tuple[str, str]:
    """Splits `line` into `(code, whitespace_and_comment)`."""
    if "#" not in line:
        return line, ""
    code, comment = line.split("#", 1)
    stripped = code.rstrip()
    ws = code[len(stripped) :]
    return stripped, f"{ws}#{comment}"
