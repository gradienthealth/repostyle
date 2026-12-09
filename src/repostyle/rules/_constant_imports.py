"""Runtime `Final` import reuse, simple merging, and insertion for RS081."""

from __future__ import annotations

import ast
import re
from collections.abc import Sequence
from dataclasses import dataclass

from repostyle.rules._constant_tokens import physical_lines
from repostyle.rules._final_bindings import TypingBindings

_TYPING_MODULES = frozenset({"typing", "typing_extensions"})
_CODING_COMMENT = re.compile(r"^[ \t]*#.*?coding[:=][ \t]*[-\w.]+")


@dataclass(frozen=True)
class ImportPlan:
    """Resolved `Final` spelling and optional import edit for autofix."""

    final_ref: str
    """Identifier or dotted name to write in annotations (e.g. `Final`)."""
    edit: TextEdit | None
    """Optional import merge or insertion edit."""


@dataclass(frozen=True)
class TextEdit:
    """One character-span replacement in a source string."""

    start: int
    """Inclusive start character offset."""
    end: int
    """Exclusive end character offset."""
    replacement: str
    """Replacement text."""


def plan_final_import(
    tree: ast.Module,
    source: str,
    line_starts: Sequence[int],
    bindings: TypingBindings,
    earliest_line: int,
) -> ImportPlan | None:
    """Returns a runtime-safe `Final` spelling and import edit, or `None`."""
    reused = _reusable_runtime_final(tree, bindings, earliest_line)
    if reused is not None:
        return ImportPlan(final_ref=reused, edit=None)
    if "Final" in bindings.non_typing_bound or (
        "Final" in bindings.bound_names and "Final" not in bindings.final_names
    ):
        return None
    edit = _merge_into_typing_import(
        tree, source, line_starts, earliest_line
    ) or _insert_typing_import(tree, source, line_starts, earliest_line)
    return None if edit is None else ImportPlan(final_ref="Final", edit=edit)


def _insert_typing_import(
    tree: ast.Module,
    source: str,
    line_starts: Sequence[int],
    earliest_line: int,
) -> TextEdit | None:
    """Inserts `from typing import Final` after docstring and `__future__`."""
    header_end_line = _header_end_line(tree)
    if header_end_line >= earliest_line:
        return None
    newline = "\r\n" if "\r\n" in source else "\n"
    lines = physical_lines(source)
    if header_end_line == 0:
        header_end_line = _shebang_or_coding_end(lines)
    if header_end_line == 0:
        return TextEdit(
            start=0, end=0, replacement=f"from typing import Final{newline}{newline}"
        )
    offset = line_starts[header_end_line]
    next_is_blank = header_end_line < len(lines) and not lines[header_end_line].strip()
    prefix = (
        ""
        if all(line.lstrip().startswith("#") for line in lines[:header_end_line])
        else newline
    )
    suffix = newline if next_is_blank else f"{newline}{newline}"
    return TextEdit(
        start=offset,
        end=offset,
        replacement=f"{prefix}from typing import Final{suffix}",
    )


def _header_end_line(tree: ast.Module) -> int:
    """Returns the 1-based end line of module docstring and `__future__`."""
    body = tree.body
    position = 0
    end_line = 0
    if (
        body
        and isinstance(body[0], ast.Expr)
        and isinstance(body[0].value, ast.Constant)
        and isinstance(body[0].value.value, str)
    ):
        end_line = body[0].end_lineno or body[0].lineno
        position = 1
    while position < len(body):
        stmt = body[position]
        if (
            isinstance(stmt, ast.ImportFrom)
            and stmt.level == 0
            and stmt.module == "__future__"
        ):
            end_line = stmt.end_lineno or stmt.lineno
            position += 1
        else:
            break
    return end_line


def _merge_into_typing_import(
    tree: ast.Module,
    source: str,
    line_starts: Sequence[int],
    earliest_line: int,
) -> TextEdit | None:
    """Merges `Final` into an unambiguous runtime `from typing import ...`."""
    for stmt in tree.body:
        if (stmt.end_lineno or stmt.lineno) >= earliest_line:
            break
        if (
            not isinstance(stmt, ast.ImportFrom)
            or stmt.col_offset != 0
            or stmt.level != 0
            or stmt.module != "typing"
            or any(alias.name == "*" for alias in stmt.names)
            or not any(alias.asname is None for alias in stmt.names)
        ):
            continue
        edit = _rewrite_typing_import(stmt, source, line_starts)
        if edit is not None:
            return edit
    return None


def _rewrite_typing_import(
    stmt: ast.ImportFrom, source: str, line_starts: Sequence[int]
) -> TextEdit | None:
    """Rewrites an unambiguous single-line or one-per-line `from typing`."""
    start = line_starts[stmt.lineno - 1]
    end_line = stmt.end_lineno or stmt.lineno
    end = line_starts[end_line]
    raw = source[start:end]
    newline = "\r\n" if "\r\n" in source else "\n"
    if stmt.lineno == end_line:
        return _rewrite_single_line_import(stmt, raw, start, end, newline)
    return _rewrite_multiline_import(stmt, raw, start, end, newline)


