"""The registered languages and the per-file dispatch over their hooks."""

from collections.abc import Iterator
from functools import lru_cache, partial
from pathlib import Path
from typing import Final

from repostyle.languages._java import is_java_test_file, java_block_spans, java_comments
from repostyle.languages._model import CommentToken, Language
from repostyle.languages._python import (
    is_python_test_file,
    python_block_spans,
    python_comments,
)
from repostyle.languages._shell import shell_comments
from repostyle.languages._toml import toml_comments
from repostyle.languages._typescript import (
    is_typescript_test_file,
    typescript_block_spans,
    typescript_comments,
    typescript_unfixable_lines,
)
from repostyle.languages._yaml import folded_runs, folded_scalars, yaml_comments

PYTHON: Final = Language(
    "python",
    frozenset({".py"}),
    is_default=True,
    comments=python_comments,
    block_spans=python_block_spans,
    is_test_file=is_python_test_file,
    has_identifier_filenames=True,
)

MARKDOWN: Final = Language("markdown", frozenset({".md"}), is_default=True)

TOML: Final = Language(
    "toml", frozenset({".toml"}), is_default=True, comments=toml_comments
)


def _yaml_block_spans(source: str) -> Iterator[tuple[int, int]]:
    """Yields each folded scalar's inclusive span, from introducer to end.

    A span runs from the `>` introducer line through the scalar's last content
    line, so a suppression directive written above or trailing the introducer
    reaches the prose inside.
    """
    for introducer, stop in folded_scalars(source):
        yield (introducer + 1, stop)


YAML: Final = Language(
    "yaml",
    frozenset({".yaml", ".yml"}),
    is_default=True,
    comments=yaml_comments,
    block_spans=_yaml_block_spans,
)

SHELL: Final = Language(
    "shell", frozenset({".sh"}), is_default=True, comments=shell_comments
)

# Opt-in while its rules settle: a repo lints Java only by listing it under
# `languages`, so a release adding Java checks reaches no repo unasked.
JAVA: Final = Language(
    "java",
    frozenset({".java"}),
    is_default=False,
    comments=java_comments,
    block_spans=java_block_spans,
    is_test_file=is_java_test_file,
    fill_columns=100,
    has_identifier_filenames=True,
)

# Opt-in for the same reason as Java. Prettier's default width is 80 columns.
TYPESCRIPT: Final = Language(
    "typescript",
    frozenset({".ts", ".mts", ".cts"}),
    is_default=False,
    comments=typescript_comments,
    block_spans=typescript_block_spans,
    unfixable_lines=typescript_unfixable_lines,
    is_test_file=is_typescript_test_file,
    fill_columns=80,
    has_identifier_filenames=True,
)

# Shares the name `typescript`, so listing that language covers `.tsx` too
TSX: Final = TYPESCRIPT._replace(
    suffixes=frozenset({".tsx"}),
    comments=partial(typescript_comments, has_jsx=True),
    block_spans=partial(typescript_block_spans, has_jsx=True),
    unfixable_lines=partial(typescript_unfixable_lines, has_jsx=True),
)

LANGUAGES: Final[tuple[Language, ...]] = (
    PYTHON,
    MARKDOWN,
    TOML,
    YAML,
    SHELL,
    JAVA,
    TYPESCRIPT,
    TSX,
)

DEFAULT_LANGUAGES: Final = frozenset(
    language.name for language in LANGUAGES if language.is_default
)

_BY_SUFFIX = {
    suffix: language for language in LANGUAGES for suffix in language.suffixes
}

# The suffixes whose files carry line comments: every comment rule's reach
COMMENT_SUFFIXES: Final = frozenset(
    suffix
    for language in LANGUAGES
    if language.comments is not None
    for suffix in language.suffixes
)

LINTABLE_SUFFIXES: Final = frozenset(_BY_SUFFIX)


# Cache on (path, source) so a file is scanned once and the result shared
# across the rules that read it and the suppression parser. A tuple is returned
# so the cached value is safe to iterate repeatedly.
@lru_cache(maxsize=128)
def extract_comments(path: Path, source: str) -> tuple[CommentToken, ...]:
    """Returns each line comment in `source`, scanned by its file's language.

    Each scanner is string-aware, so a comment marker inside a string, a
    multi-line string, a YAML block scalar, or a shell heredoc is not mistaken
    for a comment. The scans are conservative: an unrecognised construct keeps
    its marker out of the results rather than risk flagging string content.

    Returns:
        Each comment in source order, and nothing at all for a file whose
        language has no comments or that no language claims.
    """
    language = language_for(path)
    if language is None or language.comments is None:
        return ()
    return tuple(language.comments(source))


@lru_cache(maxsize=128)
def block_spans(path: Path, source: str) -> tuple[tuple[int, int], ...]:
    """Returns the sorted inclusive line span of every block in `source`.

    A block is whatever the file's language lets a block directive cover: a
    statement in Python and a folded scalar in YAML. A language without such
    blocks, or a source that does not parse, has none.
    """
    language = language_for(path)
    if language is None:
        return ()
    return tuple(sorted(language.block_spans(source)))


@lru_cache(maxsize=128)
def extract_folded_runs(path: Path, source: str) -> tuple[tuple[int, ...], ...]:
    """Returns the rewrappable runs of the YAML folded scalars in `source`.

    A `>` block scalar folds each single line break in its content to a space,
    so refilling a run of its lines leaves the value the scalar parses to
    untouched. A line that does not fold that way ends the open run instead of
    joining it, each such line keeping a break or a space a refill would drop:

    - a blank line
    - a line indented past the scalar's own indent
    - a line ending in whitespace

    Whether a run holds prose worth filling is the caller's judgment, not this
    scan's.

    Returns:
        The 1-based line numbers of each run, in source order. A literal `|`
        scalar, whose breaks are content, and a file that is not YAML both
        yield an empty result.
    """
    if language_for(path) is not YAML:
        return ()
    return tuple(folded_runs(source))


def unfixable_lines(path: Path, source: str) -> frozenset[int]:
    """Returns the lines of `source` that its language bars `--fix` from."""
    language = language_for(path)
    return frozenset() if language is None else language.unfixable_lines(source)


def language_for(path: Path) -> Language | None:
    """Returns the language `path` holds by its suffix, or `None`."""
    return _BY_SUFFIX.get(path.suffix)
