"""The records a language contributes: its comments, block spans, and hooks."""

import re
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Final, NamedTuple


class CommentToken(NamedTuple):
    lineno: int
    """1-based line the comment starts on."""
    column: int
    """0-based column of the comment marker."""
    string: str
    """The comment from its marker to the end of the line."""
    is_trailing: bool
    """Whether code or data precedes the comment on its line."""


def comment_at(lineno: int, line: str, column: int) -> CommentToken:
    """Builds a comment token for the marker at `column` on `line`."""
    return CommentToken(lineno, column, line[column:], bool(line[:column].strip()))


def comment_text(comment: str) -> str:
    """Returns a comment's prose, stripped of its leading marker and space."""
    return comment[len(comment_marker(comment)) :].strip()


def comment_marker(comment: str) -> str:
    """Returns the marker opening a comment: its leading `#` or `/` run.

    The run is whole, so `##` and `///` are one marker, and a comment's text
    starts after it whichever language wrote the comment.
    """
    match = MARKER_PATTERN.match(comment)
    return match.group() if match is not None else ""


# Matches a comment marker at the start of a comment string. A rule's own
# pattern anchored on a marker embeds it, so `#` and `//` comments match alike.
MARKER_PATTERN: Final = re.compile(r"#+|//+")

CommentScanner = Callable[[str], Iterator[CommentToken]]

SpanScanner = Callable[[str], Iterator[tuple[int, int]]]

PathPredicate = Callable[[Path], bool]


LineSetScanner = Callable[[str], frozenset[int]]


def _is_unclaimed(_path: Path) -> bool:
    """Reports no path as a test, for a language without test files."""
    return False


def _no_lines(_source: str) -> frozenset[int]:
    """Returns no lines, for a language whose comments are always editable."""
    return frozenset()


def _no_spans(_source: str) -> Iterator[tuple[int, int]]:
    """Yields no block spans, for a language without nested blocks."""
    yield from ()


class Language(NamedTuple):
    """One source language repostyle reads, and the hooks that read it.

    A rule that reads comments, block spans, or test layout goes through these
    hooks, so it reaches every language that supplies them without naming any.
    """

    name: str
    """The lowercase id configuration and rule bindings name it by."""
    suffixes: frozenset[str]
    """The file suffixes, dot included, that hold this language."""
    is_default: bool
    """Whether a repo lints it without listing it under `languages`."""
    comments: CommentScanner | None = None
    """Yields the line comments of a source, or `None` for no comments."""
    block_spans: SpanScanner = _no_spans
    """Yields the inclusive line span of each block a directive can cover."""
    unfixable_lines: LineSetScanner = _no_lines
    """Returns the lines `--fix` leaves alone, whatever a rule finds there."""
    is_test_file: PathPredicate = _is_unclaimed
    """Reports whether a path holds tests in this language's layout."""
    fill_columns: int = 79
    """The column a comment or doc paragraph fills to."""
    has_identifier_filenames: bool = False
    """Whether a file's name is a code identifier, as a module or class is."""
