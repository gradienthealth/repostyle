"""Helpers shared across the package.

A helper used by a single module lives in that module; one used by two or more
-- the rule modules or the top-level runner -- lives here, so its callers stay
independent of each other.
"""

from __future__ import annotations

import ast
import re
from collections.abc import Iterator, Mapping, Sequence
from fnmatch import fnmatch
from pathlib import Path
from typing import Final

from repostyle._ast_helpers import has_decorator as has_decorator
from repostyle._config_files import (
    cache_by_file as cache_by_file,
)
from repostyle._config_files import (
    config_table as config_table,
)
from repostyle._config_files import (
    find_config_file as find_config_file,
)
from repostyle._config_files import (
    find_project_config as find_project_config,
)
from repostyle._config_files import (
    is_project_root as is_project_root,
)
from repostyle._config_files import (
    read_toml_text as read_toml_text,
)
from repostyle._config_files import (
    repostyle_table as repostyle_table,
)
from repostyle._config_values import (
    is_object_list as is_object_list,
)
from repostyle._config_values import (
    is_str_list as is_str_list,
)
from repostyle._config_values import (
    is_str_mapping as is_str_mapping,
)
from repostyle._config_values import (
    is_str_sequence as is_str_sequence,
)
from repostyle._config_values import (
    positive_int as positive_int,
)
from repostyle._config_values import (
    string_list as string_list,
)
from repostyle._paths import posix as posix
from repostyle._punctuation import (
    strip_trailing_closers as strip_trailing_closers,
)
from repostyle._punctuation import (
    terminal_punctuation_fault as terminal_punctuation_fault,
)
from repostyle._scan import scan_cached
from repostyle.languages import (
    PYTHON,
    extract_comments,
)
from repostyle.languages import (
    comment_text as comment_text,
)
from repostyle.languages import (
    parse_python as _parse_python_source,
)

_TEST_CLASS_PATTERN: Final = re.compile(r"^Test([A-Z_]|$)")

EMPTY_LINES: Final[frozenset[int]] = frozenset()

DIRECTIVE_COMMENT_PATTERN: Final = re.compile(
    r"^[ \t]*(!|type:|style:|noqa\b|nosec\b|pragma\b|pylint:|mypy:|pyright:"
    + r"|ruff:|isort:|fmt:|codespell:|noinspection\b|CHECKSTYLE:|@formatter:"
    + r"|spotless:|NOPMD\b|NOSONAR\b)",
)

_CODING_DECLARATION_PATTERN = re.compile(r"coding[:=]\s*[-\w.]+")

_SENTENCE_BOUNDARY_PATTERN = re.compile(r"[.!?][)\"']*\s+[A-Z]")

_INITIALISM_PATTERN = re.compile(r"(?:[A-Za-z]\.)+|\d+\.")

_SENTENCE_ABBREVIATIONS = frozenset(
    {"etc.", "vs.", "cf.", "al.", "Dr.", "Mr.", "Mrs.", "Ms.", "St.", "Inc.", "Ltd."}
)

LIST_ITEM_PATTERN: Final = re.compile(r"^(?:[-*+]|\d+[.)]) ")

VERBATIM_LINE_PATTERN: Final = re.compile(r"^\||^[-+=][-+=|\s]*$")

SECTION_ENTRY_PATTERN: Final = re.compile(r"^\S+:(\s|$)")


def bool_config(table: Mapping[str, object], key: str) -> bool:
    """Reads a boolean flag from a repostyle config table under `key`.

    Returns:
        The configured boolean, or `False` when `key` is absent or non-boolean.
    """
    value = table.get(key)
    return value if isinstance(value, bool) else False


PositionedComment = tuple[int, int, str]


def standalone_comment_blocks(
    path: Path, source: str
) -> Iterator[Sequence[PositionedComment]]:
    """Groups own-line comments into adjacent same-column blocks.

    A directive line, a trailing comment, a blank gap, or a column shift closes
    the open block, so each yielded block is one contiguous prose comment a
    reader sees as a paragraph.
    """
    block: list[PositionedComment] = []
    previous: tuple[int, int] | None = None
    for comment in extract_comments(path, source):
        lineno, column, string = comment.lineno, comment.column, comment.string
        if comment.is_trailing or is_directive_comment(comment_text(string)):
            if block:
                yield tuple(block)
            block, previous = [], None
            continue
        if previous is not None and previous != (lineno - 1, column):
            yield tuple(block)
            block = []
        block.append((lineno, column, string))
        previous = (lineno, column)
    if block:
        yield tuple(block)


