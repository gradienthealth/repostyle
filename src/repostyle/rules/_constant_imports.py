"""Runtime `Final` import reuse and insertion for RS081 autofix."""

from __future__ import annotations

import ast
import re
import sys
from collections.abc import Sequence
from dataclasses import dataclass

from repostyle.rules._constant_import_merge import (
    TextEdit,
    isort_name_key,
    merge_into_typing_import,
)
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


def plan_final_import(
    tree: ast.Module,
    source: str,
    line_starts: Sequence[int],
    bindings: TypingBindings,
    earliest_line: int,
) -> ImportPlan | None:
    """Returns a runtime-safe `Final` spelling and import edit, or `None`."""
    direct = _reusable_direct_final(tree, bindings, earliest_line)
    if direct is not None:
        return ImportPlan(final_ref=direct, edit=None)
    qualified = _reusable_qualified_typing(tree, bindings, earliest_line)
    if qualified is not None:
        return ImportPlan(final_ref=qualified, edit=None)
    if "Final" in bindings.non_typing_bound or (
        "Final" in bindings.bound_names and "Final" not in bindings.final_names
    ):
        return None
    merge = merge_into_typing_import(tree, source, line_starts, earliest_line)
    if merge is not None:
        return ImportPlan(final_ref="Final", edit=merge)
    insert = _insert_typing_import(tree, source, line_starts, earliest_line)
    return ImportPlan(final_ref="Final", edit=insert)


def _insert_typing_import(
    tree: ast.Module,
    source: str,
    line_starts: Sequence[int],
    earliest_line: int,
) -> TextEdit:
    """Inserts `from typing import Final` after docstring and `__future__`."""
    newline = "\r\n" if "\r\n" in source else "\n"
    header_end_line, stdlib_imports = _header_import_layout(tree, earliest_line)
    if stdlib_imports:
        return _insert_in_stdlib_block(stdlib_imports, line_starts, newline)
    return _insert_standalone_import(source, line_starts, header_end_line, newline)


def _header_import_layout(
    tree: ast.Module, earliest_line: int
) -> tuple[int, list[ast.Import | ast.ImportFrom]]:
    """Returns docstring/`__future__` end line and leading stdlib imports."""
    body = tree.body
    position = 0
    header_end_line = 0
    if (
        body
        and isinstance(body[0], ast.Expr)
        and isinstance(body[0].value, ast.Constant)
        and isinstance(body[0].value.value, str)
    ):
        header_end_line = body[0].end_lineno or body[0].lineno
        position = 1
    while position < len(body):
        stmt = body[position]
        if (
            isinstance(stmt, ast.ImportFrom)
            and stmt.level == 0
            and stmt.module == "__future__"
        ):
            header_end_line = stmt.end_lineno or stmt.lineno
            position += 1
        else:
            break
    stdlib_imports: list[ast.Import | ast.ImportFrom] = []
    while position < len(body):
        stmt = body[position]
        end_line = stmt.end_lineno or stmt.lineno
        if end_line >= earliest_line or not isinstance(
            stmt, ast.Import | ast.ImportFrom
        ):
            break
        if _is_stdlib_import(stmt):
            stdlib_imports.append(stmt)
        position += 1
    return header_end_line, stdlib_imports


def _insert_in_stdlib_block(
    stdlib_imports: Sequence[ast.Import | ast.ImportFrom],
    line_starts: Sequence[int],
    newline: str,
) -> TextEdit:
    """Places `from typing import Final` in isort order in stdlib imports."""
    insert_position = 0
    for index, stmt in enumerate(stdlib_imports):
        if _stdlib_import_sorts_before_final(stmt):
            insert_position = index + 1
        else:
            break
    line_text = f"from typing import Final{newline}"
    if insert_position > 0:
        prev = stdlib_imports[insert_position - 1]
        offset = line_starts[prev.end_lineno or prev.lineno]
        return TextEdit(start=offset, end=offset, replacement=line_text)
    first = stdlib_imports[0]
    offset = line_starts[first.lineno - 1]
    return TextEdit(start=offset, end=offset, replacement=line_text)


def _insert_standalone_import(
    source: str,
    line_starts: Sequence[int],
    header_end_line: int,
    newline: str,
) -> TextEdit:
    """Inserts `from typing import Final` outside any stdlib import block."""
    lines = source.splitlines(keepends=True)
    if header_end_line == 0:
        header_end_line = _shebang_or_coding_end(lines)
    if header_end_line == 0:
        return TextEdit(
            start=0, end=0, replacement=f"from typing import Final{newline}{newline}"
        )
    offset = line_starts[header_end_line]
    next_is_blank = header_end_line < len(lines) and not lines[header_end_line].strip()
    prefix = "" if _is_preamble_comment_only(lines, header_end_line) else newline
    suffix = newline if next_is_blank else f"{newline}{newline}"
    return TextEdit(
        start=offset,
        end=offset,
        replacement=f"{prefix}from typing import Final{suffix}",
    )


