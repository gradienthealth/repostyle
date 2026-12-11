"""Module size warnings for source and test code."""

import ast
import io
import tokenize
from bisect import bisect_right
from collections.abc import Iterator
from itertools import pairwise
from pathlib import Path

from repostyle._ast_helpers import walk_tree
from repostyle._config_files import find_config_file, repostyle_table
from repostyle._config_values import positive_int
from repostyle._python_source import is_test_file, parse_python
from repostyle.rules._violation import (
    RS_SOURCE_MODULE_SIZE,
    RS_TEST_MODULE_SIZE,
    Violation,
)

_MAX_SOURCE_FILE_LINES_KEY = "max-source-file-lines"
_MAX_TEST_FILE_LINES_KEY = "max-test-file-lines"
type _SourcePosition = tuple[int, int]
type _SourceSpan = tuple[_SourcePosition, _SourcePosition]


def check_source_module_size(path: Path, source: str) -> Iterator[Violation]:
    """Warns when a source module exceeds its configured code-line limit.

    A large production module can hide distinct responsibilities behind one
    import boundary. The default limit is 400 physical code lines. Blank lines,
    comment-only lines, module, class, and function docstrings, and field
    docstrings do not count. Test modules use their independent RS062 limit
    instead.
    """
    if path.suffix != ".py" or is_test_file(path):
        return
    tree = parse_python(path, source)
    if tree is None:
        return
    limit = positive_int(
        repostyle_table(find_config_file(path)), _MAX_SOURCE_FILE_LINES_KEY
    )
    code_lines = _module_code_lines(tree, source)
    if len(code_lines) <= limit:
        return
    yield Violation(
        min(code_lines),
        1,
        RS_SOURCE_MODULE_SIZE,
        f"source module has {len(code_lines)} code lines (limit: {limit}); split "
        + "distinct responsibilities into cohesive modules",
    )


def check_test_module_size(path: Path, source: str) -> Iterator[Violation]:
    """Warns when a test module exceeds its configured code-line limit.

    Large test modules can reveal coupled production responsibilities or tests
    that cover unrelated behavior together. The default limit is 500 physical
    code lines. Blank lines, comment-only lines, module, class, and function
    docstrings, and field docstrings do not count.
    """
    if not is_test_file(path):
        return
    tree = parse_python(path, source)
    if tree is None:
        return
    limit = positive_int(
        repostyle_table(find_config_file(path)), _MAX_TEST_FILE_LINES_KEY
    )
    code_lines = _module_code_lines(tree, source)
    if len(code_lines) <= limit:
        return
    yield Violation(
        min(code_lines),
        1,
        RS_TEST_MODULE_SIZE,
        f"test module has {len(code_lines)} code lines (limit: {limit}); review "
        + "responsibility boundaries and split tests into cohesive modules",
    )


def _module_code_lines(tree: ast.AST, source: str) -> set[int]:
    """Returns the physical lines containing non-docstring Python tokens."""
    source_lines = source.split("\n")
    # Docstring spans belong to distinct statements, so they never overlap, and
    # the only span that can hold a token is the last one opening at or before
    # the token's start.
    docstrings = sorted(_docstring_spans(tree, source_lines))
    docstring_starts = [span[0] for span in docstrings]
    ignored = {
        tokenize.COMMENT,
        tokenize.DEDENT,
        tokenize.ENCODING,
        tokenize.ENDMARKER,
        tokenize.INDENT,
        tokenize.NEWLINE,
        tokenize.NL,
    }
    code_lines: set[int] = set()
    tokens = tokenize.generate_tokens(io.StringIO(source).readline)
    for token in tokens:
        if token.type in ignored:
            continue
        if token.type == tokenize.ERRORTOKEN and token.string.isspace():
            continue
        index = bisect_right(docstring_starts, token.start) - 1
        if index >= 0 and token.end <= docstrings[index][1]:
            continue
        for lineno in range(token.start[0], token.end[0] + 1):
            if lineno not in code_lines and source_lines[lineno - 1].strip():
                code_lines.add(lineno)
    return code_lines


def _docstring_spans(tree: ast.AST, source_lines: list[str]) -> Iterator[_SourceSpan]:
    """Yields the source span of each docstring the code-line count skips.

    The skipped docstrings are a module's, a class's, or a function's, and a
    field docstring: a string statement directly below an assignment in a class
    body.
    """
    for statement in _docstring_statements(tree):
        end_lineno = statement.end_lineno or statement.lineno
        end_col_offset = statement.end_col_offset or statement.col_offset
        yield (
            (
                statement.lineno,
                _character_column(
                    source_lines[statement.lineno - 1], statement.col_offset
                ),
            ),
            (
                end_lineno,
                _character_column(source_lines[end_lineno - 1], end_col_offset),
            ),
        )


def _character_column(line: str, byte_column: int) -> int:
    """Converts an AST UTF-8 byte offset to a tokenizer character offset."""
    return len(line.encode("utf-8")[:byte_column].decode("utf-8"))


def _docstring_statements(tree: ast.AST) -> Iterator[ast.stmt]:
    """Yields each owner docstring and class-body field docstring statement."""
    owners = (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
    for owner in walk_tree(tree):
        if not isinstance(owner, owners) or not owner.body:
            continue
        if _is_string_statement(owner.body[0]):
            yield owner.body[0]
        if not isinstance(owner, ast.ClassDef):
            continue
        for previous, statement in pairwise(owner.body):
            if isinstance(previous, ast.Assign | ast.AnnAssign) and (
                _is_string_statement(statement)
            ):
                yield statement


def _is_string_statement(statement: ast.stmt) -> bool:
    """Reports whether a statement is a bare string literal."""
    return (
        isinstance(statement, ast.Expr)
        and isinstance(statement.value, ast.Constant)
        and isinstance(statement.value.value, str)
    )