def dir_matches_config_glob(
    directory: Path, pyproject: Path | None, table: Mapping[str, object], key: str
) -> bool:
    """Reports whether a directory's whole subtree is excluded under `key`.

    Matches the directory's relative POSIX form with a trailing slash appended,
    so a file-oriented glob like `*venv/*` prunes the `venv` directory itself
    before its files are walked, not merely each file once read.

    Returns:
        `True` when a glob under `key` matches `directory`, or `False` when no
        globs are configured.
    """
    globs = string_list(table, key)
    if not globs:
        return False
    relative = relative_to_pyproject(directory, pyproject).rstrip("/") + "/"
    return any(fnmatch(relative, glob) for glob in globs)


def has_sentence_boundary(text: str) -> bool:
    """Reports whether `text` runs more than one sentence.

    A terminal mark followed by whitespace and a capital opens a second
    sentence, unless the token ending in the mark is an initialism, a decimal,
    or a known abbreviation, which carry an internal period without closing a
    sentence.
    """
    for match in _SENTENCE_BOUNDARY_PATTERN.finditer(text):
        token = text[: match.start() + 1].split()[-1]
        if token.lower() in _SENTENCE_ABBREVIATIONS:
            continue
        if _INITIALISM_PATTERN.fullmatch(token):
            continue
        return True
    return False


def is_prose_comment(text: str) -> bool:
    """Reports whether a comment's text reads as a documenting sentence.

    Prose is capitalised and at least three words. A tool directive, a shebang,
    a coding line, and a commented-out statement are all excluded, so the check
    fires only on a sentence a docstring should carry.
    """
    if is_directive_comment(text):
        return False
    if not text[:1].isupper() or len(text.split()) < 3:
        return False
    return not is_code_fragment(text)


def is_code_fragment(text: str) -> bool:
    """Reports whether a comment's text parses as commented-out Python.

    A fragment that parses to anything other than a bare name, attribute,
    comparison, or boolean expression is code: an assignment, import, call, or
    keyword statement. Those four expression shapes are the ones an English
    sentence parses into, so prose phrased around `is`, `in`, `and`, or `or`
    (`Cache is empty`) is not mistaken for code. The boundary is conservative:
    text that does not parse is prose, and a sentence parsing to another shape
    falls to code, so the rule under-fires rather than over-fires.
    """
    try:
        parsed = ast.parse(text)
    except (SyntaxError, ValueError):
        return False
    if len(parsed.body) != 1 or not isinstance(parsed.body[0], ast.Expr):
        return True
    return not isinstance(
        parsed.body[0].value, ast.Name | ast.Attribute | ast.Compare | ast.BoolOp
    )


def is_directive_comment(text: str) -> bool:
    """Reports whether a comment's text is a tool directive or coding line."""
    return bool(
        DIRECTIVE_COMMENT_PATTERN.match(text)
        or _CODING_DECLARATION_PATTERN.search(text)
    )


def is_test_file(path: Path) -> bool:
    """Reports whether a path is a Python test module."""
    return PYTHON.is_test_file(path)


def is_test_class(node: ast.ClassDef) -> bool:
    """Reports whether a class is a pytest test class, collected by name."""
    return _TEST_CLASS_PATTERN.match(node.name) is not None


def join_source_lines(source: str, lines: Sequence[str]) -> str:
    """Rejoins edited `lines`, keeping the line endings of `source`.

    The source's newline style and its final-newline presence are carried over,
    so a fixer that splits with `splitlines` and rewrites a few lines does not
    churn the file's endings.
    """
    newline = "\r\n" if "\r\n" in source else "\n"
    rejoined = newline.join(lines)
    return rejoined + newline if source.endswith("\n") else rejoined


def is_excluded(path: Path) -> bool:
    """Reports whether `path` is excluded from scanning by its config table.

    Matches `path` against the `exclude` globs of its nearest config file, a
    `repostyle.toml` or a `pyproject.toml`. An `exclude` match drops the file
    from every rule, not just the RS033 filename rule that `filename-ignore`
    governs.
    """
    config_file = find_config_file(path)
    return matches_config_glob(
        path, config_file, repostyle_table(config_file), "exclude"
    )


def matches_config_glob(
    path: Path, pyproject: Path | None, table: Mapping[str, object], key: str
) -> bool:
    """Reports whether `path` matches any glob configured under `key`.

    Matches `path`, resolved to its POSIX form relative to `pyproject`, against
    each glob configured under `key`.

    Returns:
        `True` when a glob under `key` matches `path`, or `False` when no globs
        are configured.
    """
    globs = string_list(table, key)
    if not globs:
        return False
    relative = relative_to_pyproject(path, pyproject)
    return any(fnmatch(relative, glob) for glob in globs)


