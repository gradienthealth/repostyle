"""Docstring, comment, and prose-string wrapping and spacing rules."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

from repostyle._shared import EMPTY_LINES, join_source_lines, parse_python, walk_tree
from repostyle.languages import COMMENT_SUFFIXES
from repostyle.rules._violation import (
    RS_DOC_SUMMARY_OVERFLOW,
    RS_DOUBLE_SPACE_AFTER_PERIOD,
    Violation,
)
from repostyle.rules.fill._comment_paragraphs import (
    fix_double_space_in_comments as fix_double_space_in_comments,
)
from repostyle.rules.fill._comment_paragraphs import (
    internal_comment_double_space_faults,
    internal_fill_columns,
    internal_fillable_units,
)
from repostyle.rules.fill._display_width import (
    internal_display_width,
    internal_holds_triple_quote,
    internal_span_crosses_line,
)
from repostyle.rules.fill._fill_units import (
    InternalDOUBLE_SPACE_RE,
    internal_docstring_double_space_faults,
    internal_is_bare_string_literal_statement,
)
from repostyle.rules.fill._reflow import (
    DOC_FILL_COLUMNS as DOC_FILL_COLUMNS,
)
from repostyle.rules.fill._reflow import (
    internal_reflow_unit,
    internal_unit_violations,
)
from repostyle.rules.fill._string_fill import (
    check_string_fill as check_string_fill,
)
from repostyle.rules.fill._string_fill import (
    fix_string_fill as fix_string_fill,
)
from repostyle.rules.prose import internal_doc_blocks


def check_doc_fill(path: Path, source: str) -> Iterator[Violation]:
    """Docstring and comment paragraphs must fill to their language's column.

    The column is 79, except in Java, which fills to google-java-format's 100.

    A paragraph line may not end while the next line's first word still fits
    within the limit, and may not run past the limit while a break is
    available. A backtick `...` span is one unbreakable token, so a space
    inside it is not an available break, as with a URL. Summary lines,
    single-line docstrings, section headers, label lines, code fences, doctest
    lines, comment directives, preformatted lines, and lines carrying URLs are
    exempt, as is a unit with a backtick span hard-wrapped across lines;
    bullets and section entries wrap as hanging paragraphs. Docstrings are read
    from Python only; comments are read from Python, TOML, YAML, and shell
    alike. YAML prose is read too, from folded (`>`) block scalars, whose line
    breaks fold to spaces so that a rewrap leaves the value unchanged; a
    literal (`|`) scalar keeps its breaks as content and is left alone. A
    folded scalar counts as prose only where it closes on terminal punctuation,
    which leaves ragged prose that omits its closing period unenforced: RS030
    does not reach a scalar either, reading `#` comments alone, and it cannot,
    since the punctuation it looks for is the very signal that separates prose
    from the `>` blocks holding an expression.
    """
    if path.suffix not in COMMENT_SUFFIXES:
        return
    if path.suffix == ".py" and parse_python(path, source) is None:
        return
    columns = internal_fill_columns(path)
    for unit in internal_fillable_units(path, source):
        if internal_holds_triple_quote(unit) or internal_span_crosses_line(unit):
            continue
        yield from internal_unit_violations(unit, columns)


def check_doc_summary_overflow(path: Path, source: str) -> Iterator[Violation]:
    """Flags a docstring summary line that overflows 79 columns.

    PEP 257 and Google style require a docstring's summary to be exactly one
    physical line, so unlike a body paragraph it has no second line to spread
    overflow onto: `check_doc_fill` excludes it for exactly that reason, and
    this rule covers the line `check_doc_fill` leaves out -- the whole line of
    a single-line docstring, or the opening line of a multi-line one. There is
    no mechanical fix; the summary must be shortened by hand.
    """
    if path.suffix != ".py":
        return
    tree = parse_python(path, source)
    if tree is None:
        return
    source_lines = source.splitlines()
    for node in walk_tree(tree):
        if not internal_is_bare_string_literal_statement(node):
            continue
        lineno = node.value.lineno
        rendered = source_lines[lineno - 1].rstrip()
        if internal_display_width(rendered) <= DOC_FILL_COLUMNS:
            continue
        indent = len(rendered) - len(rendered.lstrip())
        yield Violation(
            lineno,
            indent + 1,
            RS_DOC_SUMMARY_OVERFLOW,
            f"docstring summary line exceeds {DOC_FILL_COLUMNS} columns; shorten it by hand, since a one-line summary cannot be rewrapped",
        )


def fix_doc_fill(
    path: Path, source: str, skip_lines: frozenset[int] = EMPTY_LINES
) -> str:
    """Rewraps docstring and comment paragraphs to their language's column.

    Only a unit `check_doc_fill` reports a finding on is rewritten, so the
    rewrite never reaches prose the rule accepts. Such a unit is greedily
    refilled at its hanging indent; the verbatim structures RS009 exempts (code
    fences, doctests, table and rule lines, preformatted lines, section
    headers) are left untouched, as are units on a line in `skip_lines` and
    units with a backtick span hard-wrapped across source lines. The source's
    line ending is preserved. Docstrings reflow in Python; comments reflow in
    Python, TOML, YAML, and shell alike; YAML folded-scalar prose reflows
    within the scalar's own indent.

    Returns:
        The source with fillable paragraphs rewrapped, unchanged when nothing
        reflows.
    """
    if path.suffix not in COMMENT_SUFFIXES:
        return source
    if path.suffix == ".py" and parse_python(path, source) is None:
        return source
    source_lines = source.splitlines()
    replacements: list[_Replacement] = []
    columns = internal_fill_columns(path)
    for unit in internal_fillable_units(path, source):
        if any(line.lineno in skip_lines for line in unit):
            continue
        if not any(internal_unit_violations(unit, columns)):
            continue
        rewrapped = internal_reflow_unit(unit, columns)
        if rewrapped is None:
            continue
        start, stop = (unit[0].lineno, unit[-1].lineno)
        if rewrapped == tuple(source_lines[start - 1 : stop]):
            continue
        replacements.append((start, stop, rewrapped))
    if not replacements:
        return source
    for start, stop, rewrapped in sorted(replacements, reverse=True):
        source_lines[start - 1 : stop] = rewrapped
    return join_source_lines(source, source_lines)


_Replacement = tuple[int, int, tuple[str, ...]]


def check_double_space_after_period(path: Path, source: str) -> Iterator[Violation]:
    """Flags two or more spaces after sentence-ending punctuation.

    A `.`, `!`, or `?` followed by two or more spaces is the old typewriter
    convention. The check reads every comment, every Python string-literal
    statement, and the prose of every Javadoc comment.
    """
    if path.suffix not in COMMENT_SUFFIXES:
        return
    tree = parse_python(path, source)
    if path.suffix == ".py" and tree is None:
        return
    source_lines = source.splitlines()
    yield from internal_docstring_double_space_faults(tree, source_lines)
    for lineno, start in _javadoc_double_spaces(path, source):
        yield Violation(
            lineno,
            start + 1,
            RS_DOUBLE_SPACE_AFTER_PERIOD,
            "double space after sentence-ending punctuation; use a single space",
        )
    yield from internal_comment_double_space_faults(path, source)


def fix_double_space_in_docstrings(
    path: Path, source: str, skip_lines: frozenset[int] = EMPTY_LINES
) -> str:
    """Collapses each flagged double space outside comments, RS061's doc fix.

    A Python string-literal statement and the prose of a Javadoc comment are
    rewritten; comments have a fixer of their own.

    Returns:
        The source with each such space collapsed, unchanged when nothing
        matches.
    """
    source_lines = source.splitlines()
    linenos = [
        lineno
        for lineno in _docstring_linenos(path, source)
        if lineno not in skip_lines
    ]
    changed = False
    for lineno in linenos:
        line = source_lines[lineno - 1]
        fixed = InternalDOUBLE_SPACE_RE.sub("\\1 ", line)
        if fixed != line:
            source_lines[lineno - 1] = fixed
            changed = True
    for lineno, start in sorted(_javadoc_double_spaces(path, source), reverse=True):
        if lineno in skip_lines:
            continue
        line = source_lines[lineno - 1]
        tail = InternalDOUBLE_SPACE_RE.sub("\\1 ", line[start:], count=1)
        source_lines[lineno - 1] = line[:start] + tail
        changed = True
    if not changed:
        return source
    return join_source_lines(source, source_lines)


def _docstring_linenos(path: Path, source: str) -> Iterator[int]:
    """Yields every line a Python string-literal statement occupies."""
    tree = parse_python(path, source)
    if tree is None:
        return
    for node in walk_tree(tree):
        if not internal_is_bare_string_literal_statement(node):
            continue
        start = node.value.lineno
        yield from range(start, (node.value.end_lineno or start) + 1)


def _javadoc_double_spaces(path: Path, source: str) -> Iterator[tuple[int, int]]:
    """Yields `(lineno, column)` of each double space in Javadoc prose.

    The match is made on the source line and kept only where the blanked prose
    line agrees with it, so the spaces a blanked `{@code}` tag or `*/` closer
    leaves behind never read as a second space.
    """
    source_lines = source.splitlines()
    for lineno, prose in _javadoc_scan_lines(path, source):
        line = source_lines[lineno - 1]
        for match in InternalDOUBLE_SPACE_RE.finditer(line):
            if prose[match.start() : match.end()] == match.group():
                yield lineno, match.start()


def _javadoc_scan_lines(path: Path, source: str) -> Iterator[tuple[int, str]]:
    """Yields each blanked Javadoc prose line, none for a non-Java file."""
    for block in internal_doc_blocks(path, source):
        if block.is_javadoc:
            yield from block.scan_lines
