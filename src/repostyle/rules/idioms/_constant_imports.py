"""Runtime `Final` import reuse, simple merging, and insertion for RS081."""

from __future__ import annotations

import ast
import re
from collections.abc import Sequence
from dataclasses import dataclass

from repostyle.rules.idioms._constant_tokens import physical_lines
from repostyle.rules.idioms._final_bindings import TypingBindings

_TYPING_MODULES = frozenset({"typing", "typing_extensions"})
_PEP263_CODING = re.compile(r"^[ \t\f]*#.*?coding[:=][ \t]*([-_.a-zA-Z0-9]+)")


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
    direct = _unconditional_final_imports(tree, bindings)
    if direct:
        before = [item for item in direct if item[0] < earliest_line]
        if not before:
            return None
        return ImportPlan(final_ref=min(before, key=lambda x: x[1])[2], edit=None)
    qualified = _reusable_qualified_typing(tree, bindings, earliest_line)
    if qualified is not None:
        return ImportPlan(final_ref=qualified, edit=None)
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
    """Inserts `from typing import Final` after preamble, docstring, future."""
    lines = physical_lines(source)
    insert_after = max(_header_end_line(tree), _preamble_end_line(lines))
    if insert_after >= earliest_line:
        return None
    newline = "\r\n" if "\r\n" in source else "\n"
    if insert_after == 0:
        return TextEdit(0, 0, f"from typing import Final{newline}{newline}")
    offset = line_starts[insert_after]
    next_blank = insert_after < len(lines) and not lines[insert_after].strip()
    comments_only = all(line.lstrip().startswith("#") for line in lines[:insert_after])
    prefix = "" if comments_only else newline
    suffix = newline if next_blank else f"{newline}{newline}"
    return TextEdit(offset, offset, f"{prefix}from typing import Final{suffix}")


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
        start = line_starts[stmt.lineno - 1]
        end_line = stmt.end_lineno or stmt.lineno
        end = line_starts[end_line]
        raw = source[start:end]
        newline = "\r\n" if "\r\n" in source else "\n"
        edit = (
            _rewrite_single_line_import(stmt, raw, start, end, newline)
            if stmt.lineno == end_line
            else _rewrite_multiline_import(stmt, raw, start, end, newline)
        )
        if edit is not None:
            return edit
    return None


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
    rebuilt = [lines[0], *(f"{indent}{e},{newline}" for e in entries), lines[-1]]
    return TextEdit(start, end, "".join(rebuilt))


def _rewrite_single_line_import(
    stmt: ast.ImportFrom, raw: str, start: int, end: int, newline: str
) -> TextEdit | None:
    """Merges `Final` into a single-line `from typing import ...` statement."""
    code, comment = _split_trailing_comment(raw.rstrip("\r\n"))
    if ";" in code or "\\" in code:
        return None
    ending = newline if raw.endswith(("\n", "\r\n", "\r")) else ""
    entries = _merged_import_entries(stmt.names)
    return TextEdit(
        start, end, f"from typing import {', '.join(entries)}{comment}{ending}"
    )


def _merged_import_entries(aliases: Sequence[ast.alias]) -> list[str]:
    """Inserts `Final` into `aliases` in ruff/isort `order-by-type` order."""
    formatted = [
        f"{alias.name} as {alias.asname}" if alias.asname else alias.name
        for alias in aliases
    ]
    target_key = _isort_key("Final")
    position = next(
        (i for i, alias in enumerate(aliases) if _isort_key(alias.name) > target_key),
        len(formatted),
    )
    formatted.insert(position, "Final")
    return formatted


def _isort_key(name: str) -> tuple[int, str, str]:
    """Returns ruff/isort `order-by-type` key for an imported name."""
    group = 0 if name.isupper() else (1 if name[:1].isupper() else 2)
    return (group, name.lower(), name)


def _preamble_end_line(lines: Sequence[str]) -> int:
    """Returns the 1-based end line of any shebang or PEP 263 coding line."""
    end = 1 if lines and lines[0].startswith("#!") else 0
    for index, line in enumerate(lines[:2], start=1):
        if _PEP263_CODING.match(line):
            end = max(end, index)
    return end


def _reusable_qualified_typing(
    tree: ast.Module, bindings: TypingBindings, earliest_line: int
) -> str | None:
    """Finds an unshadowed runtime `import typing*` before `earliest_line`."""
    candidates = [
        (
            (0 if alias.name == "typing" else 2) + (0 if alias.asname is None else 1),
            f"{alias.asname or alias.name}.Final",
        )
        for stmt in tree.body
        if (stmt.end_lineno or stmt.lineno) < earliest_line
        and isinstance(stmt, ast.Import)
        for alias in stmt.names
        if alias.name in _TYPING_MODULES
        and (alias.asname or alias.name) in bindings.typing_modules
    ]
    return min(candidates, key=lambda item: item[0])[1] if candidates else None


def _split_trailing_comment(line: str) -> tuple[str, str]:
    """Splits `line` into `(code, whitespace_and_comment)`."""
    if "#" not in line:
        return line, ""
    code, comment = line.split("#", 1)
    stripped = code.rstrip()
    return stripped, f"{code[len(stripped) :]}#{comment}"


def _unconditional_final_imports(
    tree: ast.Module, bindings: TypingBindings
) -> list[tuple[int, int, str]]:
    """Lists `(end_line, priority, name)` for unconditional `Final` imports."""
    found: list[tuple[int, int, str]] = []
    for stmt in tree.body:
        end_line = stmt.end_lineno or stmt.lineno
        if isinstance(stmt, ast.ImportFrom):
            found.extend(
                (end_line, priority, name)
                for priority, name in _direct_final_from_import(stmt, bindings)
            )
        elif isinstance(stmt, ast.Try) and stmt.handlers and not stmt.orelse:
            arms = [stmt.body, *(handler.body for handler in stmt.handlers)]
            arm_sets = [
                {
                    name
                    for node in arm
                    if isinstance(node, ast.ImportFrom)
                    for _, name in _direct_final_from_import(node, bindings)
                }
                for arm in arms
            ]
            common = arm_sets[0].intersection(*arm_sets[1:])
            found.extend(
                (end_line, 1 if name == "Final" else 3, name) for name in sorted(common)
            )
    return found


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