def parse_python(path: Path, source: str) -> ast.Module | None:
    """Returns the parsed module of a Python `source`, `None` otherwise."""
    if path.suffix != ".py":
        return None
    return _parse_python_source(source)


def relative_to_pyproject(path: Path, pyproject: Path | None) -> str:
    """Returns `path` as a POSIX path relative to the pyproject's directory.

    Falls back to the path as written when there is no pyproject or `path` lies
    outside its directory, so the result is always a usable relative string.
    """
    if pyproject is None:
        return posix(path)
    try:
        return posix(path.resolve().relative_to(pyproject.parent))
    except ValueError:
        return posix(path)


_TEMPORAL_MARKER_PATTERN = re.compile(
    r"\b(previously|used to|formerly|originally|as discussed|we decided"
    + r"|for now|changed to|switched to)\b",
    re.IGNORECASE,
)

BACKTICK_SPAN_PATTERN: Final = re.compile(r"`[^`]*`")

URI_PATTERN: Final = re.compile(r"[a-zA-Z][a-zA-Z0-9+.-]*://\S+")

STANDARD_SENTENCE_DASH: Final = " -- "

_UNAMBIGUOUS_DASH_PATTERNS = (
    re.compile(r" ?— ?"),
    re.compile(r" – "),  # noqa: RUF001
)

_HYPHEN_DASH_PATTERNS = (
    re.compile(r"(?<=[A-Za-z]) - (?=[A-Za-z])"),
    re.compile(r"(?<=[A-Za-z])(?:--|-- )(?=[A-Za-z])"),
)


def nonstandard_dashes_in_prose(text: str) -> Iterator[tuple[int, str, str]]:
    """Yields each nonstandard sentence dash in a run of prose text.

    Reports a `(offset, found, replacement)` triple for every em dash, spaced
    en dash, letter-flanked spaced hyphen, or mis-spaced double hyphen doing
    sentence work in `text`, where `offset` is the match's 0-based position,
    `found` is the text as written, and `replacement` is always
    `STANDARD_SENTENCE_DASH`. Backtick code spans and URIs are blanked to
    equal-length whitespace first, so a dash in code font (`git log -- path`)
    or inside a URL is left alone and the offsets still index the original
    `text`; a dash beside such a span is still caught, since its line-edge test
    reads the original text. An em or en dash with nothing else on its line
    before or after it -- the wrap point of a reflowed paragraph -- is skipped,
    so a rewrite never leaves stray whitespace at a line edge. A replacement
    changes length, so a caller rewriting in place applies the triples in
    reverse offset order. Shared by RS054's docstring and comment checks.
    """
    masked = blank_prose_spans(text)
    matches = [
        (match.start(), match.group())
        for pattern in _UNAMBIGUOUS_DASH_PATTERNS
        for match in pattern.finditer(masked)
        if text[: match.start()].strip() and text[match.end() :].strip()
    ]
    matches.extend(
        (match.start(), match.group())
        for pattern in _HYPHEN_DASH_PATTERNS
        for match in pattern.finditer(masked)
    )
    for offset, found in sorted(matches):
        yield offset, found, STANDARD_SENTENCE_DASH


def blank_prose_spans(text: str) -> str:
    """Replaces each backtick span and URI in `text` with equal-length spaces.

    Keeping the run's length preserves every other character's offset, so a
    token position found in the blanked text indexes the original `text`.
    """
    without_spans = BACKTICK_SPAN_PATTERN.sub(
        lambda match: " " * len(match.group()), text
    )
    return URI_PATTERN.sub(lambda match: " " * len(match.group()), without_spans)


def temporal_markers(text: str) -> tuple[str, ...]:
    """Lists the distinct RS045 markers a prose unit narrates with.

    Backtick spans are masked first, so a marker quoted as a referenced token
    does not count; only a bare narrative occurrence does. Each marker is
    lowercased and listed once, in first-mention order, so one prose unit
    yields at most one finding per distinct marker.
    """
    bare = BACKTICK_SPAN_PATTERN.sub(" ", text)
    seen: list[str] = []
    for match in _TEMPORAL_MARKER_PATTERN.finditer(bare):
        marker = match.group(1).lower()
        if marker not in seen:
            seen.append(marker)
    return tuple(seen)


@scan_cached
def walk_tree(tree: ast.AST) -> tuple[ast.AST, ...]:
    """Returns every node under `tree`, in `ast.walk` order.

    Callers share one tuple, so they read the nodes and never rewrite a tree.
    Pass a whole module tree rather than a subtree: caching subtree walks too
    measured no faster, since a subtree holds a small share of a file's nodes.
    Within a scan each whole-package rule reuses the walk of every module.
    """
    return tuple(ast.walk(tree))