def _is_preamble_comment_only(lines: Sequence[str], end_line: int) -> bool:
    """Reports whether lines `1..end_line` are only `#!` / coding comments."""
    return all(line.lstrip().startswith("#") for line in lines[:end_line])


def _is_stdlib_import(stmt: ast.Import | ast.ImportFrom) -> bool:
    """Reports whether a top-level import targets the standard library."""
    if isinstance(stmt, ast.Import):
        return all(
            alias.name.split(".")[0] in sys.stdlib_module_names for alias in stmt.names
        )
    if stmt.level != 0 or not stmt.module or stmt.module == "__future__":
        return False
    return stmt.module.split(".")[0] in sys.stdlib_module_names


def _reusable_direct_final(
    tree: ast.Module, bindings: TypingBindings, earliest_line: int
) -> str | None:
    """Finds an unshadowed runtime `Final` import above `earliest_line`."""
    candidates: list[tuple[int, str]] = []
    for stmt in tree.body:
        if (stmt.end_lineno or stmt.lineno) >= earliest_line:
            break
        candidates.extend(_direct_final_from_stmt(stmt, bindings))
    if not candidates:
        return None
    candidates.sort(key=lambda item: item[0])
    return candidates[0][1]


def _direct_final_from_stmt(
    stmt: ast.stmt, bindings: TypingBindings
) -> list[tuple[int, str]]:
    """Extracts `(priority, bound_name)` pairs for a runtime `Final` import."""
    if isinstance(stmt, ast.ImportFrom):
        return _direct_final_from_import(stmt, bindings)
    if isinstance(stmt, ast.Try):
        return _direct_final_from_try(stmt, bindings)
    return []


def _direct_final_from_try(
    stmt: ast.Try, bindings: TypingBindings
) -> list[tuple[int, str]]:
    """Recognizes `try: from typing import Final except ...` fallbacks."""
    if not stmt.handlers or stmt.orelse:
        return []
    try_names = {
        bound
        for node in stmt.body
        if isinstance(node, ast.ImportFrom)
        for _, bound in _direct_final_from_import(node, bindings)
    }
    if not try_names:
        return []
    common = set(try_names)
    for handler in stmt.handlers:
        handler_names = {
            bound
            for node in handler.body
            if isinstance(node, ast.ImportFrom)
            for _, bound in _direct_final_from_import(node, bindings)
        }
        common &= handler_names
    return [(1 if name == "Final" else 3, name) for name in sorted(common)]


def _direct_final_from_import(
    stmt: ast.ImportFrom, bindings: TypingBindings
) -> list[tuple[int, str]]:
    """Extracts runtime `Final` bindings from one `from typing* import`."""
    if stmt.level != 0 or stmt.module not in _TYPING_MODULES:
        return []
    found: list[tuple[int, str]] = []
    for alias in stmt.names:
        if alias.name != "Final":
            continue
        bound = alias.asname or "Final"
        if bound not in bindings.final_names:
            continue
        priority = (0 if stmt.module == "typing" else 2) + (
            0 if alias.asname is None else 1
        )
        found.append((priority, bound))
    return found


def _reusable_qualified_typing(
    tree: ast.Module, bindings: TypingBindings, earliest_line: int
) -> str | None:
    """Finds an unshadowed runtime `import typing*` above `earliest_line`."""
    candidates: list[tuple[int, str]] = []
    for stmt in tree.body:
        if (stmt.end_lineno or stmt.lineno) >= earliest_line:
            break
        if isinstance(stmt, ast.Import):
            candidates.extend(_qualified_typing_from_import(stmt, bindings))
    if not candidates:
        return None
    candidates.sort(key=lambda item: item[0])
    return candidates[0][1]


def _qualified_typing_from_import(
    stmt: ast.Import, bindings: TypingBindings
) -> list[tuple[int, str]]:
    """Extracts `(priority, dotted_final)` pairs from one `import`."""
    found: list[tuple[int, str]] = []
    for alias in stmt.names:
        if alias.name not in _TYPING_MODULES:
            continue
        bound = alias.asname or alias.name
        if bound not in bindings.typing_modules:
            continue
        priority = (0 if alias.name == "typing" else 2) + (
            0 if alias.asname is None else 1
        )
        found.append((priority, f"{bound}.Final"))
    return found


def _shebang_or_coding_end(lines: Sequence[str]) -> int:
    """Returns the 1-based end line of leading `#!` / coding lines, or 0."""
    end = 0
    if lines and lines[0].startswith("#!"):
        end = 1
    if end < len(lines) and end < 2 and _CODING_COMMENT.match(lines[end]):
        end += 1
    return end


def _stdlib_import_sorts_before_final(stmt: ast.Import | ast.ImportFrom) -> bool:
    """Reports whether `stmt` precedes `from typing import Final` in isort."""
    if isinstance(stmt, ast.Import):
        return True
    module = (stmt.module or "").lower()
    if module != "typing":
        return module < "typing"
    if not stmt.names:
        return True
    return isort_name_key(stmt.names[0].name) < isort_name_key("Final")
