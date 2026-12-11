"""Public module-level constant rule: annotate constants with `Final`.

RS081 flags a direct module-level assignment to one plain `UPPER_CASE` name
with an initializer when it lacks a `Final` annotation. Marking public
constants `Final` lets type checkers reject accidental reassignment and
documents that callers may rely on the binding never changing.
"""

import ast
from collections.abc import Iterator
from pathlib import Path

from repostyle._python_source import parse_python
from repostyle._source_edits import EMPTY_LINES
from repostyle.rules._violation import RS_FINAL_CONSTANT, Violation
from repostyle.rules.idioms._constant_fixes import apply_final_constant_fix
from repostyle.rules.idioms._final_candidates import find_constant_candidates


def check_final_constant(path: Path, source: str) -> Iterator[Violation]:
    """Flags public module-level constants missing a `Final` annotation.

    Reports a direct child statement of a Python module that assigns to one
    plain name matching `^[A-Z][A-Z0-9_]*$`, carries an initializer, and is not
    annotated `Final`. Recognizes `Final` imported from `typing` or
    `typing_extensions`, whether direct, aliased, qualified, or quoted.

    Leaves out class bodies, statements nested inside control flow (`if`,
    `try`, loops, `with`, or `match`), chained or unpacking assignments,
    annotation-only declarations, names bound more than once in module scope
    (including `+=`, `del`, imports, loop/context/match targets, walrus
    expressions, and `global` writes inside nested functions or classes, while
    ignoring unrelated locals), PEP 695 `type` statements, `TypeAlias`
    annotations, implicit type aliases whose value looks like a type
    expression, and typing factory calls (`TypeVar`, `ParamSpec`,
    `TypeVarTuple`, `NewType`, `TypeAliasType`, functional `TypedDict`, and
    `NamedTuple`).
    """
    tree = parse_python(path, source)
    if not isinstance(tree, ast.Module):
        return
    for candidate in find_constant_candidates(tree):
        yield Violation(
            candidate.stmt.lineno,
            candidate.stmt.col_offset + 1,
            RS_FINAL_CONSTANT,
            f"public constant '{candidate.name}' is missing a `Final` annotation",
        )


def fix_final_constant(
    path: Path, source: str, skip_lines: frozenset[int] = EMPTY_LINES
) -> str:
    """Annotates eligible public module-level constants with `Final`.

    Rewrites `NAME = v` to `NAME: Final = v` and `NAME: T = v` to
    `NAME: Final[T] = v`, reusing an unshadowed runtime `Final` or qualified
    `typing` import when one precedes the constants and otherwise inserting or
    merging `from typing import Final` at runtime. Statements whose type
    comment or explicit type cannot be preserved, and lines in `skip_lines`,
    are left untouched.
    """
    return apply_final_constant_fix(path, source, skip_lines)