def _rewrite_multiline_import(
    stmt: ast.ImportFrom, raw: str, start: int, end: int, newline: str
) -> TextEdit | None:
    """Merges `Final` into a one-name-per-line parenthesized typing import."""
    lines = physical_lines(raw)
    if len(lines) < 3 or "\\" in raw:
        return None
    first_code, _ = _split_trailing_comment(lines[0].rstrip("\r\n"))
    close_code, _ = _split_trailing_comment(lines[-1].rstrip("\r\n"))
    if not first_code.rstrip().endswith("(") or close_code.strip() != ")":
        return None
    item_lines = lines[1:-1]
    if len(item_lines) != len(stmt.names) or any(
        "#" in item or ";" in item for item in item_lines
    ):
        return None
    first_item = item_lines[0]
    indent = first_item[: len(first_item) - len(first_item.lstrip(" \t"))] or "    "
    entries = _merged_import_entries(stmt.names)
    rebuilt = [
        lines[0],
        *(f"{indent}{entry},{newline}" for entry in entries),
        lines[-1],
    ]
    return TextEdit(start=start, end=end, replacement="".join(rebuilt))


def _rewrite_single_line_import(
    stmt: ast.ImportFrom, raw: str, start: int, end: int, newline: str
) -> TextEdit | None:
    """Merges `Final` into a single-line `from typing import ...` statement."""
    line = raw.rstrip("\r\n")
    code, comment = _split_trailing_comment(line)
    if ";" in code or "\\" in code:
        return None
    ending = newline if raw.endswith(("\n", "\r\n", "\r")) else ""
    entries = _merged_import_entries(stmt.names)
    single = f"from typing import {', '.join(entries)}{comment}"
    return TextEdit(start=start, end=end, replacement=single + ending)


def _merged_import_entries(aliases: Sequence[ast.alias]) -> list[str]:
    """Inserts `Final` into `aliases` in ruff/isort `order-by-type` order."""
    formatted = [
        f"{alias.name} as {alias.asname}" if alias.asname else alias.name
        for alias in aliases
    ]
    target_key = _isort_name_key("Final")
    position = next(
        (
            index
            for index, alias in enumerate(aliases)
            if _isort_name_key(alias.name) > target_key
        ),
        len(formatted),
    )
    formatted.insert(position, "Final")
    return formatted


def _isort_name_key(name: str) -> tuple[int, str, str]:
    """Returns ruff/isort `order-by-type` key for an imported name."""
    group = 0 if name.isupper() else (1 if name[:1].isupper() else 2)
    return (group, name.lower(), name)


def _reusable_runtime_final(
    tree: ast.Module, bindings: TypingBindings, earliest_line: int
) -> str | None:
    """Finds an unshadowed runtime `Final` or `typing` import before fixes."""
    candidates: list[tuple[int, str]] = []
    for stmt in tree.body:
        if (stmt.end_lineno or stmt.lineno) >= earliest_line:
            break
        if isinstance(stmt, ast.ImportFrom):
            candidates.extend(_direct_final_from_import(stmt, bindings))
        elif isinstance(stmt, ast.Try):
            candidates.extend(_direct_final_from_try(stmt, bindings))
        elif isinstance(stmt, ast.Import):
            candidates.extend(_qualified_typing_from_import(stmt, bindings))
    return min(candidates, key=lambda item: item[0])[1] if candidates else None


def _direct_final_from_try(
    stmt: ast.Try, bindings: TypingBindings
) -> list[tuple[int, str]]:
    """Recognizes `try: from typing import Final except ...` fallbacks."""
    if not stmt.handlers or stmt.orelse:
        return []
    common = _try_branch_finals(stmt.body, bindings)
    for handler in stmt.handlers:
        common &= _try_branch_finals(handler.body, bindings)
    return [(1 if name == "Final" else 3, name) for name in sorted(common)]


def _try_branch_finals(body: Sequence[ast.stmt], bindings: TypingBindings) -> set[str]:
    """Collects verified `Final` names imported directly inside a `try` arm."""
    return {
        bound
        for node in body
        if isinstance(node, ast.ImportFrom)
        for _, bound in _direct_final_from_import(node, bindings)
    }


def _direct_final_from_import(
    stmt: ast.ImportFrom, bindings: TypingBindings
) -> list[tuple[int, str]]:
    """Extracts runtime `Final` bindings from one `from typing* import`."""
    if stmt.level != 0 or stmt.module not in _TYPING_MODULES:
        return []
    return [
        (
            (0 if stmt.module == "typing" else 2) + (0 if alias.asname is None else 1),
            alias.asname or "Final",
        )
        for alias in stmt.names
        if alias.name == "Final" and (alias.asname or "Final") in bindings.final_names
    ]


def _qualified_typing_from_import(
    stmt: ast.Import, bindings: TypingBindings
) -> list[tuple[int, str]]:
    """Extracts `(priority, dotted_final)` pairs from one `import`."""
    return [
        (
            (4 if alias.name == "typing" else 6) + (0 if alias.asname is None else 1),
            f"{alias.asname or alias.name}.Final",
        )
        for alias in stmt.names
        if alias.name in _TYPING_MODULES
        and (alias.asname or alias.name) in bindings.typing_modules
    ]


def _shebang_or_coding_end(lines: Sequence[str]) -> int:
    """Returns the 1-based end line of leading `#!` / coding lines, or 0."""
    end = 1 if lines and lines[0].startswith("#!") else 0
    if end < len(lines) and end < 2 and _CODING_COMMENT.match(lines[end]):
        end += 1
    return end


def _split_trailing_comment(line: str) -> tuple[str, str]:
    """Splits `line` into `(code, whitespace_and_comment)`."""
    if "#" not in line:
        return line, ""
    code, comment = line.split("#", 1)
    stripped = code.rstrip()
    return stripped, f"{code[len(stripped) :]}#{comment}"
